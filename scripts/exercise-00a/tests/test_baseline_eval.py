import ast
import errno
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

import httpx
from langchain_openai import ChatOpenAI
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import baseline_eval
import course_chat
from evaluation import (
    Dataset,
    ModelResponse,
    calculate_metrics,
    classification_consistency,
    evaluate_case,
    rate,
)

DATASET = baseline_eval.EXERCISE_DIR / "dataset.json"


def response(is_vulnerable: bool) -> ModelResponse:
    return ModelResponse(json.dumps({
        "is_vulnerable": is_vulnerable,
        "vulnerability_type": "Access control" if is_vulnerable else None,
        "reason": "Example explanation.",
    }))


class BaselineTest(unittest.TestCase):
    def setUp(self):
        self.dataset = Dataset.model_validate_json(DATASET.read_bytes())
        self.positive, self.negative = self.dataset.cases[:2]

    def test_binary_outcomes(self):
        for case, prediction, outcome in (
            (self.positive, True, "TP"),
            (self.negative, False, "TN"),
            (self.negative, True, "FP"),
            (self.positive, False, "FN"),
        ):
            with self.subTest(outcome=outcome):
                model = Mock(return_value=response(prediction))
                result = evaluate_case(case, model)
                self.assertEqual(result.outcome, outcome)
                self.assertIs(result.prediction.is_vulnerable, prediction)
                self.assertEqual(result.prediction.reason, "Example explanation.")
                self.assertGreaterEqual(result.execution_seconds, 0)
                model.assert_called_once_with(case.sample)

    def test_malformed_or_incomplete_responses(self):
        complete = response(False).text
        for output in (
            None,
            ModelResponse(None),
            ModelResponse("not JSON"),
            ModelResponse("[]"),
            ModelResponse(f"```json\n{complete}\n```"),
            ModelResponse('{"is_vulnerable":true,' + complete[1:]),
            ModelResponse('{"is_vulnerable":false,"reason":"explained"}'),
            ModelResponse('{"is_vulnerable":false,"vulnerability_type":null}'),
            ModelResponse('{"vulnerability_type":null,"reason":"explained"}'),
            ModelResponse('{"is_vulnerable":false,"vulnerability_type":null,"reason":" "}'),
            ModelResponse(complete, stop_reason="max_tokens"),
        ):
            with self.subTest(output=output):
                result = evaluate_case(self.negative, Mock(return_value=output))
                self.assertEqual(result.outcome, "invalid_response")
                self.assertIsNone(result.prediction)
                self.assertIsNotNone(result.error)

    def test_invalid_boolean_values(self):
        for invalid in ("false", "true", 0, 1, None):
            with self.subTest(invalid=invalid):
                result = evaluate_case(self.positive, Mock(return_value=ModelResponse(json.dumps({
                    "is_vulnerable": invalid,
                    "vulnerability_type": None,
                    "reason": "Example explanation.",
                }))))
                self.assertEqual(result.outcome, "invalid_response")
                self.assertIsNone(result.prediction)

    def test_invocation_errors(self):
        for error in (RuntimeError("Example failure"), TimeoutError("Example timeout")):
            with self.subTest(error=error):
                result = evaluate_case(self.negative, Mock(side_effect=error))
                self.assertEqual(result.outcome, "execution_failure")
                self.assertEqual(result.error["type"], type(error).__name__)
                self.assertIsNone(result.prediction)
                self.assertIsNone(result.token_usage)

    def test_prediction_category_must_match_the_label(self):
        for label, category in ((True, None), (False, "SQL injection")):
            with self.subTest(label=label, category=category):
                model = Mock(return_value=ModelResponse(json.dumps({
                    "is_vulnerable": label, "vulnerability_type": category, "reason": "Example."
                })))
                self.assertEqual(evaluate_case(self.positive, model).outcome, "invalid_response")

    def test_malformed_metadata_does_not_stop_the_run(self):
        model = Mock(side_effect=[
            ModelResponse(response(True).text, stop_reason=42),
            ModelResponse(response(False).text, token_usage={"total_tokens": "unknown"}),
        ])
        first, second = [evaluate_case(case, model) for case in (self.positive, self.negative)]
        self.assertEqual(first.outcome, "invalid_response")
        self.assertIsNone(first.stop_reason)
        self.assertEqual(second.outcome, "TN")
        self.assertIsNone(second.token_usage)

    def test_metrics_exclude_failures_only_from_classified_denominators(self):
        results = [
            evaluate_case(self.positive, Mock(return_value=response(True))),
            evaluate_case(self.positive, Mock(return_value=response(True))),
            evaluate_case(self.negative, Mock(return_value=response(False))),
            evaluate_case(self.negative, Mock(return_value=response(True))),
            evaluate_case(self.positive, Mock(return_value=response(False))),
            evaluate_case(self.positive, Mock(return_value=response(False))),
            evaluate_case(self.positive, Mock(return_value=ModelResponse("invalid"))),
            evaluate_case(self.negative, Mock(side_effect=TimeoutError)),
        ]
        metrics = calculate_metrics(results)
        self.assertEqual(metrics, {
            "attempted_cases": 8,
            "classified_cases": 6,
            "true_positives": 2,
            "true_negatives": 1,
            "false_positives": 1,
            "false_negatives": 2,
            "invalid_responses": 1,
            "execution_failures": 1,
            "precision": rate(2, 3),
            "recall": rate(2, 4),
            "accuracy": rate(3, 6),
            "classification_coverage": rate(6, 8),
            "successful_and_correct": rate(3, 8),
        })
        self.assertAlmostEqual(metrics["precision"]["value"], 2 / 3)
        self.assertEqual(metrics["recall"]["value"], 0.5)
        self.assertEqual(metrics["successful_and_correct"], {"numerator": 3, "denominator": 8, "value": 0.375})

    def test_zero_denominators_are_undefined(self):
        only_negative = evaluate_case(self.negative, Mock(return_value=response(False)))
        invalid = evaluate_case(self.positive, Mock(return_value=ModelResponse("invalid")))
        for results in ([], [only_negative], [invalid]):
            with self.subTest(results=results):
                metrics = calculate_metrics(results)
                for key in ("precision", "recall"):
                    self.assertEqual(metrics[key], {"numerator": 0, "denominator": 0, "value": None})
        self.assertEqual(calculate_metrics([])["classification_coverage"], rate(0, 0))
        self.assertEqual(calculate_metrics([invalid])["accuracy"], rate(0, 0))
        self.assertEqual(calculate_metrics([invalid])["successful_and_correct"], rate(0, 1))

    def test_repeated_run_consistency(self):
        cases = self.dataset.cases[:4]
        outputs = [
            [response(True), response(False), response(False), None],
            [response(True), response(True), None, ModelResponse("invalid")],
        ]
        runs = []
        for run_outputs in outputs:
            model = Mock(side_effect=run_outputs)
            runs.append([evaluate_case(case, model) for case in cases])
        summary = classification_consistency(runs)
        self.assertEqual([row["status"] for row in summary], [
            "consistent", "inconsistent", "incomplete", "incomplete",
        ])
        self.assertEqual(summary[1]["classifications"], [False, True])
        self.assertEqual(summary[2]["classifications"], [False, None])
        self.assertEqual(summary[3]["valid_classifications"], 0)
        self.assertEqual(summary[3]["outcomes"], ["invalid_response", "invalid_response"])
        self.assertEqual(classification_consistency(runs[:1]), [])
        with self.assertRaises(ValueError):
            classification_consistency([runs[0], list(reversed(runs[1]))])

    def test_dataset_is_balanced_and_samples_are_python(self):
        cases = self.dataset.cases
        self.assertEqual(len(cases), 6)
        self.assertEqual(sum(case.ground_truth.is_vulnerable for case in cases), 3)
        self.assertEqual([case.id for case in cases], [f"case-{n:02d}" for n in range(1, 7)])
        for case in cases:
            ast.parse(case.sample.source_code)
            with self.subTest(case=case.id):
                peers = [peer for peer in cases if peer.id != case.id and peer.description == case.description]
                self.assertEqual(len(peers), 1)
                self.assertEqual(case.sample.assumptions, peers[0].sample.assumptions)
                self.assertNotEqual(case.ground_truth.is_vulnerable, peers[0].ground_truth.is_vulnerable)

    def test_dataset_validation(self):
        for location, value in (
            (("cases",), []),
            (("cases", 1, "id"), self.positive.id),
            (("cases", 0, "ground_truth", "is_vulnerable"), "true"),
            (("cases", 0, "ground_truth", "cwe"), None),
            (("cases", 1, "ground_truth", "cwe"), "CWE-89"),
            (("cases", 0, "ground_truth", "explanation"), ""),
            (("cases", 0, "sample", "source_code"), "   "),
            (("cases", 0, "sample", "assumptions"), ""),
        ):
            with self.subTest(location=location, value=value):
                dataset = json.loads(DATASET.read_bytes())
                parent = dataset
                for key in location[:-1]:
                    parent = parent[key]
                parent[location[-1]] = value
                with self.assertRaises(ValidationError):
                    Dataset.model_validate(dataset)

    def test_ollama_adapter_normalizes_completion_and_records_usage(self):
        prompt = "Return a JSON classification."
        model = Mock()
        model.invoke.return_value = Mock(
            text=response(True).text, response_metadata={"done_reason": "stop"},
            usage_metadata={"input_tokens": 20, "output_tokens": 15, "total_tokens": 35},
        )
        with patch("langchain_ollama.ChatOllama", return_value=model) as constructor:
            result = evaluate_case(self.positive, baseline_eval.chat_invoker(baseline_eval.DEFAULT_MODEL, prompt))
        constructor.assert_called_once_with(model=baseline_eval.DEFAULT_MODEL, **baseline_eval.OLLAMA_OPTIONS)
        model.invoke.assert_called_once_with(baseline_eval.build_messages(prompt, self.positive.sample))
        self.assertEqual(result.outcome, "TP")
        self.assertEqual(result.stop_reason, "end_turn")
        self.assertEqual(result.token_usage["total_tokens"], 35)

    def test_hosted_adapter_reads_course_settings_and_uses_chat_completions(self):
        requests = []

        def complete(request):
            requests.append(request)
            return httpx.Response(200, json={
                "id": "fixture", "object": "chat.completion", "created": 0, "model": "glm-5.3-flash",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": response(True).text}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 15, "total_tokens": 35},
            })

        settings = {
            "OPENAI_API_KEY": "fixture-key",
            "OPENAI_BASE_URL": "https://api.cheaperinference.com/v1",
        }
        with httpx.Client(transport=httpx.MockTransport(complete)) as client, patch.object(
            course_chat, "course_settings", return_value=settings,
        ), patch("langchain_openai.ChatOpenAI", side_effect=lambda **options: ChatOpenAI(http_client=client, **options)):
            model_id = course_chat.chat_model_id(baseline_eval.DEFAULT_MODEL)
            result = evaluate_case(self.positive, baseline_eval.chat_invoker(model_id, "Return JSON."))

        request, = requests
        self.assertEqual(str(request.url), "https://api.cheaperinference.com/v1/chat/completions")
        self.assertEqual(request.headers["authorization"], "Bearer fixture-key")
        body = json.loads(request.content)
        self.assertEqual(body["model"], "glm-5.3-flash")
        self.assertEqual(body["response_format"], {"type": "json_object"})
        self.assertEqual(result.outcome, "TP")
        self.assertEqual(result.token_usage["total_tokens"], 35)


    def test_cli_saves_repeated_runs(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()) as console:
            prompt_file = Path(folder) / "prompt.txt"
            prompt_file.write_text("Custom prompt", encoding="utf-8")
            output = Path(folder) / "reports" / "result.json"
            model = Mock(return_value=response(False))
            with patch.object(baseline_eval, "chat_invoker", return_value=model) as adapter:
                result = baseline_eval.main([
                    "--output", str(output), "--runs", "2",
                    "--model", "example-model", "--prompt", str(prompt_file),
                ])
            report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result, 0)
        adapter.assert_called_once_with(
            "example-model", "Custom prompt",
        )
        self.assertEqual(model.call_count, 12)
        self.assertEqual(report["prompt"], "Custom prompt")
        self.assertEqual(report["model_id"], "example-model")
        self.assertEqual(report["aggregate_metrics"]["successful_and_correct"], rate(6, 12))
        self.assertEqual(report["runs"][0]["cases"][0]["outcome"], "FN")
        self.assertTrue(report["runs"][0]["cases"][0]["ground_truth"]["is_vulnerable"])
        self.assertEqual(report["case_consistency"][0]["status"], "consistent")
        self.assertIn("6/12", console.getvalue())

    def test_default_run_saves_report_when_every_invocation_fails(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            exercise_dir = Path(folder)
            (exercise_dir / "dataset.json").write_bytes(DATASET.read_bytes())
            model = Mock(side_effect=TimeoutError)
            with patch.object(baseline_eval, "EXERCISE_DIR", exercise_dir), patch.object(
                baseline_eval, "chat_invoker", return_value=model
            ) as adapter:
                (exercise_dir / "prompts").mkdir()
                (exercise_dir / "prompts" / "baseline.txt").write_text("Default prompt", encoding="utf-8")
                result = baseline_eval.main([])
            output, = (exercise_dir / "results").glob("baseline-*.json")
            report = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result, 1)
        adapter.assert_called_once_with(
            baseline_eval.DEFAULT_MODEL, "Default prompt",
        )
        self.assertEqual(model.call_count, 6)
        self.assertEqual(report["aggregate_metrics"]["execution_failures"], 6)
        self.assertEqual(report["aggregate_metrics"]["successful_and_correct"]["value"], 0)
        self.assertEqual(report["aggregate_metrics"]["true_negatives"], 0)
        self.assertEqual(report["case_consistency"], [])

    def test_save_report_preserves_existing_files_and_supports_no_hardlinks(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "result.json"
            with patch("baseline_eval.os.link", side_effect=OSError(errno.ENOTSUP, "unsupported")):
                baseline_eval.save_report(output, {"result": "first"})
                with self.assertRaises(FileExistsError):
                    baseline_eval.save_report(output, {"result": "second"})
            self.assertEqual(json.loads(output.read_bytes()), {"result": "first"})
            self.assertEqual(list(Path(folder).iterdir()), [output])


if __name__ == "__main__":
    unittest.main()
