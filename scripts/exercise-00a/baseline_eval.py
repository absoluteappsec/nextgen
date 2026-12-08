"""Run the introductory AppSec baseline against the configured chat provider.

Follow main() to see how a dataset becomes a report. The chat adapter
gets a response, and evaluation.py validates it and calculates the score.
"""

import argparse
import errno
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter

from evaluation import (
    Dataset,
    EVALUATION_VERSION,
    InvokeModel,
    ModelResponse,
    Prediction,
    Sample,
    calculate_metrics,
    classification_consistency,
    evaluate_case,
)

EXERCISE_DIR = Path(__file__).resolve().parent
DEFAULT_MODEL = "gemma4:e2b"
sys.path.insert(0, str(EXERCISE_DIR.parent))

from course_chat import (
    OLLAMA_OPTIONS, chat_completion_reason, chat_model_id, chat_options, chat_provider,
    create_chat_model, supports_chat_format, with_chat_format,
)


def build_messages(prompt: str, sample: Sample) -> list[tuple[str, str]]:
    """Send only the code and assumptions from the dataset case."""
    user_input = f"Application assumptions:\n{sample.assumptions}\n\nSource code:\n{sample.source_code}"
    if sample.question is not None:
        user_input += f"\n\nReview question:\n{sample.question}"
    if sample.context is not None:
        user_input += f"\n\nSupporting artifacts (JSON data):\n{sample.context}"
    return [
        ("system", prompt),
        ("human", user_input),
    ]


def chat_invoker(model_id: str, prompt: str, **options) -> InvokeModel:
    model = create_chat_model(model_id, **options)

    def invoke(sample: Sample) -> ModelResponse:
        reply = model.invoke(build_messages(prompt, sample))
        return ModelResponse(
            text=reply.text,
            token_usage=reply.usage_metadata,
            stop_reason=chat_completion_reason(reply),
        )

    return invoke


def print_metrics(metrics: dict, elapsed: float) -> None:
    print(
        f"  Classified {metrics['classified_cases']}/{metrics['attempted_cases']}  "
        f"TP {metrics['true_positives']}  TN {metrics['true_negatives']}  "
        f"FP {metrics['false_positives']}  FN {metrics['false_negatives']}"
    )
    print(
        f"  Invalid responses {metrics['invalid_responses']}/{metrics['attempted_cases']}  "
        f"Execution failures {metrics['execution_failures']}/{metrics['attempted_cases']}  "
        f"Time {elapsed:.2f}s"
    )
    for key, label in (
        ("precision", "Precision"),
        ("recall", "Recall on classified vulnerable cases"),
        ("accuracy", "Accuracy on classified cases"),
        ("classification_coverage", "Classification coverage"),
        ("successful_and_correct", "Successful and correct"),
    ):
        metric = metrics[key]
        value = "undefined" if metric["value"] is None else f"{metric['value']:.1%}"
        print(f"  {label}: {value} ({metric['numerator']}/{metric['denominator']})")


def save_report(output: Path, report: dict) -> None:
    payload = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=output.parent, delete_on_close=False
    ) as temporary:
        temporary.write(payload)
        temporary.close()
        try:
            # Publish the completed file atomically without replacing an existing report.
            os.link(temporary.name, output)
        except OSError as exc:
            if exc.errno not in (errno.ENOTSUP, errno.ENOSYS, errno.EPERM, errno.EINVAL):
                raise
            # Some filesystems do not support hard links.
            file = output.open("x", encoding="utf-8")
            try:
                with file:
                    file.write(payload)
            except BaseException:
                output.unlink(missing_ok=True)
                raise


def main(
    argv: list[str] | None = None,
    *,
    make_invoker=None,
    default_prompt: Path | None = None,
    default_model: str | None = None,
    inference_configuration: dict | None = None,
    report_metadata: dict | None = None,
    benchmark: tuple[Dataset, bytes] | None = None,
) -> int:
    """Load the inputs, run the cases in dataset order, and save the results."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=default_prompt is None)
    parser.add_argument("--model", default=chat_model_id(default_model or DEFAULT_MODEL), help="Model ID")
    parser.add_argument("--prompt", type=Path, default=default_prompt or EXERCISE_DIR / "prompts" / "baseline.txt")
    parser.add_argument("--runs", type=int, default=1, help="Number of passes through the dataset")
    parser.add_argument("--output", type=Path, help="New JSON result file")
    args = parser.parse_args(argv)
    if args.runs < 1:
        parser.error("--runs must be at least 1")

    timestamp = datetime.now(timezone.utc)
    output = args.output or EXERCISE_DIR / "results" / timestamp.strftime("baseline-%Y%m%dT%H%M%S-%fZ.json")
    try:
        if benchmark is None:
            dataset_bytes = (EXERCISE_DIR / "dataset.json").read_bytes()
            dataset = Dataset.model_validate_json(dataset_bytes)
        else:
            # Custom exercises pass the dataset view and the bytes identifying its fixed benchmark.
            dataset, dataset_bytes = benchmark
        prompt = args.prompt.read_bytes().decode("utf-8")
        if not prompt.strip():
            raise ValueError("The prompt file is empty")
        if output.exists():
            raise FileExistsError(f"Output file already exists: {output}")
        output.parent.mkdir(parents=True, exist_ok=True)
        invoker_factory = chat_invoker if make_invoker is None else make_invoker
        invoke = invoker_factory(args.model, prompt)
    except (OSError, ValueError, ImportError) as exc:
        parser.error(str(exc))

    print(f"Model {args.model} | Dataset {dataset.version} | {len(dataset.cases)} cases", flush=True)
    started = perf_counter()
    runs = []
    run_reports = []
    for number in range(1, args.runs + 1):
        print(f"\nRun {number}/{args.runs}", flush=True)
        run_started = perf_counter()
        results = []
        # Keep the case order fixed so students can compare the same inputs across runs.
        for case in dataset.cases:
            result = evaluate_case(case, invoke)
            results.append(result)
            expected = "vulnerable" if result.ground_truth.is_vulnerable else "non-vulnerable"
            detail = ""
            if result.prediction:
                predicted = "vulnerable" if result.prediction.is_vulnerable else "non-vulnerable"
                detail = f" | predicted {predicted}"
                if result.prediction.vulnerability_type:
                    detail += f" ({result.prediction.vulnerability_type})"
            elif result.error:
                detail = f" | {result.error.get('provider_code', result.error['type'])}"
            print(
                f"  {result.case_id} {result.description}: {result.outcome} "
                f"| expected {expected}{detail} | {result.execution_seconds:.2f}s",
                flush=True,
            )
        elapsed = perf_counter() - run_started
        metrics = calculate_metrics(results)
        print_metrics(metrics, elapsed)
        runs.append(results)
        run_reports.append({
            "run": number,
            "execution_seconds": elapsed,
            "metrics": metrics,
            "cases": [result.model_dump(mode="json") for result in results],
        })

    elapsed = perf_counter() - started
    # Pool individual attempts so the aggregate uses the full count of attempted cases.
    aggregate = calculate_metrics([result for run in runs for result in run])
    consistency = classification_consistency(runs)
    if consistency:
        print("\nAggregate across all runs")
        print_metrics(aggregate, elapsed)
        print("\nCase-level binary consistency")
        for case in consistency:
            print(
                f"  {case['case_id']}: {case['status']} "
                f"({case['valid_classifications']}/{case['attempted_runs']} classified) "
                f"| {', '.join(case['outcomes'])}"
            )

    # Save the prompt and a fingerprint of the dataset so later runs can be compared.
    report = {
        "provider": chat_provider(),
        **(report_metadata or {}),
        "report_version": 1,
        "timestamp": timestamp.isoformat(),
        "model_id": args.model,
        "inference_configuration": (
            inference_configuration if inference_configuration is not None
            else chat_options()
        ),
        "evaluation_configuration": {
            "version": EVALUATION_VERSION,
            "prediction_schema": Prediction.model_json_schema(),
        },
        "prompt": prompt,
        "dataset": {"version": dataset.version, "sha256": hashlib.sha256(dataset_bytes).hexdigest()},
        "runs": run_reports,
        "case_consistency": consistency,
        "execution_seconds": elapsed,
        "aggregate_metrics": aggregate,
    }
    try:
        save_report(output, report)
    except OSError as exc:
        parser.error(str(exc))
    print(f"\nResults saved to {output}")
    return 0 if aggregate["classified_cases"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
