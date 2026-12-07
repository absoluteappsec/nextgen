"""Run the same four cases with different amounts of supporting context."""

import argparse

from context_data import EXERCISE_DIR, artifacts_for_mode, load_benchmark

from baseline_eval import build_messages, main as run_evaluation
from evaluation import InvokeModel, ModelResponse, Sample

CONTEXT_PROMPT = EXERCISE_DIR / "context_prompt.txt"
DEFAULT_MODEL = "gemma4:e2b"
OLLAMA_OPTIONS = {"temperature": 0.0, "reasoning": False, "format": "json", "num_ctx": 8192}


def create_ollama_model(model_id: str):
    from langchain_ollama import ChatOllama

    return ChatOllama(model=model_id, **OLLAMA_OPTIONS)


def ollama_completion_reason(reply) -> str | None:
    reason = reply.response_metadata.get("done_reason")
    # The shared evaluator uses end_turn for a normal model completion.
    return "end_turn" if reason == "stop" else reason


def ollama_invoker(model_id: str, prompt: str, aws_configuration=None) -> InvokeModel:
    model = create_ollama_model(model_id)

    def invoke(sample: Sample) -> ModelResponse:
        reply = model.invoke(build_messages(prompt, sample))
        return ModelResponse(
            text=reply.text,
            token_usage=reply.usage_metadata,
            stop_reason=ollama_completion_reason(reply),
        )

    return invoke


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
        make_invoker=ollama_invoker,
        default_prompt=CONTEXT_PROMPT,
        default_model=DEFAULT_MODEL,
        inference_configuration=OLLAMA_OPTIONS,
        benchmark=(dataset, benchmark.identity()),
        report_metadata={
            "provider": "ollama",
            "execution_configuration": {"context_mode": args.mode},
            "supplied_artifacts": {case: ids or [] for case, ids in artifacts_by_case.items()},
        },
    )


if __name__ == "__main__":
    raise SystemExit(main())
