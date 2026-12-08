import json
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

from langsmith.utils import tracing_is_enabled
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ex22_data import FIXTURES, SPLITS, Calibration, Scores, load_calibration, load_split
from evaluation import Dataset, ModelResponse, Sample, calculate_metrics, evaluate_case
from experiments import Gates, compare_reports, report_quality, scripted_reports
from llm_judge_eval import Judgment, LLMJudge, calibrate
from run_eval import calibration_demo, main
from trace_review import diagnose_trace, local_trace
from failure_demo import demonstrate

GOOD = {
    "status": "scored",
    "scores": {"evidence_grounding": 2, "security_reasoning": 2, "completeness": 2, "remediation_relevance": None},
    "justification": "The response accurately cites the conditions.",
}


class AdvancedEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.calibration, self.cases = load_calibration()
        self.item = self.calibration.responses[0]
        self.case = self.cases[self.item.case_id]

    def test_binary_metrics_ignore_judge_and_do_not_score_errors_as_safe(self):
        result = evaluate_case(self.case, Mock(return_value=ModelResponse(self.item.prediction.model_dump_json())))
        invalid = evaluate_case(self.case, Mock(return_value=ModelResponse('{"is_vulnerable":"true"}')))
        failed = evaluate_case(self.case, Mock(side_effect=TimeoutError("private token")))
        metrics = calculate_metrics([result, invalid, failed])
        self.assertEqual([result.outcome, invalid.outcome, failed.outcome], ["TP", "invalid_response", "execution_failure"])
        self.assertIsNone(failed.prediction)
        self.assertEqual(failed.error, {"type": "TimeoutError"})
        self.assertEqual(metrics["successful_and_correct"]["denominator"], 3)
        self.assertIsNone(calculate_metrics([invalid, failed])["precision"]["value"])

    def test_analyzer_sees_sample_and_judge_sees_only_allowed_reference_fields(self):
        analyze = Mock(return_value=ModelResponse(self.item.prediction.model_dump_json()))
        result = evaluate_case(self.case, analyze)
        sample = analyze.call_args.args[0]
        self.assertIsInstance(sample, Sample)
        self.assertNotIn(self.case.ground_truth.explanation, sample.model_dump_json())
        provider = Mock(return_value=ModelResponse(json.dumps(GOOD)))
        reviewed = LLMJudge(provider).evaluate_response(self.case, result.prediction)
        payload = json.loads(provider.call_args.args[0].context)
        self.assertEqual(reviewed["status"], "scored")
        self.assertEqual(payload["trusted_reference"], self.case.ground_truth.model_dump())
        self.assertEqual(payload["untrusted_responses"]["response"], result.prediction.model_dump())
        self.assertNotIn("model_id", json.dumps(payload))

    def test_missing_invalid_and_unresolved_scores(self):
        invalid_responses = [
            {**GOOD, "scores": None}, {**GOOD, "status": "unresolved"},
            {**GOOD, "scores": {"evidence_grounding": 1}},
            {**GOOD, "scores": {**GOOD["scores"], "evidence_grounding": True}},
            {**GOOD, "scores": {**GOOD["scores"], "completeness": 3}},
            {**GOOD, "scores": {**GOOD["scores"], "security_reasoning": -1}},
            {**GOOD, "scores": {**GOOD["scores"], "completeness": "2"}},
        ]
        for payload in invalid_responses:
            with self.subTest(payload=payload):
                reply = Mock(return_value=ModelResponse(json.dumps(payload)))
                result = LLMJudge(reply).evaluate_response(self.case, self.item.prediction)
                self.assertEqual(result["status"], "invalid_judgment")
                self.assertIsNone(result["judgment"])
        unresolved = {"status": "unresolved", "scores": None, "justification": "Source unavailable."}
        self.assertEqual(Judgment.model_validate(unresolved).status, "unresolved")
        result = LLMJudge(Mock(side_effect=TimeoutError("private detail"))).evaluate_response(
            self.case, self.item.prediction
        )
        self.assertEqual(result["status"], "judge_execution_failure")
        self.assertIsNone(result["judgment"])
        self.assertEqual(result["error"], {"type": "TimeoutError"})

    def test_judge_rejects_duplicate_and_truncated_json(self):
        valid = json.dumps(GOOD)
        replies = [ModelResponse(valid, stop_reason="max_tokens"),
                   ModelResponse(valid.replace('"scored"', '"scored","status":"scored"', 1))]
        for response in replies:
            self.assertEqual(LLMJudge(lambda _: response).evaluate_response(
                self.case, self.item.prediction
            )["status"], "invalid_judgment")
        self.assertEqual(LLMJudge(lambda _: ModelResponse("```json\n"+valid+"\n```")).evaluate_response(
            self.case, self.item.prediction
        )["status"], "scored")

    def test_dataset_versions_ids_and_calibration_references(self):
        sets = {split: load_split(split)[0] for split in SPLITS}
        self.assertEqual(sets["regression"].version, "1.0")
        ids = [{case.id for case in value.cases} for value in sets.values()]
        self.assertEqual(len(set.union(*ids)), sum(map(len, ids)))
        with self.assertRaises(ValidationError):
            Dataset(version="test", cases=[self.case, self.case])
        with self.assertRaises(ValidationError):
            Scores.model_validate({**GOOD["scores"], "evidence_grounding": 9})
        with self.assertRaises(ValidationError):
            Calibration(version="invalid", responses=[self.item, self.item])
        altered = json.loads((FIXTURES / "calibration.json").read_text())
        altered["responses"][0]["case_id"] = "nonexistent"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text(json.dumps(altered))
            with self.assertRaisesRegex(ValueError, "unknown case"):
                load_calibration(path)

    def test_aggregate_improvement_does_not_hide_regression(self):
        before, after, gates = scripted_reports()
        report = compare_reports(before, after, gates)
        self.assertEqual(report["baseline"]["metrics"]["successful_and_correct"]["numerator"], 2)
        self.assertEqual(report["variant"]["metrics"]["successful_and_correct"]["numerator"], 5)
        events = {event["case_id"]: event["events"] for event in report["case_events"]}
        self.assertEqual(events["case-01"], ["lost_detection"])
        self.assertEqual(events["case-02"], ["resolved_false_positive"])
        self.assertEqual(events["case-05"], ["resolved_execution_failure"])
        self.assertEqual(events["case-06"], ["new_detection"])
        self.assertFalse(report["acceptance"]["passed"])
        self.assertTrue(all(check["passed"] for check in report["acceptance"]["checks"][1:]))
        self.assertEqual(compare_reports(after, before)["case_events"][1]["events"], ["new_false_positive"])
        with self.assertRaisesRegex(ValueError, "labeled vulnerable"):
            compare_reports(before, after, Gates(required_vulnerable_cases=["case-03"]))

    def test_incompatible_datasets_and_repetitions_fail_and_repeats_are_visible(self):
        before, after, _ = scripted_reports()
        with self.assertRaisesRegex(ValueError, "dataset"):
            compare_reports(before, after.model_copy(update={"dataset": before.dataset.model_copy(update={"version": "x"})}))
        with self.assertRaisesRegex(ValueError, "number of repetitions"):
            compare_reports(before, after.model_copy(update={"runs": after.runs * 2}))
        before_twice = before.model_copy(update={"runs": before.runs + after.runs})
        after_twice = after.model_copy(update={"runs": after.runs * 2})
        report = compare_reports(before_twice, after_twice)
        rows = {name: left for name, left, _ in report["comparison"]}
        self.assertIn("inconsistent", rows["case-01"])
        self.assertEqual(report["variant"]["repetitions"], 2)

    def test_gate_catches_failures_even_with_perfect_precision_and_recall(self):
        before, after, _ = scripted_reports()
        case_data, _ = load_split("regression")
        rows = []
        for case in case_data.cases:
            if case.ground_truth.is_vulnerable:
                invoke = Mock(return_value=ModelResponse(self.item.prediction.model_dump_json()))
            else:
                invoke = Mock(side_effect=TimeoutError)
            rows.append(evaluate_case(case, invoke))
        variant = after.model_copy(update={"runs": [after.runs[0].model_copy(update={"cases": rows})]})
        acceptance = compare_reports(before, variant, Gates(min_recall=1.0, min_precision=1.0))["acceptance"]
        self.assertFalse(acceptance["passed"])
        checks = {row["metric"]: row for row in acceptance["checks"]}
        self.assertTrue(checks["precision"]["passed"])
        self.assertFalse(checks["execution_failure_rate"]["passed"])

    def test_saved_quality_refuses_wrong_dataset_and_keeps_failed_run_unjudged(self):
        before, after, _ = scripted_reports()
        judge = LLMJudge(Mock(return_value=ModelResponse(json.dumps(GOOD))))
        with self.assertRaisesRegex(ValueError, "matching dataset"):
            report_quality(before, after, *load_split("held-out"), judge)
        judge.invoke.assert_not_called()
        rows = report_quality(before, after, *load_split("regression"), judge)
        self.assertIsNone(rows[4]["rubric_deltas"])
        self.assertEqual(rows[4]["baseline"]["status"], "not_judged")
        self.assertEqual(rows[4]["baseline_outcome"], "execution_failure")
        self.assertEqual(judge.invoke.call_count, 11)

    def test_benchmark_cli_reuses_saved_report_contract_and_matching_conditions(self):
        def invoke(sample):
            vulnerable = "update_user_active" in sample.source_code
            text = json.dumps({
                "is_vulnerable": vulnerable,
                "vulnerability_type": "Broken object authorization" if vulnerable else None,
                "reason": "Scripted classification used to exercise the saved report format.",
            })
            return ModelResponse("```json\n" + text + "\n```")

        with tempfile.TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            prompt = Path(directory) / "prompt.txt"
            prompt.write_text("Fixture prompt with the shared JSON contract.", encoding="utf-8")
            settings = {"OPENAI_BASE_URL": "https://api.cheaperinference.com/v1"}
            with (patch("course_chat.course_settings", return_value=settings),
                  patch("run_eval.chat_invoker", return_value=invoke) as factory):
                self.assertEqual(main(["benchmark", "--prompt", str(prompt), "--output-dir", directory]), 0)
            first, second = (Path(directory) / name for name in ("baseline.json", "variant.json"))
            self.assertEqual(main(["compare", str(first), str(second)]), 0)
            self.assertEqual(factory.call_count, 2)
            before, after = (json.loads(path.read_text()) for path in (first, second))
            self.assertEqual((before["model_id"], after["model_id"]), ("deepseek-v4.1-flash-1017", "gpt-oss-120b"))
            self.assertTrue(all(call.kwargs["default_timeout"] == 120 for call in factory.call_args_list))
            self.assertEqual(before["inference_configuration"]["timeout_seconds"], 120)
            self.assertEqual(before["inference_configuration"], after["inference_configuration"])
            self.assertEqual(before["prompt"], prompt.read_text())
            self.assertEqual(after["prompt"], before["prompt"])
            self.assertEqual(before["dataset"], after["dataset"])
            self.assertEqual(before["aggregate_metrics"]["true_positives"], 1)

    def test_hosted_calibration_uses_deepseek_with_timeout_override(self):
        settings = {"OPENAI_BASE_URL": "https://api.cheaperinference.com/v1", "OPENAI_TIMEOUT_SECONDS": "150"}
        response = ModelResponse('{"status":"unresolved","scores":null,"justification":"Need source."}')
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            output = Path(directory) / "judge.json"
            with (patch("course_chat.course_settings", return_value=settings),
                  patch("run_eval.chat_invoker", return_value=Mock(return_value=response)) as factory):
                self.assertEqual(main(["calibrate", "--live", "--output", str(output)]), 0)
            result = json.loads(output.read_text())
        self.assertEqual(factory.call_args.args[0], "deepseek-v4.1-flash-1017")
        self.assertEqual(factory.call_args.kwargs["default_timeout"], 120)
        self.assertEqual(result["evaluator"]["inference"]["timeout_seconds"], 150)

    def test_calibration_disagreement_and_repeatability(self):
        result = calibration_demo(Namespace(pairwise=False, live=False, runs=2, judge_model="unused"))
        self.assertEqual(result["agreement_by_dimension"]["evidence_grounding"]["across_expected"]["numerator"], 8)
        self.assertEqual(result["repeatability_by_response"]["evidence-gap"]["completeness"], "inconsistent")
        wrong_reason = next(row for row in result["attempts"] if row["response_id"] == "right-label-wrong-reason")
        self.assertTrue(wrong_reason["classification_correct"])
        self.assertEqual(wrong_reason["expected"]["evidence_grounding"], 0)
        unavailable = LLMJudge(Mock(return_value=ModelResponse(
            '{"status":"unresolved","scores":null,"justification":"Need source"}'
        )))
        metrics = calibrate(self.calibration, self.cases, unavailable, 2)["agreement_by_dimension"]
        self.assertIsNone(metrics["evidence_grounding"]["among_scored"]["value"])
        self.assertEqual(metrics["evidence_grounding"]["across_expected"]["denominator"], 12)

    def test_pairwise_ids_flip_for_position_bias_and_anonymous_payload(self):
        first, second = self.calibration.responses[:2]
        invoke = Mock(return_value=ModelResponse('{"preferred":"A","justification":"First position."}'))
        result = LLMJudge(invoke).compare(self.case, first, second)
        self.assertFalse(result["order_consistent"])
        self.assertEqual([row["preferred_id"] for row in result["orders"]], [first.id, second.id])
        for call in invoke.call_args_list:
            names = json.loads(call.args[0].context)["untrusted_responses"]
            self.assertEqual(set(names), {"A", "B"})
            self.assertNotIn(first.id, names)

    def test_trace_replay_and_local_nesting_without_export(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trace.json"
            path.write_text(json.dumps({"kind": "mocked_handoffs", "runs": [
                demonstrate(True), demonstrate(False), demonstrate(False, recheck_policy=True),
            ]}))
            report = diagnose_trace(path)
            _, failed, fixed = report["runs"]
            self.assertEqual(failed["error"], "unsupported_reference")
            self.assertIsNone(failed["evaluation"]["final"])
            self.assertEqual(fixed["evaluation"]["rejected"], ["candidate-1"])
            self.assertIn("invoice-policy", {
                row["artifact_id"] for row in fixed["stage_status"][-1]["tool_requests"]
            })
            with patch.dict("os.environ", {"LANGSMITH_TRACING": "true"}), patch("langsmith.Client.create_run") as upload:
                local = local_trace(report)
            upload.assert_not_called()
            self.assertEqual(local["child_parent"], local["parent"])
            self.assertEqual(local["outputs"]["failed"], 2)
            forged = json.loads(path.read_text())
            forged["runs"][-1]["stages"][-1]["tool_requests"] = []
            path.write_text(json.dumps(forged))
            with self.assertRaisesRegex(ValueError, "Invalid saved validation provenance"):
                diagnose_trace(path)
            path.write_text('{"kind":"mocked_handoffs","runs":[]}')
            with self.assertRaises(ValueError):
                diagnose_trace(path)

    def test_exercise_disables_external_tracing_even_with_ambient_variables(self):
        with patch.dict("os.environ", {"LANGSMITH_TRACING": "true"}):
            with patch("run_eval.dispatch", side_effect=lambda _: self.assertFalse(tracing_is_enabled())):
                main(["compare"])
            with patch("langsmith.Client.create_run") as upload, redirect_stdout(StringIO()):
                self.assertEqual(main(["compare", "--enforce"]), 1)
            upload.assert_not_called()


if __name__ == "__main__":
    unittest.main()
