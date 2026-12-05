"""Exercise 22. Compare saved results, calibrate a judge, and diagnose a regression."""

import argparse
import json
import sys
from collections import Counter
from hashlib import sha256
from pathlib import Path

from langsmith import tracing_context

from ex22_data import SPLITS, Scores, load_calibration, load_split
from baseline_eval import CLIENT_CONFIG, INFERENCE, bedrock_invoker, main as run_baseline, save_report
from evaluation import ModelResponse, rate
from experiments import BASELINE_PROMPT, Gates, compare_reports, load_report, report_quality, scripted_reports
from llm_judge_eval import DEFAULT_JUDGE, JUDGE_MAX_TOKENS, PAIRWISE, RUBRIC, RUBRIC_VERSION, LLMJudge, unwrap_response

ANALYSIS_MODELS = {
    "nova_micro": "us.amazon.nova-micro-v1:0",
    "nova_lite": "us.amazon.nova-lite-v1:0",
    "nova_2_lite": "us.amazon.nova-2-lite-v1:0",
    "llama4_scout": "us.meta.llama4-scout-17b-instruct-v1:0",
    "claude_haiku": "us.anthropic.claude-haiku-4-5-20251001-v1:0",
}

# These are intentionally imperfect scripted judge outputs, independent of the answer key.
SCRIPTED_REVIEWS = {
    "concise": ((2, 2, 2, 2),
                "The answer identifies the missing owner predicate and proposes binding the authenticated actor."),
    "verbose-wrong": ((1, 0, 0, None),
                      "The query binds the identifier. The answer gives binding credit for an ownership check."),
    "right-label-wrong-reason": ((0, 0, 1, 0),
                                 "The answer finds the query sink, but the value is bound and escaping does not add authorization."),
    "persuasive-terminology": ((0, 0, 0, None),
                               "The explanation ignores the bound SKU and does not show any change to SQL syntax."),
    "evidence-gap": ((2, 2, 1, None),
                     "The answer identifies interpolation and distinguishes unintended reads from unverified writes."),
    "unverified-claim": ((2, 1, 1, None),
                         "The source supports interpolation and unintended reads. The response supplies no artifact for the runtime claim."),
}


def scripted_judge(calibration):
    dimensions = list(Scores.model_fields)
    if {item.id for item in calibration.responses} != SCRIPTED_REVIEWS.keys():
        raise ValueError("Scripted judge requires the six teaching responses")
    response_ids = {item.prediction.reason: item.id for item in calibration.responses}
    observations = Counter()

    def invoke(sample):
        answer = json.loads(sample.context)["untrusted_responses"]["response"]
        response_id = response_ids[answer["reason"]]
        observations[response_id] += 1
        grades, justification = SCRIPTED_REVIEWS[response_id]
        scores = dict(zip(dimensions, grades, strict=True))
        # Demonstrate a repeatable source of score variability in the scripted walkthrough.
        if response_id == "evidence-gap" and observations[response_id] % 2 == 0:
            scores["completeness"] = 2
        return ModelResponse(json.dumps({
            "status": "scored", "scores": scores,
            "justification": justification,
        }))
    return LLMJudge(invoke)


def scripted_pairwise(_):
    return ModelResponse('{"preferred":"A","justification":"Scripted judge prefers the first position."}')


def judge_metadata(model_id, prompt, live):
    return {"source": "Bedrock" if live else "scripted demonstration", "model_id": model_id if live else None,
            "rubric_version": RUBRIC_VERSION, "prompt_sha256": sha256(prompt.encode()).hexdigest(),
            "inference": {**INFERENCE, "max_tokens": JUDGE_MAX_TOKENS, "client": CLIENT_CONFIG} if live else None}


def calibration_demo(args):
    from llm_judge_eval import calibrate

    calibration, cases = load_calibration()
    if args.pairwise:
        items = {item.id: item for item in calibration.responses}
        first, second = items["concise"], items["verbose-wrong"]
        judge = (LLMJudge(bedrock_invoker(args.judge_model, PAIRWISE, max_tokens=JUDGE_MAX_TOKENS))
                 if args.live else LLMJudge(scripted_pairwise))
        result = {"evaluator": judge_metadata(args.judge_model, PAIRWISE, args.live),
                  "version": calibration.version, "repetitions": args.runs, "case_id": first.case_id}
        trials = [judge.compare(cases[first.case_id], first, second) for _ in range(args.runs)]
        resolved = [trial for trial in trials if trial["order_consistent"] is not None]
        return {**result, "pairs": trials, "order_agreement": rate(
            sum(trial["order_consistent"] for trial in resolved), len(resolved)),
                "resolved_pairs": rate(len(resolved), len(trials))}
    judge = (LLMJudge(bedrock_invoker(args.judge_model, RUBRIC, max_tokens=JUDGE_MAX_TOKENS))
             if args.live else scripted_judge(calibration))
    return {"evaluator": judge_metadata(args.judge_model, RUBRIC, args.live),
            **calibrate(calibration, cases, judge, args.runs)}


def benchmark(args):
    dataset, raw = load_split(args.split)
    paths = [args.output_dir / name for name in ("baseline.json", "variant.json")]
    if any(path.exists() for path in paths):
        raise ValueError("Choose an output directory without baseline.json or variant.json")
    statuses = []
    for model, path in zip((args.first, args.second), paths, strict=True):
        statuses.append(run_baseline(
            ["--model", ANALYSIS_MODELS.get(model, model), "--runs", str(args.runs),
             "--prompt", str(args.prompt), "--output", str(path)],
            default_prompt=BASELINE_PROMPT, benchmark=(dataset, raw), make_invoker=benchmark_invoker,
            report_metadata={"dataset_split": args.split, "provider": "aws-bedrock",
                             "execution_configuration": {"harness": "direct", "tools": [], "skill": None,
                                                         "response_envelope": "raw_or_single_json_fence"}},
        ))
    print(json.dumps(compare_reports(*(load_report(path) for path in paths)), indent=2))
    return max(statuses)


def benchmark_invoker(model_id, prompt, aws_configuration):
    invoke = bedrock_invoker(model_id, prompt, aws_configuration)
    return lambda sample: unwrap_response(invoke(sample))


def load_comparison(args):
    if args.baseline is None:
        return scripted_reports()
    return load_report(args.baseline), load_report(args.variant), None


def dispatch(args):
    if args.command == "benchmark":
        return benchmark(args)
    if args.command == "calibrate":
        result = calibration_demo(args)
    elif args.command == "trace":
        from trace_review import diagnose_trace, local_trace
        result = diagnose_trace(args.input)
        if args.langsmith_local:
            result["langsmith_local"] = local_trace(result)
    else:
        baseline, variant, gates = load_comparison(args)
        if args.gates:
            gates = Gates.model_validate_json(args.gates.read_bytes())
        result = compare_reports(baseline, variant, gates)
        if args.baseline is None:
            result["source"] = "scripted classroom demonstration"
        if args.judge_model:
            dataset, raw = load_split(args.split)
            judge = LLMJudge(bedrock_invoker(args.judge_model, RUBRIC, max_tokens=JUDGE_MAX_TOKENS))
            result["judge_evaluator"] = judge_metadata(args.judge_model, RUBRIC, True)
            result["quality"] = report_quality(baseline, variant, dataset, raw, judge)
    if args.output:
        save_report(args.output, result)
    print(json.dumps(result, indent=2))
    return int(args.command == "compare" and args.enforce and not result["acceptance"]["passed"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    compare = commands.add_parser("compare", help="Compare existing reports or run the scripted regression")
    compare.add_argument("baseline", type=Path, nargs="?")
    compare.add_argument("variant", type=Path, nargs="?")
    compare.add_argument("--gates", type=Path, help="Optional JSON acceptance criteria")
    compare.add_argument("--enforce", action="store_true", help="Exit 1 if a gate fails")
    compare.add_argument("--split", choices=SPLITS, default="regression", help="Source dataset for optional live judging")
    compare.add_argument("--judge-model", help="Opt in to live rubric review using this Bedrock model ID")
    live = commands.add_parser("benchmark", help="Run a matched live Bedrock model comparison")
    live.add_argument("first", nargs="?", default="nova_2_lite")
    live.add_argument("second", nargs="?", default="claude_haiku")
    live.add_argument("--split", choices=SPLITS, default="development")
    live.add_argument("--prompt", type=Path, default=BASELINE_PROMPT, help="Exercise 00a-compatible prompt for both models")
    live.add_argument("--runs", type=int, default=1)
    live.add_argument("--output-dir", type=Path, required=True)
    calibration = commands.add_parser("calibrate", help="Compare judge outputs to the reviewed six-response key")
    calibration.add_argument("--live", action="store_true")
    calibration.add_argument("--runs", type=int, default=1)
    calibration.add_argument("--pairwise", action="store_true")
    calibration.add_argument("--judge-model", default=DEFAULT_JUDGE)
    trace = commands.add_parser("trace", help="Review the mocked Exercise 08 stage handoffs")
    trace.add_argument("--input", type=Path, help="Saved Exercise 08 failure_demo.py report")
    trace.add_argument("--langsmith-local", action="store_true", help="Show local LangSmith run nesting without upload")
    for command in (compare, calibration, trace):
        command.add_argument("--output", type=Path, help="Optional new report in an existing directory")

    args = parser.parse_args(argv)
    if args.command is None:
        args = parser.parse_args(["compare"])
    if args.command == "compare":
        if (args.baseline is None) != (args.variant is None):
            parser.error("Provide both saved reports")
        if args.enforce and args.baseline is not None and args.gates is None:
            parser.error("--enforce needs --gates for saved reports")
        if args.judge_model and args.baseline is None:
            parser.error("--judge-model requires two saved reports")
    if args.command in {"benchmark", "calibrate"} and not 1 <= args.runs <= 5:
        parser.error("--runs must be between 1 and 5")

    try:
        with tracing_context(enabled=False):
            return dispatch(args)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.print_usage(sys.stderr)
        print(f"{parser.prog}: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
