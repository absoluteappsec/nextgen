"""Compare saved Exercise 00a reports without calling a model."""

import argparse
import sys
from pathlib import Path
from typing import Literal, Self

from pydantic import ConfigDict, Field, model_validator

# The exercises are standalone scripts, so put the shared evaluator on the import path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "exercise-00a"))

from evaluation import (
    CaseResult,
    EVALUATION_VERSION,
    GroundTruth,
    NonBlank,
    StrictModel,
    calculate_metrics,
    classification_consistency,
    classify,
)


class DatasetIdentity(StrictModel):
    version: NonBlank
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class EvaluationConfiguration(StrictModel):
    version: int
    prediction_schema: dict


class AwsConfiguration(StrictModel):
    source_region: str | None = None
    configured_profile: str | None = None


class SavedRun(StrictModel):
    # Other report fields are for display. The cases are the source of the scores.
    model_config = ConfigDict(extra="ignore")
    cases: list[CaseResult] = Field(min_length=1)


class SavedReport(StrictModel):
    model_config = ConfigDict(extra="ignore")
    report_version: Literal[1]
    model_id: str = Field(min_length=1)
    provider: str | None = None
    dataset_split: str | None = None
    inference_configuration: dict
    execution_configuration: dict | None = None
    aws_configuration: AwsConfiguration = Field(default_factory=AwsConfiguration)
    evaluation_configuration: EvaluationConfiguration | None = None
    prompt: str = Field(min_length=1)
    dataset: DatasetIdentity
    runs: list[SavedRun] = Field(min_length=1)
    execution_seconds: float = Field(ge=0, allow_inf_nan=False)

    @property
    def case_keys(self) -> list[tuple[str, GroundTruth]]:
        return [(result.case_id, result.ground_truth) for result in self.runs[0].cases]

    @model_validator(mode="after")
    def check_cases(self) -> Self:
        case_keys = self.case_keys
        if len({case_id for case_id, _ in case_keys}) != len(case_keys):
            raise ValueError("duplicate case IDs in report")
        for run in self.runs:
            if [(result.case_id, result.ground_truth) for result in run.cases] != case_keys:
                raise ValueError("all runs must have the same cases and ground truth in the same order")
            for result in run.cases:
                if result.prediction is None:
                    valid = result.outcome in ("invalid_response", "execution_failure")
                else:
                    valid = result.outcome == classify(
                        result.prediction.is_vulnerable, result.ground_truth.is_vulnerable
                    )
                if not valid:
                    raise ValueError(f"{result.case_id} has an outcome that disagrees with its prediction")
        return self


def check_compatibility(baseline: SavedReport, variant: SavedReport, *, allow_model_change=False) -> tuple[list[str], list[str]]:
    """Return mismatches that block comparison and caveats that allow it."""
    mismatches = []
    for label, left, right in (
        ("inference configuration", baseline.inference_configuration, variant.inference_configuration),
        ("dataset version or hash", baseline.dataset, variant.dataset),
        ("case IDs, ground truth, or ordering", baseline.case_keys, variant.case_keys),
        ("number of repetitions", len(baseline.runs), len(variant.runs)),
    ):
        if left != right:
            mismatches.append(label)
    if not allow_model_change and baseline.model_id != variant.model_id:
        mismatches.insert(0, "model identifier")
    if baseline.provider and variant.provider and baseline.provider != variant.provider:
        mismatches.append("provider")

    caveats = []
    left_eval = baseline.evaluation_configuration
    right_eval = variant.evaluation_configuration
    older_reports = [
        label for label, config in (("baseline", left_eval), ("variant", right_eval)) if config is None
    ]
    if older_reports:
        caveats.append(
            f"Missing schema and scoring metadata in {' and '.join(older_reports)}. "
            "Comparison is provisional. Rerun the affected configuration."
        )
    elif left_eval is not None and right_eval is not None:
        if left_eval.prediction_schema != right_eval.prediction_schema:
            mismatches.append("prediction schema")
    if any(config.version != EVALUATION_VERSION for config in (left_eval, right_eval) if config is not None):
        mismatches.append(f"evaluation scoring version (supported version: {EVALUATION_VERSION})")
    if not (baseline.provider == variant.provider and baseline.provider in {"ollama", "cheaperinference"}):
        for label, left, right in (
            ("AWS source region", baseline.aws_configuration.source_region, variant.aws_configuration.source_region),
            ("configured AWS profile", baseline.aws_configuration.configured_profile, variant.aws_configuration.configured_profile),
        ):
            if not left or not right:
                caveats.append(f"{label} unverified. Confirm both reports used the same AWS setup.")
            elif left != right:
                mismatches.append(label)
    if baseline.execution_configuration != variant.execution_configuration:
        caveats.append(
            "Execution configurations differ. Review the recorded context, instruction, harness, or skill settings."
        )
    elif baseline.prompt == variant.prompt and baseline.model_id == variant.model_id:
        caveats.append("Both reports used the same prompt. Differences reflect run-to-run variability.")
    return mismatches, caveats


def format_rate(metric: dict) -> str:
    value = "undefined" if metric["value"] is None else f"{metric['value']:.1%}"
    return f"{value} ({metric['numerator']}/{metric['denominator']})"


def token_summary(results: list[CaseResult], key: str) -> str:
    values = [
        result.token_usage[key]
        for result in results
        if result.token_usage is not None and isinstance(result.token_usage.get(key), int)
    ]
    if not values:
        return f"unavailable (0/{len(results)} reported)"
    return f"{sum(values):,} ({len(values)}/{len(results)} reported)"


def comparison_rows(baseline: SavedReport, variant: SavedReport) -> list[tuple[str, str, str]]:
    left_runs = [run.cases for run in baseline.runs]
    right_runs = [run.cases for run in variant.runs]
    left_cases = [result for run in left_runs for result in run]
    right_cases = [result for run in right_runs for result in run]
    left_metrics, right_metrics = calculate_metrics(left_cases), calculate_metrics(right_cases)

    rows = []
    for label, key in (
        ("Precision", "precision"),
        ("Recall on classified vulnerable cases", "recall"),
        ("Accuracy on classified cases", "accuracy"),
        ("Successful and correct", "successful_and_correct"),
        ("Classification coverage", "classification_coverage"),
    ):
        rows.append((label, format_rate(left_metrics[key]), format_rate(right_metrics[key])))
    for label, key in (
        ("Invalid responses", "invalid_responses"),
        ("Execution failures", "execution_failures"),
    ):
        rows.append((label, str(left_metrics[key]), str(right_metrics[key])))
    rows.append(("Elapsed time", f"{baseline.execution_seconds:.2f}s", f"{variant.execution_seconds:.2f}s"))
    for label, key in (
        ("Input tokens", "input_tokens"),
        ("Output tokens", "output_tokens"),
        ("Total tokens", "total_tokens"),
    ):
        rows.append((label, token_summary(left_cases, key), token_summary(right_cases, key)))

    left_consistency = {item["case_id"]: item["status"] for item in classification_consistency(left_runs)}
    right_consistency = {item["case_id"]: item["status"] for item in classification_consistency(right_runs)}
    rows.append(("", "", ""))
    rows.append(("Case outcomes in run order", "Baseline", "Variant"))
    for left, right in zip(zip(*left_runs, strict=True), zip(*right_runs, strict=True), strict=True):
        case_id = left[0].case_id
        left_outcomes = ", ".join(result.outcome for result in left)
        right_outcomes = ", ".join(result.outcome for result in right)
        if case_id in left_consistency:
            left_outcomes += f" [{left_consistency[case_id]}]"
            right_outcomes += f" [{right_consistency[case_id]}]"
        rows.append((case_id, left_outcomes, right_outcomes))
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="Saved reference report")
    parser.add_argument("variants", nargs="+", type=Path, help="Saved reports to compare against the reference")
    args = parser.parse_args(argv)

    try:
        baseline = SavedReport.model_validate_json(args.baseline.read_bytes())
    except (OSError, ValueError) as exc:
        parser.error(f"{args.baseline}: could not read a supported Exercise 00a report\n{exc}")

    exit_status = 0
    for path in args.variants:
        try:
            variant = SavedReport.model_validate_json(path.read_bytes())
        except (OSError, ValueError) as exc:
            print(f"Warning: {path}: could not read a supported Exercise 00a report\n{exc}", file=sys.stderr)
            exit_status = 1
            continue
        mismatches, caveats = check_compatibility(baseline, variant)
        if mismatches:
            print(f"Warning: {path}: incompatible {', '.join(mismatches)}. Comparison skipped.", file=sys.stderr)
            exit_status = 1
            continue

        print(f"\nBaseline: {args.baseline}\nVariant:  {path}")
        for caveat in caveats:
            print(f"Warning: {caveat}")
        rows = [("Metric", "Baseline", "Variant"), *comparison_rows(baseline, variant)]
        metric_width = max(len(label) for label, _, _ in rows)
        baseline_width = max(len(left) for _, left, _ in rows)
        for label, left, right in rows:
            print(f"{label:<{metric_width}}  {left:<{baseline_width}}  {right}".rstrip())
        print("Scores measure binary labels. Read the saved reasons to assess supporting evidence.")
    return exit_status


if __name__ == "__main__":
    raise SystemExit(main())
