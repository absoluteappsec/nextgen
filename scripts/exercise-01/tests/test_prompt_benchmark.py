import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock, patch

from langchain_core.messages import AIMessage
from pydantic import ValidationError

EXERCISE_DIR = Path(__file__).resolve().parents[1]
BASELINE_DIR = EXERCISE_DIR.parent / "exercise-00a"
sys.path[:0] = [str(EXERCISE_DIR), str(BASELINE_DIR)]

import baseline_eval
import compare_results
from evaluation import Dataset, EVALUATION_VERSION, ModelResponse, Prediction

TASK_PROMPT = EXERCISE_DIR / "prompts" / "task-specific.txt"
FEW_SHOT_PROMPT = EXERCISE_DIR / "prompts" / "few-shot.txt"
NEGATIVE_JSON = '{"is_vulnerable":false,"vulnerability_type":null,"reason":"Example reason."}'


class PromptBenchmarkTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.dataset = Dataset.model_validate_json((BASELINE_DIR / "dataset.json").read_bytes())

    def run_benchmark(self, name, prompt=None, responses=None):
        output = self.folder / f"{name}.json"
        args = ["--runs", "2", "--output", str(output)]
        if prompt is not None:
            args += ["--prompt", str(prompt)]
        args += ["--model", baseline_eval.DEFAULT_MODEL]
        invoke = Mock(return_value=ModelResponse(NEGATIVE_JSON), side_effect=responses)

        def build_invoker(model_id, prompt_text, aws_configuration):
            aws_configuration.update(source_region="us-east-1", configured_profile="course-test")
            return invoke

        with patch.object(baseline_eval, "bedrock_invoker", side_effect=build_invoker), redirect_stdout(io.StringIO()):
            self.assertEqual(baseline_eval.main(args), 0)
        return output

    def test_alternate_prompts_change_only_the_system_message(self):
        custom = self.folder / "my-task-specific.txt"
        custom.write_text(TASK_PROMPT.read_text(encoding="utf-8") + "\nUse one sentence for the reason.\n", encoding="utf-8")
        expected_paths = [BASELINE_DIR / "prompts" / "baseline.txt", TASK_PROMPT, custom, FEW_SHOT_PROMPT]
        reports = []
        for index, path in enumerate(expected_paths):
            output = self.folder / f"experiment-{index}.json"
            argv = ["--runs", "2", "--output", str(output)]
            if index:
                argv += ["--prompt", str(path)]
            prompt = path.read_bytes().decode("utf-8")
            model = Mock()
            model.client.meta.region_name = "us-east-1"
            model.invoke.return_value = AIMessage(content=NEGATIVE_JSON)
            with patch.dict(os.environ, {"AWS_DEFAULT_PROFILE": "course-test"}), patch("dotenv.load_dotenv"), patch(
                "langchain_aws.ChatBedrockConverse", return_value=model
            ) as constructor, redirect_stdout(io.StringIO()):
                self.assertEqual(baseline_eval.main(argv), 0)
            report = json.loads(output.read_bytes())
            reports.append(report)
            self.assertEqual(report["model_id"], baseline_eval.DEFAULT_MODEL)
            self.assertEqual(report["prompt"], prompt)
            self.assertEqual(report["aws_configuration"], {
                "source_region": "us-east-1", "configured_profile": "course-test",
            })
            self.assertEqual(report["evaluation_configuration"], {
                "version": EVALUATION_VERSION,
                "prediction_schema": Prediction.model_json_schema(),
            })
            constructor.assert_called_once()
            config = constructor.call_args.kwargs
            self.assertEqual(config["model_id"], baseline_eval.DEFAULT_MODEL)
            self.assertEqual({key: config[key] for key in baseline_eval.INFERENCE}, baseline_eval.INFERENCE)
            self.assertEqual(len(model.invoke.call_args_list), 12)
            for case, call in zip(self.dataset.cases * 2, model.invoke.call_args_list, strict=True):
                expected_input = f"Application assumptions:\n{case.sample.assumptions}\n\nSource code:\n{case.sample.source_code}"
                self.assertEqual(call.args, ([("system", prompt), ("human", expected_input)],))
                self.assertNotIn(case.ground_truth.explanation, prompt)
                self.assertNotIn(case.id, prompt)
            for run in report["runs"]:
                self.assertEqual([case["case_id"] for case in run["cases"]], [case.id for case in self.dataset.cases])
        for report in reports[1:]:
            for key in (
                "dataset", "inference_configuration", "aws_configuration", "evaluation_configuration", "aggregate_metrics",
            ):
                self.assertEqual(report[key], reports[0][key])

    def test_few_shot_extends_the_task_prompt_with_independent_examples(self):
        task_prompt = TASK_PROMPT.read_text(encoding="utf-8")
        few_shot_prompt = FEW_SHOT_PROMPT.read_text(encoding="utf-8")
        self.assertTrue(few_shot_prompt.startswith(task_prompt))
        examples = [
            Prediction.model_validate_json(line)
            for line in few_shot_prompt.splitlines() if line.startswith('{"is_vulnerable"')
        ]
        self.assertEqual([answer.is_vulnerable for answer in examples], [True, False, True, False])
        for case in self.dataset.cases:
            for prompt in (task_prompt, few_shot_prompt):
                self.assertNotIn(case.sample.source_code, prompt)
                self.assertNotIn(case.sample.assumptions, prompt)

    def test_compare_compatible_reports_with_failures_and_partial_usage(self):
        baseline_file = self.run_benchmark("baseline")
        right_answer = ModelResponse(
            '{"is_vulnerable":true,"vulnerability_type":"Broken access control","reason":"Example."}',
            token_usage={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        )
        bad_answer = ModelResponse("bad JSON", token_usage={"input_tokens": 5})
        responses = [right_answer, bad_answer, TimeoutError("no response")] + [ModelResponse(NEGATIVE_JSON)] * 9
        variant_file = self.run_benchmark("variant", FEW_SHOT_PROMPT, responses)
        with redirect_stdout(io.StringIO()) as console, redirect_stderr(io.StringIO()) as errors:
            status = compare_results.main([str(baseline_file), str(variant_file)])
        self.assertEqual(status, 0)
        self.assertEqual(errors.getvalue(), "")
        output = console.getvalue()
        self.assertIn("Successful and correct", output)
        self.assertIn("50.0% (6/12)", output)
        self.assertIn("Input tokens", output)
        self.assertIn("15 (2/12 reported)", output)
        self.assertIn("unavailable (0/12 reported)", output)
        self.assertIn("TP, FN [inconsistent]", output)
        self.assertIn("invalid_response, TN [incomplete]", output)
        self.assertIn("execution_failure, TN [incomplete]", output)

        baseline = compare_results.SavedReport.model_validate_json(baseline_file.read_bytes())
        variant = compare_results.SavedReport.model_validate_json(variant_file.read_bytes())
        rows = {label: (left, right) for label, left, right in compare_results.comparison_rows(baseline, variant)}
        self.assertEqual(rows["Invalid responses"], ("0", "1"))
        self.assertEqual(rows["Execution failures"], ("0", "1"))
        self.assertEqual(rows["Accuracy on classified cases"], ("50.0% (6/12)", "50.0% (5/10)"))
        self.assertEqual(rows["Successful and correct"], ("50.0% (6/12)", "41.7% (5/12)"))

    def test_incompatible_settings_warn_and_skip_comparison(self):
        baseline = self.run_benchmark("baseline")
        original = json.loads(self.run_benchmark("variant", TASK_PROMPT).read_bytes())
        mismatches = [
            (("model_id",), "different-model", "model identifier"),
            (("inference_configuration", "temperature"), 0.5, "inference configuration"),
            (("aws_configuration", "source_region"), "eu-west-2", "AWS source region"),
            (("aws_configuration", "configured_profile"), "another-course", "configured AWS profile"),
            (("dataset", "sha256"), "a" * 64, "dataset version or hash"),
            (("evaluation_configuration", "version"), EVALUATION_VERSION + 1, "evaluation scoring version"),
            (("evaluation_configuration", "prediction_schema"), {"type": "array"}, "prediction schema"),
            (("report_version",), 2, "supported Exercise 00a report"),
            (("runs",), original["runs"][:1], "number of repetitions"),
        ]
        variant = self.folder / "incompatible.json"
        for location, value, expected_message in mismatches:
            with self.subTest(location=location):
                data = deepcopy(original)
                parent = data
                for key in location[:-1]:
                    parent = parent[key]
                parent[location[-1]] = value
                variant.write_text(json.dumps(data), encoding="utf-8")
                with redirect_stdout(io.StringIO()) as console, redirect_stderr(io.StringIO()) as errors:
                    self.assertEqual(compare_results.main([str(baseline), str(variant)]), 1)
                self.assertIn(expected_message, errors.getvalue())
                self.assertNotIn("Precision", console.getvalue())

    def test_older_report_is_compared_provisionally(self):
        baseline = self.run_benchmark("baseline")
        data = json.loads(baseline.read_bytes())
        del data["evaluation_configuration"]
        del data["aws_configuration"]
        baseline.write_text(json.dumps(data), encoding="utf-8")
        variant = self.run_benchmark("variant", TASK_PROMPT)
        for left, right, missing in (
            (baseline, variant, "baseline"), (variant, baseline, "variant"), (baseline, baseline, "baseline and variant"),
        ):
            with redirect_stdout(io.StringIO()) as console:
                self.assertEqual(compare_results.main([str(left), str(right)]), 0)
            self.assertIn("Comparison is provisional", console.getvalue())
            self.assertIn(f"metadata in {missing}.", console.getvalue())
            self.assertIn("AWS source region unverified.", console.getvalue())

    def test_rejects_malformed_report_and_impossible_outcomes(self):
        baseline = self.run_benchmark("baseline")
        malformed = self.folder / "bad.json"
        malformed.write_text("{", encoding="utf-8")
        with redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(compare_results.main([str(baseline), str(malformed)]), 1)
        self.assertIn("could not read a supported Exercise 00a report", errors.getvalue())

        data = json.loads(baseline.read_bytes())
        data["runs"][0]["cases"][1]["prediction"] = None
        with self.assertRaisesRegex(ValidationError, "disagrees with its prediction"):
            compare_results.SavedReport.model_validate(data)

        data = json.loads(baseline.read_bytes())
        data["runs"][1]["cases"].reverse()
        with self.assertRaisesRegex(ValidationError, "same order"):
            compare_results.SavedReport.model_validate(data)


if __name__ == "__main__":
    unittest.main()
