import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import boto3
from botocore import UNSIGNED
from botocore.config import Config
from botocore.stub import Stubber
from langchain_aws import ChatBedrockConverse
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage, ToolMessage
from pydantic import Field

EXERCISE = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(EXERCISE),
    str(EXERCISE.parent / "exercise-01"),
    str(EXERCISE / "skills" / "application-discovery" / "scripts"),
]

import skill_eval
import baseline_eval
import compare_results
import list_routes
from evaluation import Dataset, ModelResponse, evaluate_case
from skill_files import load_skill

ANSWER = '{"is_vulnerable":false,"vulnerability_type":null,"reason":"Mocked answer."}'
USAGE = {"input_tokens": 20, "output_tokens": 5, "total_tokens": 25}


class RecordingModel(FakeMessagesListChatModel):
    requests: list = Field(default_factory=list)
    toolsets: list = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        self.toolsets.append([tool.name for tool in tools])
        return self

    def _generate(self, messages, **kwargs):
        self.requests.append(messages)
        return super()._generate(messages, **kwargs)


def read_call(path, **options):
    return AIMessage(content="", usage_metadata=USAGE, tool_calls=[
        {"name": "read_file", "args": {"file_path": path, **options}, "id": "read"},
    ])


class SkillExerciseTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.skill = load_skill(skill_eval.SKILL_ROOT / skill_eval.SKILL_NAME)
        self.prompt = skill_eval.TASK_PROMPT.read_text(encoding="utf-8")
        self.case = Dataset.model_validate_json(
            (EXERCISE.parent / "exercise-00a" / "dataset.json").read_bytes()
        ).cases[0]

    def test_course_skills_validate_and_intro_uses_the_original_methodology(self):
        skills = {load_skill(folder).name for folder in skill_eval.SKILL_ROOT.iterdir() if folder.is_dir()}
        self.assertEqual(skills, {
            "security-code-review", "authorization-review", "application-discovery", "xss-evidence-review",
        })
        self.assertIn(self.skill.body, self.prompt)
        self.assertNotIn(self.skill.body, skill_eval.agent_prompt(self.prompt, self.skill))

    def test_skill_prompt_accepts_windows_line_endings(self):
        windows_prompt = self.prompt.replace("\n", "\r\n")

        self.assertEqual(
            skill_eval.agent_prompt(windows_prompt, self.skill),
            skill_eval.agent_prompt(self.prompt, self.skill),
        )

    def test_invalid_frontmatter_and_supporting_references(self):
        skill_dir = self.folder / "example"
        skill_dir.mkdir()
        skill_file = skill_dir / "SKILL.md"
        header = "---\nname: example\ndescription: Use when reviewing examples.\n---\n\n"
        for text in (
            "A body alone", " " + header + "Instructions", "---\nname: example\n",
            "---\nname: [\n---\nInstructions",
            "---\nname: Example\ndescription: Example\n---\nInstructions",
            header.replace("name: example", "name: other") + "Instructions",
            header.replace("description: Use when reviewing examples.", "description: []") + "Instructions",
            header + "[Missing](references/missing.md)",
            header + "[Outside](../outside.md)",
        ):
            with self.subTest(text=text):
                skill_file.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_skill(skill_dir)
        (skill_dir / "reference.md").write_text("Reference", encoding="utf-8")
        skill_file.write_text(header + "[Read](reference.md)", encoding="utf-8")
        self.assertEqual(load_skill(skill_dir).name, "example")

    def test_route_inventory_parses_supported_patterns_without_running_source(self):
        path = self.folder / "routes.py"
        path.write_text(
            "from django.urls import path as route, re_path\n"
            "from flask import Blueprint as BP\n"
            "raise RuntimeError('source must never run')\n"
            "api = BP('api', __name__)\n"
            "urlpatterns = [route('', views.home), re_path(route=r'^topics/$' , view=views.topics)]\n"
            "urlpatterns += [route(dynamic_path, views.home)]\n"
            "@api.route('/products', methods=['GET', 'POST'])\n"
            "def products(): pass\n"
            "@api.get('/health')\n"
            "def health(): pass\n"
            "@api.route('/dynamic', **options)\n"
            "def dynamic(): pass\n"
            "@other.get('/unknown')\n"
            "def unknown(): pass\n",
            encoding="utf-8",
        )
        result, = list_routes.inspect_files([path])["files"]
        self.assertEqual(result["status"], "parsed")
        self.assertEqual(
            [(route["framework"], route["route"], route["methods"], route["handler"]) for route in result["routes"]],
            [
                ("Django", "", None, "views.home"),
                ("Django", "^topics/$", None, "views.topics"),
                ("Flask", "/products", ["GET", "POST"], "products"),
                ("Flask", "/health", ["GET"], "health"),
                ("Flask", "/dynamic", None, "dynamic"),
            ],
        )

    def test_route_inventory_handles_malformed_and_unsupported_files(self):
        broken = self.folder / "bad.py"
        broken.write_text("def ???", encoding="utf-8")
        unknown = self.folder / "app.js"
        unknown.write_text("const app = {};", encoding="utf-8")
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(list_routes.main([str(broken), str(unknown)]), 1)
        self.assertEqual([item["status"] for item in json.loads(output.getvalue())["files"]], ["error", "unsupported"])

    def test_pinned_harness_discovers_and_reads_skill_and_sums_tokens(self):
        model = RecordingModel(responses=[
            read_call(skill_eval.VIRTUAL_SKILL), AIMessage(content=ANSWER, usage_metadata=USAGE),
        ])
        evidence = []
        with patch.object(skill_eval, "create_bedrock_model", return_value=model), patch.object(
            skill_eval, "prepare_bedrock_environment",
        ):
            adapter = skill_eval.make_agent_invoker("mock", self.prompt, {}, skill=self.skill, evidence_log=evidence)
            result = evaluate_case(self.case, adapter)
        self.assertEqual(result.outcome, "FN")
        self.assertEqual(result.token_usage["total_tokens"], 50)
        self.assertEqual(evidence, [{
            "attempt": 1, "discovered_skills": [skill_eval.SKILL_NAME], "successful_skill_reads": 1,
            "completed_turn_usage": [USAGE, USAGE],
        }])
        self.assertEqual(model.toolsets, [["read_file"]])
        self.assertNotIn(self.skill.body, model.requests[0][0].text)
        tool_reply = next(message for message in model.requests[1] if isinstance(message, ToolMessage))
        self.assertIn(self.skill.body.splitlines()[0], tool_reply.text)
        for request in model.requests:
            self.assertNotIn(self.case.ground_truth.explanation, repr(request))
            self.assertIn(self.case.sample.source_code, repr(request).replace("\\n", "\n"))

    def test_other_paths_are_denied_and_invalid_output_is_not_scored(self):
        model = RecordingModel(responses=[
            read_call("/unapproved.txt"),
            AIMessage(content=ANSWER.replace("false", '"false"')),
        ])
        evidence = []
        with patch.object(skill_eval, "create_bedrock_model", return_value=model), patch.object(
            skill_eval, "prepare_bedrock_environment",
        ):
            adapter = skill_eval.make_agent_invoker("mock", self.prompt, {}, skill=self.skill, evidence_log=evidence)
            result = evaluate_case(self.case, adapter)
        reply = next(message for message in model.requests[1] if isinstance(message, ToolMessage))
        self.assertEqual(reply.status, "error")
        self.assertEqual(evidence[0]["successful_skill_reads"], 0)
        self.assertEqual(result.outcome, "invalid_response")
        self.assertIsNone(result.prediction)

    def test_partial_skill_reads_do_not_count_as_complete(self):
        for limit in (0, 1):
            model = RecordingModel(responses=[
                read_call(skill_eval.VIRTUAL_SKILL, limit=limit), AIMessage(content=ANSWER),
            ])
            evidence = []
            with patch.object(skill_eval, "create_bedrock_model", return_value=model), patch.object(
                skill_eval, "prepare_bedrock_environment",
            ):
                adapter = skill_eval.make_agent_invoker("mock", self.prompt, {}, skill=self.skill, evidence_log=evidence)
                evaluate_case(self.case, adapter)
            self.assertEqual(evidence[0]["successful_skill_reads"], 0)

    def test_benchmark_rejects_prompt_overrides_and_abbreviations(self):
        for flag in ("--prompt", "--p"):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                skill_eval.main(["harness", flag, "unwanted.txt"])
            self.assertEqual(error.exception.code, 2)

    def test_bedrock_serializes_skill_result_when_tool_is_no_longer_offered(self):
        with patch.dict(os.environ, {
            "AWS_CONFIG_FILE": str(self.folder / "no-config"),
            "AWS_SHARED_CREDENTIALS_FILE": str(self.folder / "no-credentials"),
            "AWS_EC2_METADATA_DISABLED": "true",
        }, clear=True):
            client = boto3.Session().client(
                "bedrock-runtime", region_name="us-east-1", config=Config(signature_version=UNSIGNED),
            )
            model = ChatBedrockConverse(model_id=baseline_eval.DEFAULT_MODEL, client=client, bedrock_client=Mock())
            client.converse = Mock(wraps=client.converse)
            with Stubber(client) as stub:
                for content, stop_reason in (
                    ([{"toolUse": {
                        "toolUseId": "read", "name": "read_file", "input": {"file_path": skill_eval.VIRTUAL_SKILL},
                    }}], "tool_use"),
                    ([{"text": ANSWER}], "end_turn"),
                ):
                    stub.add_response("converse", {
                        "output": {"message": {"role": "assistant", "content": content}},
                        "stopReason": stop_reason,
                        "usage": {"inputTokens": 20, "outputTokens": 5, "totalTokens": 25},
                        "metrics": {"latencyMs": 1},
                    })
                with patch.object(skill_eval, "create_bedrock_model", return_value=model), patch.object(
                    skill_eval, "prepare_bedrock_environment",
                ), self.assertWarnsRegex(RuntimeWarning, "converting to text"):
                    adapter = skill_eval.make_agent_invoker(
                        baseline_eval.DEFAULT_MODEL, self.prompt, {}, skill=self.skill, evidence_log=[],
                    )
                    self.assertEqual(evaluate_case(self.case, adapter).outcome, "FN")
                stub.assert_no_pending_responses()
        first, second = [call.kwargs for call in client.converse.call_args_list]
        self.assertIn("toolConfig", first)
        self.assertNotIn("toolConfig", second)
        self.assertIn(self.skill.body.splitlines()[0], json.dumps(second["messages"]))

    def test_hidden_tools_do_not_dispatch(self):
        boundary = skill_eval.SkillReadBoundary()
        handler = Mock()
        for tool_name in ("write_file", "execute", "task"):
            request = SimpleNamespace(tool_call={
                "name": tool_name, "args": {"file_path": skill_eval.VIRTUAL_SKILL}, "id": "denied",
            })
            self.assertEqual(boundary.wrap_tool_call(request, handler).status, "error")
        handler.assert_not_called()

    def test_student_can_evaluate_edited_skill_directory(self):
        edited = self.folder / skill_eval.SKILL_NAME
        edited.mkdir()
        (edited / "SKILL.md").write_text(
            self.skill.text + "\nDescribe which control is missing.\n", encoding="utf-8",
        )
        path = self.folder / "edited.json"
        model = RecordingModel(responses=[AIMessage(content=ANSWER)])
        with patch.object(skill_eval, "create_bedrock_model", return_value=model), patch.object(
            skill_eval, "prepare_bedrock_environment",
        ), redirect_stdout(io.StringIO()):
            self.assertEqual(skill_eval.main(["skill", "--skill-dir", str(edited), "--output", str(path)]), 0)
        report = json.loads(path.read_bytes())
        self.assertIn("Describe which control is missing.", report["execution_configuration"]["skill"])
        self.assertTrue(all(not item["successful_skill_reads"] for item in report["skill_evidence"]))

    def test_saved_reports_compare_and_capture_setup_failures(self):
        reports = {}
        for mode in ("direct", "harness", "skill"):
            path = self.folder / f"{mode}.json"
            model = RecordingModel(responses=[AIMessage(content=ANSWER)])
            with patch.object(baseline_eval, "bedrock_invoker", return_value=Mock(return_value=ModelResponse(ANSWER))), patch.object(
                skill_eval, "create_bedrock_model", return_value=model
            ), patch.object(skill_eval, "prepare_bedrock_environment"), redirect_stdout(io.StringIO()):
                self.assertEqual(skill_eval.main([mode, "--output", str(path)]), 0)
            reports[mode] = compare_results.SavedReport.model_validate_json(path.read_bytes())
            if mode != "direct":
                self.assertTrue(all(tools == ["read_file"] for tools in model.toolsets))
        for mode in ("harness", "skill"):
            mismatches, caveats = compare_results.check_compatibility(reports["direct"], reports[mode])
            self.assertEqual(mismatches, [])
            self.assertTrue(any("Execution configurations differ" in caveat for caveat in caveats))

        path = self.folder / "failure.json"
        with patch.object(skill_eval, "create_bedrock_model", side_effect=TimeoutError), patch.object(
            skill_eval, "prepare_bedrock_environment",
        ), redirect_stdout(io.StringIO()):
            self.assertEqual(skill_eval.main(["skill", "--output", str(path)]), 1)
        report = json.loads(path.read_bytes())
        self.assertEqual(report["aggregate_metrics"]["execution_failures"], 6)
        self.assertEqual(report["aggregate_metrics"]["true_negatives"], 0)
        self.assertEqual(len(report["skill_evidence"]), 6)


if __name__ == "__main__":
    unittest.main()
