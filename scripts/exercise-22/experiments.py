"""Read and compare existing Exercise 00a reports."""

import json
import sys
from collections import defaultdict
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field

from ex22_data import FIXTURES, SCRIPTS, load_split

sys.path.insert(0, str(SCRIPTS / "exercise-01"))

from compare_results import SavedReport, check_compatibility, comparison_rows
from evaluation import EVALUATION_VERSION, ModelResponse, Prediction, StrictModel, calculate_metrics, evaluate_case, rate

BASELINE_PROMPT = SCRIPTS / "exercise-00a/prompts/baseline.txt"
RateLimit = Annotated[float, Field(ge=0, le=1)]


class Gates(StrictModel):
    required_vulnerable_cases: list[str] = Field(default_factory=list)
    min_precision: RateLimit = 0.0
    min_recall: RateLimit = 0.0
    max_invalid_rate: RateLimit = 1.0
    max_execution_failure_rate: RateLimit = 0.0
    min_classification_coverage: RateLimit = 0.0


class ScriptedComparison(Gates):
    source: Literal["scripted classroom demonstration"]
    baseline: dict[str, bool | Literal["failure"]]
    variant: dict[str, bool | Literal["failure"]]


def load_report(path):
    return SavedReport.model_validate_json(path.read_bytes())


def scripted_reports():
    script = ScriptedComparison.model_validate_json((FIXTURES / "regression.json").read_bytes())
    dataset, raw = load_split("regression")
    reports = []
    for name, labels in (("baseline", script.baseline), ("variant", script.variant)):
        if labels.keys() != {case.id for case in dataset.cases}:
            raise ValueError("Scripted outcomes must cover the regression dataset exactly")
        rows = []
        for case in dataset.cases:
            def invoke(_):
                value = labels[case.id]
                if value == "failure":
                    raise TimeoutError("Scripted timeout")
                return ModelResponse(json.dumps({
                    "is_vulnerable": value, "vulnerability_type": "Scripted finding" if value else None,
                    "reason": "Scripted fixture label for the regression demonstration.",
                }))

            rows.append(evaluate_case(case, invoke))
        reports.append(SavedReport(
            report_version=1, model_id=f"scripted-{name}", provider="scripted", dataset_split="regression",
            inference_configuration={"mode": "scripted"}, execution_configuration={"harness": "scripted"},
            evaluation_configuration={"version": EVALUATION_VERSION, "prediction_schema": Prediction.model_json_schema()},
            prompt=BASELINE_PROMPT.read_text(encoding="utf-8"),
            dataset={"version": dataset.version, "sha256": sha256(raw).hexdigest()},
            runs=[{"cases": rows}], execution_seconds=sum(row.execution_seconds for row in rows),
        ))
    baseline, variant = reports
    gates = Gates.model_validate(script.model_dump(include=set(Gates.model_fields)))
    return baseline, variant, gates


def end_to_end_recall(rows):
    return rate(sum(row.outcome == "TP" for row in rows), sum(row.ground_truth.is_vulnerable for row in rows))


def regression_events(baseline, variant):
    events = []
    for number, (left, right) in enumerate(zip(baseline.runs, variant.runs, strict=True), 1):
        for a, b in zip(left.cases, right.cases, strict=True):
            kinds = []
            if a.outcome != b.outcome:
                if b.outcome == "TP":
                    kinds.append("new_detection")
                if a.outcome == "TP":
                    kinds.append("lost_detection")
                if b.outcome == "FP":
                    kinds.append("new_false_positive")
                if a.outcome == "FP" and b.outcome == "TN":
                    kinds.append("resolved_false_positive")
            if b.outcome in ("execution_failure", "invalid_response"):
                kinds.append(b.outcome)
            elif a.outcome in ("execution_failure", "invalid_response"):
                kinds.append(f"resolved_{a.outcome}")
            if kinds:
                events.append({"run": number, "case_id": a.case_id, "baseline": a.outcome,
                               "variant": b.outcome, "events": kinds})
    return events


def check_gates(variant, gates):
    by_case = defaultdict(list)
    for run in variant.runs:
        for row in run.cases:
            by_case[row.case_id].append(row)
    if any(not by_case[case] or not by_case[case][0].ground_truth.is_vulnerable
           for case in gates.required_vulnerable_cases):
        raise ValueError("Required regression case must exist and be labeled vulnerable")
    checks = []
    for case in gates.required_vulnerable_cases:
        rows = by_case[case]
        checks.append({"kind": "required_case_every_run", "case_id": case,
                       "observed": rate(sum(row.outcome == "TP" for row in rows), len(rows)),
                       "passed": all(row.outcome == "TP" for row in rows)})
    rows = [row for run in variant.runs for row in run.cases]
    metrics = calculate_metrics(rows)
    for key, value, threshold in (
        ("precision", metrics["precision"], gates.min_precision),
        ("end_to_end_recall", end_to_end_recall(rows), gates.min_recall),
        ("invalid_rate", rate(metrics["invalid_responses"], len(rows)), gates.max_invalid_rate),
        ("execution_failure_rate", rate(metrics["execution_failures"], len(rows)), gates.max_execution_failure_rate),
        ("classification_coverage", metrics["classification_coverage"], gates.min_classification_coverage),
    ):
        checks.append({"kind": "empirical_threshold", "metric": key, "observed": value, "threshold": threshold,
                       "passed": value["value"] is not None and (
                           value["value"] <= threshold if key in {"invalid_rate", "execution_failure_rate"}
                           else value["value"] >= threshold
                       )})
    return {"passed": all(check["passed"] for check in checks), "checks": checks}


def compare_reports(baseline, variant, gates=None):
    mismatches, caveats = check_compatibility(baseline, variant, allow_model_change=True)
    if mismatches:
        raise ValueError(f"Incompatible reports: {', '.join(mismatches)}")
    changed = []
    for key, left, right in (
        ("model", baseline.model_id, variant.model_id), ("prompt", baseline.prompt, variant.prompt),
        ("execution_configuration", baseline.execution_configuration, variant.execution_configuration),
    ):
        if left != right:
            changed.append(key)
    if len(changed) > 1:
        caveats.append("Multiple settings changed. The comparison cannot attribute differences to one setting.")
    configurations = []
    for report in (baseline, variant):
        rows = [row for run in report.runs for row in run.cases]
        harness = (report.execution_configuration or {}).get("harness")
        configurations.append({
            "model_id": report.model_id, "provider": report.provider, "dataset_split": report.dataset_split,
            "inference": report.inference_configuration,
            "execution": report.execution_configuration, "evaluator": (
                report.evaluation_configuration.model_dump() if report.evaluation_configuration else None
            ),
            "aws": report.aws_configuration.model_dump(), "prompt_sha256": sha256(report.prompt.encode()).hexdigest(),
            "repetitions": len(report.runs), "classification_attempts": len(rows),
            "model_invocation_attempts": len(rows) if harness == "direct" else (0 if harness == "scripted" else None),
            "metrics": calculate_metrics(rows), "recall_across_all_vulnerable_attempts": end_to_end_recall(rows),
        })
    return {"dataset": baseline.dataset.model_dump(), "changed": changed, "caveats": caveats,
            "baseline": configurations[0], "variant": configurations[1],
            "comparison": comparison_rows(baseline, variant), "case_events": regression_events(baseline, variant),
            "acceptance": check_gates(variant, gates) if gates else None}


def report_quality(baseline, variant, dataset, raw, judge):
    # Prove provenance before joining the local source and references to the saved outcomes.
    expected = [(case.id, case.ground_truth) for case in dataset.cases]
    if any(report.dataset.sha256 != sha256(raw).hexdigest() or report.case_keys != expected
           or report.dataset.version != dataset.version for report in (baseline, variant)):
        raise ValueError("Quality review requires the original matching dataset and case order")
    rows = []
    for number, (left, right) in enumerate(zip(baseline.runs, variant.runs, strict=True), 1):
        for case, a, b in zip(dataset.cases, left.cases, right.cases, strict=True):
            quality = [
                judge.evaluate_response(case, row.prediction) if row.prediction else
                {"status": "not_judged", "reason": row.outcome}
                for row in (a, b)
            ]
            scores = [(row.get("judgment") or {}).get("scores") for row in quality]
            changes = None
            if all(score is not None for score in scores):
                changes = {key: scores[1][key] - scores[0][key] if None not in (scores[0][key], scores[1][key])
                           else None for key in scores[0]}
            rows.append({"run": number, "case_id": case.id, "baseline_outcome": a.outcome,
                         "variant_outcome": b.outcome, "baseline": quality[0], "variant": quality[1],
                         "rubric_deltas": changes})
    return rows
