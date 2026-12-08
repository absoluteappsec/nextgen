"""Run the same four cases with different amounts of supporting context."""

import argparse

from context_data import EXERCISE_DIR, artifacts_for_mode, load_benchmark

from baseline_eval import (
    DEFAULT_MODEL,
    chat_invoker, main as run_evaluation,
)

CONTEXT_PROMPT = EXERCISE_DIR / "context_prompt.txt"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, epilog="Benchmark options include --runs, --model, and --output.", allow_abbrev=False,
    )
    parser.add_argument("mode", choices=("snippet", "relevant", "mixed"))
    args, benchmark_args = parser.parse_known_args(argv)
    if any(arg.partition("=")[0] == "--prompt" for arg in benchmark_args):
        parser.error("All context modes use the same prompt")
    try:
        benchmark = load_benchmark()
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    artifacts_by_case = artifacts_for_mode(benchmark, args.mode)
    dataset = benchmark.evaluation_dataset(artifacts_by_case)
    return run_evaluation(
        benchmark_args,
        make_invoker=chat_invoker,
        default_prompt=CONTEXT_PROMPT,
        default_model=DEFAULT_MODEL,
        benchmark=(dataset, benchmark.identity()),
        report_metadata={
            "execution_configuration": {"context_mode": args.mode},
            "supplied_artifacts": {case: ids or [] for case, ids in artifacts_by_case.items()},
        },
    )


if __name__ == "__main__":
    raise SystemExit(main())
