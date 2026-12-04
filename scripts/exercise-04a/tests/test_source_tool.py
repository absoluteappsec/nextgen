import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import boto3
from botocore import UNSIGNED
from botocore.config import Config
from botocore.stub import Stubber
from langchain_aws import ChatBedrockConverse
from langchain_core.messages import AIMessage, ToolMessage

EXERCISE_DIR = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(EXERCISE_DIR), str(EXERCISE_DIR.parent / "exercise-01")]

import tool_eval
import baseline_eval
import compare_results
from context_data import load_benchmark
from course_fixtures import load_course_fixtures
from evaluation import ModelResponse
from source_reader import MAX_FILE_BYTES, MAX_OUTPUT_BYTES, FixtureStore
from source_tool import TOOL_NAME, create_source_tool

FINAL = '{"is_vulnerable":false,"vulnerability_type":null,"reason":"Mocked review."}'
USAGE = {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15}


def tool_call(name, args, call_id="read"):
    return {"name": name, "args": args, "id": call_id}


def fresh_trace():
    return {"tool_requests": 0, "rejected_requests": 0, "omitted_requests": 0, "requests": [], "turn_usage": []}


class SourceReaderTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.fixtures = self.root / "fixtures"
        self.fixtures.mkdir()
        self.file = self.fixtures / "routes.py"
        self.file.write_bytes(b"first\r\nsecond\r\nthird\r\n")

    def store(self):
        return FixtureStore(self.fixtures, "course/fixtures", {"routes": "routes.py"})

    def test_reads_by_id_and_exact_repo_path_with_inclusive_lines(self):
        store = self.store()
        by_id = store.read({"artifact": "routes", "start_line": 2, "end_line": 3})
        by_path = store.read({"artifact": "course/fixtures/routes.py", "start_line": 2})
        self.assertEqual(by_id, by_path)
        self.assertEqual((by_id.start_line, by_id.end_line, by_id.total_lines), (2, 3, 3))
        self.assertEqual(by_id.content, "second\nthird\n")
        self.assertEqual(by_id.path, "course/fixtures/routes.py")

    def test_unauthorized_paths_have_predictable_errors(self):
        store = self.store()
        for artifact in (
            "/tmp/routes.py", "C:\\local\\routes.py", "C:routes.py",
            "\\\\host\\share\\routes.py", "../routes.py", "course/../fixtures/routes.py",
            "course\\fixtures\\routes.py", "course/fixtures/routes.py:other",
        ):
            with self.subTest(artifact=artifact):
                result = store.read({"artifact": artifact})
                self.assertEqual(result.error_category, "outside_scope")
                self.assertIsNone(result.content)
                self.assertIsNone(result.path)
        self.assertEqual(store.read({"artifact": "course/fixtures/other.py"}).error_category, "unknown_artifact")

    def test_symlinks_are_rejected(self):
        external = self.root / "unrelated.py"
        external.write_text("unrelated data", encoding="utf-8")
        self.file.unlink()
        try:
            self.file.symlink_to(external)
        except (OSError, NotImplementedError):
            self.skipTest("file symlinks are unavailable")
        self.assertEqual(self.store().read({"artifact": "routes"}).error_category, "unsafe_file")

    def test_hardlinks_are_rejected(self):
        external = self.root / "unrelated.py"
        external.write_text("unrelated data", encoding="utf-8")
        self.file.unlink()
        try:
            os.link(external, self.file)
        except OSError:
            self.skipTest("file hardlinks are unavailable")
        self.assertEqual(self.store().read({"artifact": "routes"}).error_category, "unsafe_file")

    def test_requests_use_snapshot_even_if_source_changes_later(self):
        store = self.store()
        self.file.unlink()
        replacement = self.fixtures / self.file.name
        replacement.write_text("replacement", encoding="utf-8")
        self.assertEqual(store.read({"artifact": "routes", "end_line": 1}).content, "first\n")

    def test_invalid_ranges_and_argument_types(self):
        store = self.store()
        for fields in ({"start_line": 0}, {"start_line": 3, "end_line": 2}, {"end_line": 5}):
            self.assertEqual(store.read({"artifact": "routes", **fields}).error_category, "invalid_range")
        for fields in ({"start_line": "1"}, {"end_line": True}, {"extra": 2}):
            self.assertEqual(store.read({"artifact": "routes", **fields}).error_category, "invalid_arguments")

    def test_missing_unsupported_and_size_limits(self):
        self.file.unlink()
        self.assertEqual(self.store().read({"artifact": "routes"}).error_category, "missing_file")
        self.file.write_bytes(b"x" * (MAX_FILE_BYTES + 1))
        self.assertEqual(self.store().read({"artifact": "routes"}).error_category, "file_too_large")
        self.file.write_text("é" * MAX_OUTPUT_BYTES, encoding="utf-8")
        self.assertEqual(self.store().read({"artifact": "routes"}).error_category, "output_too_large")
        self.file.write_text("\\" * (MAX_OUTPUT_BYTES // 2), encoding="utf-8")
        self.assertEqual(self.store().read({"artifact": "routes"}).error_category, "output_too_large")
        self.file.write_bytes(b"\xff")
        self.assertEqual(self.store().read({"artifact": "routes"}).error_category, "unreadable_file")
        unsupported = FixtureStore(self.fixtures, "course/fixtures", {"table": "table.db"})
        self.assertEqual(unsupported.read({"artifact": "table"}).error_category, "unsupported_file")


class EvaluationTest(unittest.TestCase):
    def setUp(self):
        self.benchmark, self.store = load_course_fixtures()
        self.case = self.benchmark.manifest.cases[0]
        self.tool = create_source_tool(self.store)
        self.prompt = tool_eval.CONTEXT_PROMPT.read_text(encoding="utf-8")

    def test_tool_contract_and_pinned_baseline_reuse(self):
        self.assertEqual(self.benchmark.identity(), load_benchmark().identity())
        result = self.tool.invoke({"artifact": "billing-routes", "start_line": 1, "end_line": 1})
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["start_line"], 1)
        self.assertEqual(result["end_line"], 1)
        self.assertNotIn(self.case.ground_truth.explanation, self.tool.description)

    def test_model_requests_are_checked_and_results_correlate_to_calls(self):
        request = AIMessage(content="", usage_metadata=USAGE, tool_calls=[
            tool_call("execute", {"artifact": "billing-routes"}, "unknown"),
            tool_call(TOOL_NAME, {"artifact": "../outside.py"}, "outside"),
            tool_call(TOOL_NAME, {"artifact": "billing-routes", "start_line": "1"}, "invalid"),
            tool_call(TOOL_NAME, {"artifact": "billing-routes"}, "allowed"),
        ])
        bound = Mock()
        bound.invoke.return_value = request
        base = Mock()
        base.invoke.return_value = AIMessage(content=FINAL, usage_metadata=USAGE)
        trace = fresh_trace()
        response = tool_eval.invoke_with_tool(base, bound, self.tool, self.prompt, self.case.sample, trace)
        self.assertEqual(response.text, FINAL)
        self.assertEqual(response.token_usage["total_tokens"], 30)
        self.assertEqual(trace["tool_requests"], 4)
        self.assertEqual(trace["rejected_requests"], 3)
        self.assertEqual([item["call_id"] for item in trace["requests"]], ["unknown", "outside", "invalid", "allowed"])
        self.assertEqual(trace["requests"][2]["argument_types"]["start_line"], "str")
        self.assertTrue(all(item["turn"] == 1 for item in trace["requests"]))
        returned = [message for message in base.invoke.call_args.args[0] if isinstance(message, ToolMessage)]
        self.assertEqual([message.tool_call_id for message in returned], ["unknown", "outside", "invalid", "allowed"])
        self.assertEqual(
            [json.loads(message.content)["error_category"] for message in returned],
            ["unknown_tool", "outside_scope", "invalid_arguments", None],
        )
        tool_eval.summarize_reads(trace, self.case.relevant)
        self.assertEqual(trace["retrieval_metrics"]["relevant_retrieved"], ["billing-routes"])
        self.assertEqual(trace["retrieval_metrics"]["relevant_missed"], ["invoice-policy"])
        self.assertNotIn(self.case.ground_truth.explanation, repr(base.invoke.call_args))

    def test_oversized_batch_executes_no_requests(self):
        bound = Mock()
        bound.invoke.return_value = AIMessage(content="", tool_calls=[
            tool_call(TOOL_NAME, {"artifact": "billing-routes"}, str(index))
            for index in range(tool_eval.MAX_TOOL_REQUESTS + 1)
        ])
        tool = Mock()
        trace = fresh_trace()
        response = tool_eval.invoke_with_tool(Mock(), bound, tool, self.prompt, self.case.sample, trace)
        self.assertIsNone(response.text)
        tool.invoke.assert_not_called()
        self.assertEqual(trace["rejected_requests"], tool_eval.MAX_TOOL_REQUESTS + 1)
        self.assertEqual(trace["omitted_requests"], 1)

    def test_final_turn_cannot_execute_requests_or_overflow_trace(self):
        bound, base = Mock(), Mock()
        bound.invoke.return_value = AIMessage(content="", tool_calls=[
            tool_call(TOOL_NAME, {"artifact": "billing-routes"}, "first"),
        ])
        base.invoke.return_value = AIMessage(content="", tool_calls=[
            tool_call(TOOL_NAME, {"artifact": "invoice-policy"}, str(index))
            for index in range(tool_eval.MAX_TOOL_REQUESTS)
        ])
        trace = fresh_trace()
        response = tool_eval.invoke_with_tool(base, bound, self.tool, self.prompt, self.case.sample, trace)
        self.assertIsNone(response.text)
        self.assertEqual(trace["tool_requests"], tool_eval.MAX_TOOL_REQUESTS + 1)
        self.assertEqual(trace["rejected_requests"], tool_eval.MAX_TOOL_REQUESTS)
        self.assertEqual(len(trace["requests"]), tool_eval.MAX_TOOL_REQUESTS)
        self.assertEqual(trace["omitted_requests"], 1)
        self.assertTrue(all(item["turn"] == 2 for item in trace["requests"][1:]))

    def test_partial_reads_require_complete_coverage_for_artifact_metric(self):
        trace = {"requests": [
            {"status": "ok", "artifact_id": "billing-routes", "start_line": 2, "end_line": 3, "total_lines": 3},
        ]}
        tool_eval.summarize_reads(trace, self.case.relevant)
        self.assertEqual(trace["complete_artifacts"], [])
        trace["requests"].append({
            "status": "ok", "artifact_id": "billing-routes", "start_line": 1, "end_line": 1, "total_lines": 3,
        })
        tool_eval.summarize_reads(trace, self.case.relevant)
        self.assertEqual(trace["complete_artifacts"], ["billing-routes"])

    def test_pinned_converse_binds_tool_and_serializes_correlated_result(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "AWS_CONFIG_FILE": str(Path(folder) / "no-config"),
            "AWS_SHARED_CREDENTIALS_FILE": str(Path(folder) / "no-credentials"),
            "AWS_EC2_METADATA_DISABLED": "true",
        }, clear=True):
            client = boto3.Session().client(
                "bedrock-runtime", region_name="us-east-1", config=Config(signature_version=UNSIGNED),
            )
            model = ChatBedrockConverse(
                model_id=baseline_eval.DEFAULT_MODEL, client=client, bedrock_client=Mock()
            )
            client.converse = Mock(wraps=client.converse)
            with Stubber(client) as stub:
                for content, reason in (
                    ([{"toolUse": {
                        "toolUseId": "read", "name": TOOL_NAME, "input": {"artifact": "billing-routes"},
                    }}], "tool_use"),
                    ([{"text": FINAL}], "end_turn"),
                ):
                    stub.add_response("converse", {
                        "output": {"message": {"role": "assistant", "content": content}},
                        "stopReason": reason,
                        "usage": {"inputTokens": 10, "outputTokens": 5, "totalTokens": 15},
                        "metrics": {"latencyMs": 1},
                    })
                with self.assertWarnsRegex(RuntimeWarning, "converting to text"):
                    response = tool_eval.invoke_with_tool(
                        model, model.bind_tools([self.tool]), self.tool, self.prompt, self.case.sample, fresh_trace(),
                    )
                stub.assert_no_pending_responses()

        first, second = [call.kwargs for call in client.converse.call_args_list]
        self.assertEqual(first["toolConfig"]["tools"][0]["toolSpec"]["name"], TOOL_NAME)
        self.assertNotIn("toolConfig", second)
        self.assertIn("[Called read_fixture_source", json.dumps(second["messages"]))
        self.assertIn("require_invoice_owner", json.dumps(second["messages"]))
        self.assertEqual(response.token_usage["total_tokens"], 30)

    def test_reports_compare_and_retain_invalid_and_failed_calls(self):
        provider = Mock()
        provider.bind_tools.return_value.invoke.side_effect = [
            AIMessage(content=FINAL), AIMessage(content="malformed"),
            TimeoutError("example"), AIMessage(content=FINAL),
        ]
        reports = {}
        with tempfile.TemporaryDirectory() as folder:
            for mode in ("snippet", "curated", "tool"):
                path = Path(folder) / f"{mode}.json"
                with patch.object(baseline_eval, "bedrock_invoker", return_value=Mock(return_value=ModelResponse(FINAL))), patch.object(
                    tool_eval, "create_bedrock_model", return_value=provider,
                ), patch.object(tool_eval, "prepare_bedrock_environment"), redirect_stdout(io.StringIO()):
                    self.assertEqual(tool_eval.main([mode, "--output", str(path)]), 0)
                reports[mode] = json.loads(path.read_bytes())
        anchor = compare_results.SavedReport.model_validate(reports["snippet"])
        for mode in ("curated", "tool"):
            parsed = compare_results.SavedReport.model_validate(reports[mode])
            self.assertEqual(compare_results.check_compatibility(anchor, parsed)[0], [])
        report = reports["tool"]
        self.assertEqual(report["aggregate_metrics"]["invalid_responses"], 1)
        self.assertEqual(report["aggregate_metrics"]["execution_failures"], 1)
        self.assertTrue(all(trace["tool_requests"] == 0 for trace in report["tool_attempts"]))


if __name__ == "__main__":
    unittest.main()
