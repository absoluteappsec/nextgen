import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from time import perf_counter
from unittest.mock import Mock, patch

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, ToolMessage
from pydantic import Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from deepagent_sast_demo import DEFAULT_INSTRUCTIONS, DEFAULT_MODEL, load_instructions, main, run_benchmark, teaching_fixture
from agent_workflow import MODEL_LIMIT, TOOL_LIMIT, StageFailure, StagePolicy, parse_output, run_workflow
from failure_demo import ROUTE, demonstrate, reply
from source_reader import FixtureStore, TOOL_NAME
from workflow_metrics import aggregate, fixture_truth, score_findings, total_usage


class ModelWithTools(FakeMessagesListChatModel):
    offered: list[list[str]] = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        self.offered.append([tool.name for tool in tools])
        return self


def read_calls(count, name=TOOL_NAME, artifact="billing-routes"):
    return AIMessage(content="", tool_calls=[
        {"name": name, "args": {"artifact": artifact}, "id": f"read-{index}", "type": "tool_call"}
        for index in range(count)
    ])


def context_reply():
    return reply(
        entry_points=[{"description": "Route", "source": ROUTE}],
        source_artifacts=[ROUTE], security_controls=[], ownership_relationships=[], missing_information=[],
    )


def analysis_reply():
    return reply(checks=[{"name": "Object access", "applicability": "applies", "reason": "private record"}],
                 candidates=[], unresolved_questions=[])


LOCATION = {**ROUTE, "start_line": 6}
CANDIDATE = {"id": "candidate", "cwe": "CWE-639", "behavior": "missing_object_authorization",
             "location": LOCATION, "evidence": [LOCATION], "observation": "Object guard is absent on this route.",
             "assumptions": []}


class ContractTests(unittest.TestCase):
    def test_missing_wrong_and_duplicate_fields_remain_invalid(self):
        for text in ('{}', '{"status":"complete","decisions":false}',
                     '{"status":"complete","decisions":[],"decisions":[]}', 'not JSON'):
            with self.subTest(text=text), self.assertRaisesRegex(StageFailure, "invalid_output"):
                parse_output("validation", AIMessage(content=text))

    def test_provider_truncation_and_tool_messages_cannot_be_artifacts(self):
        cases = (
            (AIMessage(content='{"status":"complete","decisions":[]}', response_metadata={"finish_reason": "length"}),
             {"incomplete_reason": "unexpected_finish_reason", "finish_reason": "length"}),
            (read_calls(1), {"incomplete_reason": "pending_tool_calls", "finish_reason": None}),
            (ToolMessage(content='{"status":"complete","decisions":[]}', tool_call_id="123"),
             {"incomplete_reason": "no_assistant_reply"}),
            (AIMessage(content='{"status":"incomplete","decisions":[]}', response_metadata={"finish_reason": "stop"}),
             {"incomplete_reason": "model_marked_incomplete", "finish_reason": "end_turn",
              "artifact_status": "incomplete"}),
        )
        for message, details in cases:
            with self.subTest(details=details), self.assertRaisesRegex(StageFailure, "incomplete_stage") as error:
                parse_output("validation", message)
            self.assertEqual(error.exception.details, details)

    def test_permits_one_json_fence_with_no_extra_text(self):
        message = AIMessage(content='```json\n{"status":"complete","decisions":[]}\n```')
        self.assertEqual(parse_output("validation", message).decisions, [])
        with self.assertRaisesRegex(StageFailure, "invalid_output"):
            parse_output("validation", AIMessage(content=message.text + "\nextra"))
        wrapped = AIMessage(content='<response>\n{"status":"complete","decisions":[]}\n</response>')
        self.assertEqual(parse_output("validation", wrapped).decisions, [])

    def test_unresolved_decision_requires_a_missing_assumption(self):
        message = reply(decisions=[{
            "candidate_id": "id", "outcome": "unresolved", "explanation": "unclear", "evidence": [],
            "unresolved_assumptions": [],
        }])
        with self.assertRaisesRegex(StageFailure, "invalid_output"):
            parse_output("validation", message)


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases, cls.store, cls.ranges = teaching_fixture()
        cls.instructions = load_instructions(DEFAULT_INSTRUCTIONS)

    def run_models(self, model, mode="orchestrated"):
        return run_workflow("run-1", mode, {"assignment": "Review a billing handler"},
                            self.store, self.instructions, "Trace the route.", get_model=lambda: model)

    def test_pinned_deepagents_handoff_stage_tools_and_final_state(self):
        model = ModelWithTools(responses=[read_calls(1), context_reply(), analysis_reply(), reply(decisions=[])])
        run = self.run_models(model)
        self.assertEqual(run["status"], "complete", run)
        self.assertEqual(list(run["artifacts"]), ["context", "analysis", "validation"])
        self.assertEqual(model.offered, [[TOOL_NAME], [TOOL_NAME]])
        self.assertEqual([stage["model_invocations"] for stage in run["stages"]], [2, 1, 1])
        self.assertEqual(run["stages"][0]["tool_requests"][0]["artifact_id"], "billing-routes")
        for stage in run["stages"]:
            self.assertEqual(stage["run_id"], "run-1")
            self.assertLessEqual(stage["started_at"], stage["completed_at"])
            self.assertEqual(stage["artifact_ref"], "artifacts." + stage["stage"])

    def test_stubbed_ollama_validates_a_nonempty_finding_with_independent_read(self):
        candidate = analysis_reply().model_copy(update={"content": json.dumps({
            **json.loads(analysis_reply().text), "candidates": [CANDIDATE],
        })})
        validated = reply(decisions=[{
            "candidate_id": "candidate", "outcome": "supported", "explanation": "Only session authentication runs.",
            "evidence": [LOCATION], "unresolved_assumptions": [],
        }])
        from baseline_eval import create_chat_model

        model = create_chat_model(DEFAULT_MODEL, format=None)
        read = {"role": "assistant", "content": "", "tool_calls": [{
            "function": {"name": TOOL_NAME, "arguments": {"artifact": "billing-routes"}},
        }]}
        follow_up = {"role": "assistant", "content": "", "tool_calls": [{
            "function": {"name": TOOL_NAME, "arguments": {"artifact": "invoice-policy"}},
        }]}
        done = {"done": True, "done_reason": "stop", "prompt_eval_count": 10, "eval_count": 5}
        messages = [read, follow_up, {"content": context_reply().text}, {"content": candidate.text},
                    read, {"content": validated.text}]
        with patch.object(model._client, "chat", side_effect=[
            iter([{**done, "message": message}]) for message in messages
        ]) as chat:
            run = self.run_models(model)
        self.assertEqual(run["status"], "complete", run)
        turns = [call.kwargs for call in chat.call_args_list]
        for index in (0, 1, 4):
            self.assertEqual(turns[index]["tools"][0]["function"]["name"], TOOL_NAME)
        self.assertNotIn("tools", turns[2])
        self.assertEqual(turns[2]["format"]["title"], "ContextArtifact")
        system_text = next(message["content"] for message in turns[2]["messages"] if message["role"] == "system")
        self.assertIn('"artifact": "invoice-policy", "start_line": 1, "end_line": 6', system_text)
        self.assertEqual(turns[3]["format"]["title"], "AnalysisArtifact")
        self.assertEqual([read["artifact_id"] for read in run["stages"][0]["tool_requests"]],
                         ["billing-routes", "invoice-policy"])
        self.assertEqual(run["artifacts"]["validation"]["decisions"][0]["outcome"], "supported")
        self.assertEqual(total_usage(run["stages"])["total_tokens"], 90)


    def test_truncated_or_mixed_tool_turn_never_dispatches_a_read(self):
        truncated = read_calls(1)
        truncated.response_metadata["stopReason"] = "max_tokens"
        mixed = read_calls(1)
        mixed.invalid_tool_calls = [{"name": TOOL_NAME, "id": "broken", "args": "{"}]
        for message in (truncated, mixed):
            with self.subTest(message=message):
                run = self.run_models(ModelWithTools(responses=[message]))
                self.assertEqual(run["error"], "invalid_tool_turn")
                self.assertTrue(all(item["status"] == "rejected" for item in run["stages"][0]["tool_requests"]))

    def test_context_must_forward_the_source_behind_its_observations(self):
        tool_turn = read_calls(2)
        tool_turn.tool_calls[1]["args"]["artifact"] = "invoice-policy"
        response = context_reply()
        inventory = json.loads(response.text)
        inventory["source_artifacts"] = [{**ROUTE, "artifact": "invoice-policy"}]
        run = self.run_models(ModelWithTools(responses=[tool_turn, AIMessage(content=json.dumps(inventory))]))
        self.assertEqual(run["error"], "unsupported_reference")
        self.assertFalse(run["artifacts"])

    def test_large_handoff_keeps_the_approved_read_segments(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "routes.py"
            source.write_text("#" * 2400 + "\n" + "#" * 2400 + "\n", encoding="utf-8")
            store = FixtureStore(Path(folder), "test", {"billing-routes": "routes.py"})
            batch = read_calls(2)
            for line, call in enumerate(batch.tool_calls, 1):
                call["args"].update(start_line=line, end_line=line)
            ref = {**ROUTE, "end_line": 2}
            collected = reply(entry_points=[{"description": "Route", "source": ref}], source_artifacts=[ref],
                              ownership_relationships=[], security_controls=[], missing_information=[])
            model = ModelWithTools(responses=[batch, collected, analysis_reply()])
            run = run_workflow("paged", "no-validation", {}, store, self.instructions, "Skill", get_model=lambda: model)
        self.assertEqual(run["status"], "complete", run)

    def test_disallowed_built_in_tool_cannot_read_or_start_subagents(self):
        for name in ("read_file", "task", "execute", "write_file"):
            with self.subTest(name=name):
                model = ModelWithTools(responses=[read_calls(1, name=name)])
                run = self.run_models(model)
                self.assertEqual(run["status"], "failed")
                self.assertEqual(len(run["stages"]), 1)
                self.assertEqual(run["stages"][0]["tool_requests"][0]["error_category"], "unauthorized_tool")

    def test_unapproved_tool_in_analysis_is_blocked(self):
        model = ModelWithTools(responses=[read_calls(1), context_reply(), read_calls(1)])
        run = self.run_models(model, mode="no-validation")
        self.assertEqual(run["error"], "unauthorized_tool")
        self.assertEqual(list(run["artifacts"]), ["context"])

    def test_invalid_tool_read_records_failure(self):
        run = self.run_models(ModelWithTools(responses=[read_calls(1, artifact="../routes.py")]))
        self.assertEqual(run["error"], "tool_execution")
        self.assertEqual(run["stages"][0]["tool_requests"][0]["error_category"], "outside_scope")

    def test_unknown_source_can_be_recorded_and_recovered_within_budget(self):
        turn = read_calls(2)
        turn.tool_calls[1]["args"]["artifact"] = "unavailable"
        model = ModelWithTools(responses=[turn, context_reply(), analysis_reply()])
        run = self.run_models(model, mode="no-validation")
        self.assertEqual(run["status"], "complete")
        self.assertEqual(run["stages"][0]["tool_requests"][1]["error_category"], "unknown_artifact")

    def test_model_and_tool_budgets_stop_execution(self):
        calls = [read_calls(1) for _ in range(MODEL_LIMIT)]
        for index, message in enumerate(calls):
            message.tool_calls[0]["id"] = f"distinct-call-{index}"
        model_run = self.run_models(ModelWithTools(responses=calls))
        self.assertEqual(model_run["error"], "unauthorized_tool")
        self.assertEqual(model_run["stages"][0]["model_invocations"], MODEL_LIMIT)
        record = {"model_invocations": MODEL_LIMIT}
        policy = StagePolicy(record, True, perf_counter() + 60, require_first_read=False)
        with self.assertRaisesRegex(StageFailure, "model_limit"):
            policy.invoke_model(lambda: self.fail("model budget should prevent this call"))

        tools_run = self.run_models(ModelWithTools(responses=[read_calls(TOOL_LIMIT + 1)]))
        self.assertEqual(tools_run["error"], "tool_limit")
        self.assertEqual(len(tools_run["stages"][0]["tool_requests"]), 0)
        self.assertEqual(tools_run["stages"][0]["over_budget_requests"], TOOL_LIMIT + 1)

    def test_provider_error_is_recorded_without_retry_or_partial_success(self):
        model = Mock()
        model.invoke.side_effect = TimeoutError("do not log unrelated provider text")
        run = self.run_models(model, mode="direct")
        model.invoke.assert_called_once()
        self.assertEqual(run["error"], "execution_failure")
        self.assertEqual(run["stages"][0]["exception_type"], "TimeoutError")
        self.assertFalse(run["artifacts"])
        self.assertNotIn("do not log", json.dumps(run))

    def test_deadline_stops_before_next_stage(self):
        with patch("agent_workflow.WORKFLOW_SECONDS", 0):
            run = self.run_models(Mock(), mode="direct")
        self.assertEqual(run["error"], "deadline")
        self.assertEqual(run["stages"][0]["model_invocations"], 0)

    def test_failure_demo_preserves_valid_artifacts_and_stops_on_failure(self):
        incomplete = demonstrate(incomplete=True)
        self.assertEqual(incomplete["error"], "incomplete_stage")
        self.assertEqual([stage["stage"] for stage in incomplete["stages"]], ["context"])
        unsupported = demonstrate(incomplete=False)
        self.assertEqual(unsupported["error"], "unsupported_reference")
        self.assertEqual(list(unsupported["artifacts"]), ["context", "analysis"])
        self.assertEqual(len(unsupported["artifacts"]["analysis"]["candidates"]), 1)
        recheck = demonstrate(incomplete=False, recheck_policy=True)
        self.assertEqual(recheck["status"], "complete")
        self.assertEqual(recheck["artifacts"]["validation"]["decisions"][0]["outcome"], "rejected")

    def test_structurally_complete_context_requires_entry_point_and_source(self):
        result = reply(entry_points=[], source_artifacts=[], security_controls=[],
                       ownership_relationships=[], missing_information=[])
        run = self.run_models(ModelWithTools(responses=[result]))
        self.assertEqual(run["error"], "missing_context")

    def test_ground_truth_stays_outside_agent_payload(self):
        args = Mock(vtm_dir=None, modes=["direct"], runs=1)
        mock = Mock(return_value=analysis_reply())
        rows, _ = run_benchmark(args, self.instructions, "Skill", lambda: mock)
        self.assertEqual(len(rows), 2)
        payload = repr(mock.invoke.call_args_list)
        for case in self.cases:
            self.assertNotIn(case.ground_truth.explanation, payload)
        self.assertNotIn("receipt-object-authorization", payload)
        self.assertNotIn("relevant_artifacts", payload)

    def test_cli_loads_alternate_instructions_and_writes_a_new_report(self):
        with tempfile.TemporaryDirectory() as folder:
            prompt = Path(folder) / "revised.json"
            instructions = dict(self.instructions, analysis="Trace the route evidence.")
            prompt.write_text(json.dumps(instructions), encoding="utf-8")
            output = Path(folder) / "report.json"
            model = Mock()
            model.model_copy.return_value = model
            model.invoke.return_value = analysis_reply()
            with (patch("deepagent_sast_demo.create_chat_model", return_value=model), redirect_stdout(StringIO())):
                main(["--modes", "direct", "--instructions", str(prompt), "--output", str(output)])
            report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(report["instructions"], instructions)
        self.assertEqual(report["metrics"]["direct"]["completion"]["value"], 1)
        self.assertIn("Trace the route evidence", repr(model.invoke.call_args))

    def test_hosted_cli_defaults_to_deepseek_and_extends_deadlines(self):
        settings = {"OPENAI_BASE_URL": "https://api.cheaperinference.com/v1"}
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "report.json"
            model = Mock()
            model.invoke.return_value = analysis_reply()
            with (patch("course_chat.course_settings", return_value=settings),
                  patch("deepagent_sast_demo.create_chat_model", return_value=model) as create,
                  redirect_stdout(StringIO())):
                main(["--modes", "direct", "--output", str(output)])
            report = json.loads(output.read_text(encoding="utf-8"))

        create.assert_called_once_with("deepseek-v4.1-flash-1017", format=None, default_timeout=120)
        self.assertEqual(report["configuration"]["inference"]["timeout_seconds"], 120)
        self.assertEqual(report["limits"]["stage_seconds"], 130)
        self.assertEqual(report["limits"]["workflow_seconds"], 360)


class MetricTests(unittest.TestCase):
    def test_match_duplicates_unsupported_and_misses(self):
        cases, _, _ = teaching_fixture()
        truth = fixture_truth(cases[1])["findings"]
        found = {**CANDIDATE, "id": "first"}
        repeated = {**found, "id": "second"}
        wrong = {**found, "id": "wrong", "location": {**ROUTE, "start_line": 5}}
        result = score_findings([found, repeated, wrong], truth)
        self.assertEqual(result["matched"], ["receipt-object-authorization"])
        self.assertEqual(result["unsupported"], ["wrong"])
        self.assertEqual(result["duplicates"], ["second"])
        self.assertEqual(result["precision"]["denominator"], 3)
        self.assertEqual(score_findings([], truth)["missed"], ["receipt-object-authorization"])
        self.assertIsNone(score_findings([], [])["recall"]["value"])

    def test_failed_runs_are_counted_and_nothing_is_classified_secure(self):
        run = demonstrate(False)
        run.update(ground_truth={"findings": [{"id": "expected"}]}, scores={"candidate": None, "final": None})
        metrics = aggregate([run])
        self.assertEqual(metrics["completion"]["value"], 0)
        self.assertEqual(metrics["invalid_outputs"], 1)
        self.assertEqual(metrics["findings"]["final"]["missed_across_all_attempts"], 1)
        self.assertIsNone(total_usage([{"model_invocations": 2, "turn_usage": [{"total_tokens": 8}]}]))


if __name__ == "__main__":
    unittest.main()
