"""Compare snippet, curated context, and a bounded source tool."""

import argparse

from langchain_core.messages import AIMessage, ToolMessage
from pydantic import ValidationError

from course_fixtures import CONTEXT_DIR, load_course_fixtures

from baseline_eval import build_messages, main as run_evaluation
from context_data import artifacts_for_mode
from context_eval import DEFAULT_MODEL, OLLAMA_OPTIONS, create_ollama_model, ollama_completion_reason, ollama_invoker
from evaluation import ModelResponse
from retrieval_eval import score_retrieval
from source_reader import ReadSourceInput, SourceResult
from source_tool import TOOL_NAME, create_source_tool

MAX_MODEL_TURNS = 2
MAX_TOOL_REQUESTS = 4
CONTEXT_PROMPT = CONTEXT_DIR / "context_prompt.txt"
TOOL_GUIDANCE = (
    "Before classifying, call read_fixture_source to inspect the route registration and any applicable controls. "
    "Copy exact artifact IDs from the tool catalog and request the files you need together in one batch. "
    "Omit line bounds to read the whole small file. Return the JSON classification after you receive tool results."
)


def record_request(call: dict, turn: int) -> dict:
    """Keep the requested operation and recognized arguments in a bounded trace."""
    arguments = call.get("args")
    recorded = {}
    if isinstance(arguments, dict):
        for key in ("artifact", "start_line", "end_line"):
            value = arguments.get(key)
            if isinstance(value, str):
                recorded[key] = value[:240]
            elif value is not None and type(value) is int:
                recorded[key] = value
    argument_types = (
        {key[:80]: type(arguments[key]).__name__ for key in list(arguments)[:8]}
        if isinstance(arguments, dict) else type(arguments).__name__
    )
    return {
        "turn": turn + 1, "call_id": str(call.get("id") or "")[:80],
        "tool": str(call.get("name") or "")[:80], "arguments": recorded, "argument_types": argument_types,
    }


def reject_requests(trace: dict, requests: list, turn: int, category: str) -> None:
    slots = MAX_TOOL_REQUESTS - len(trace["requests"])
    trace["rejected_requests"] += len(requests)
    trace["omitted_requests"] += max(0, len(requests) - slots)
    trace["requests"].extend(
        {**record_request(call, turn), "status": "rejected", "error_category": category}
        for call, _ in requests[:slots]
    )


def execute_request(tool, call: dict, *, malformed: bool = False) -> SourceResult:
    if malformed:
        return SourceResult(status="error", error_category="invalid_arguments")
    if call.get("name") != TOOL_NAME:
        return SourceResult(status="error", error_category="unknown_tool")
    try:
        arguments = ReadSourceInput.model_validate(call.get("args"))
    except ValidationError:
        return SourceResult(status="error", error_category="invalid_arguments")
    return SourceResult.model_validate(tool.invoke(arguments.model_dump()))


def total_usage(turns: list[dict]) -> dict | None:
    totals = {
        key: sum(turn[key] for turn in turns)
        for key in ("input_tokens", "output_tokens", "total_tokens")
        if turns and all(type(turn.get(key)) is int for turn in turns)
    }
    return totals or None


def invoke_with_tool(model, bound_model, tool, prompt, sample, trace: dict) -> ModelResponse:
    messages = build_messages(prompt, sample)
    role, content = messages[-1]
    messages[-1] = (role, f"{content}\n\n{TOOL_GUIDANCE}")
    for turn in range(MAX_MODEL_TURNS):
        offers_tool = turn == 0
        reply = (bound_model if offers_tool else model).invoke(messages)
        if not isinstance(reply, AIMessage):
            break
        trace["turn_usage"].append(reply.usage_metadata or {})
        requests = [
            *((request, False) for request in reply.tool_calls),
            *((request, True) for request in reply.invalid_tool_calls),
        ]
        if not requests:
            return ModelResponse(
                text=reply.text, token_usage=total_usage(trace["turn_usage"]),
                stop_reason=ollama_completion_reason(reply),
            )

        remaining = MAX_TOOL_REQUESTS - trace["tool_requests"]
        trace["tool_requests"] += len(requests)
        stop_reason = ollama_completion_reason(reply)
        if not offers_tool or len(requests) > remaining or stop_reason not in (None, "end_turn"):
            # Reject the whole turn rather than execute a subset without matching results.
            category = "tool_budget" if not offers_tool or len(requests) > remaining else "incomplete_tool_turn"
            reject_requests(trace, requests, turn, category)
            break
        ids = [call.get("id") for call, _ in requests]
        if any(not isinstance(call_id, str) or not call_id for call_id in ids) or len(set(ids)) != len(ids):
            reject_requests(trace, requests, turn, "invalid_tool_call_id")
            break

        messages.append(reply)
        for call, malformed in requests:
            result = execute_request(tool, call, malformed=malformed)
            trace["rejected_requests"] += result.status == "error"
            trace["requests"].append({
                **record_request(call, turn),
                **result.model_dump(exclude={"content"}, mode="json"),
            })
            messages.append(ToolMessage(
                content=result.model_dump_json(), tool_call_id=call["id"],
                status="success" if result.status == "ok" else "error",
            ))
    return ModelResponse(text=None, token_usage=total_usage(trace["turn_usage"]))


def summarize_reads(trace: dict, expected: list[str]) -> None:
    # Count an artifact as retrieved only when the union of reads covers every line.
    lines: dict[str, set[int]] = {}
    sizes = {}
    for request in trace["requests"]:
        if request["status"] == "ok":
            artifact = request["artifact_id"]
            sizes[artifact] = request["total_lines"]
            lines.setdefault(artifact, set()).update(range(request["start_line"], request["end_line"] + 1))
    trace["artifacts_read"] = list(lines)
    trace["complete_artifacts"] = [artifact for artifact, covered in lines.items() if len(covered) == sizes[artifact]]
    trace["retrieval_metrics"] = score_retrieval(trace["complete_artifacts"], expected)


def tool_invoker(model_id, prompt, *, store, cases, traces):
    tool = create_source_tool(store)
    model = bound_model = None

    def invoke(sample):
        nonlocal model, bound_model
        # Match the shared runner's fixed case order. Use expected IDs only after execution.
        case = cases[len(traces) % len(cases)]
        trace = {
            "attempt": len(traces) + 1, "case_id": case.id, "tool_requests": 0,
            "rejected_requests": 0, "omitted_requests": 0, "requests": [], "turn_usage": [],
        }
        traces.append(trace)
        try:
            if bound_model is None:
                model = create_ollama_model(model_id)
                bound_model = model.bind_tools([tool], format=None)
            return invoke_with_tool(model, bound_model, tool, prompt, sample, trace)
        finally:
            summarize_reads(trace, case.relevant)

    return invoke


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, epilog="Benchmark options include --runs, --model, and --output.", allow_abbrev=False,
    )
    parser.add_argument("mode", choices=("snippet", "curated", "tool"))
    args, benchmark_args = parser.parse_known_args(argv)
    if any(arg.partition("=")[0] == "--prompt" for arg in benchmark_args):
        parser.error("All modes use the Exercise 02 prompt")
    try:
        benchmark, store = load_course_fixtures()
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    selected = artifacts_for_mode(benchmark, "relevant" if args.mode == "curated" else "snippet")
    dataset = benchmark.evaluation_dataset(selected)
    configuration = {"context_mode": "tool" if args.mode == "tool" else ("relevant" if args.mode == "curated" else "snippet")}
    supplied = {case_id: ids or [] for case_id, ids in selected.items()}
    metadata = {
        "provider": "ollama",
        "execution_configuration": configuration,
        "supplied_artifacts": supplied,
    }
    if args.mode != "tool":
        metadata["supplied_artifact_metrics"] = {
            case.id: score_retrieval(supplied[case.id], case.relevant) for case in benchmark.manifest.cases
        }
        return run_evaluation(
            benchmark_args, default_prompt=CONTEXT_PROMPT,
            make_invoker=ollama_invoker, default_model=DEFAULT_MODEL, inference_configuration=OLLAMA_OPTIONS,
            benchmark=(dataset, benchmark.identity()), report_metadata=metadata,
        )

    traces = []
    configuration.update(
        tool=TOOL_NAME, max_model_turns=MAX_MODEL_TURNS, max_tool_requests=MAX_TOOL_REQUESTS,
        capability_guidance=TOOL_GUIDANCE,
        tool_turn_format="unconstrained",
    )
    metadata["tool_attempts"] = traces

    def make_invoker(model_id, prompt, aws_configuration):
        return tool_invoker(
            model_id, prompt, store=store, cases=benchmark.manifest.cases, traces=traces,
        )

    status = run_evaluation(
        benchmark_args, default_prompt=CONTEXT_PROMPT, make_invoker=make_invoker,
        default_model=DEFAULT_MODEL, inference_configuration=OLLAMA_OPTIONS,
        benchmark=(dataset, benchmark.identity()), report_metadata=metadata,
    )
    for trace in traces:
        print(
            f"  {trace['case_id']} attempt {trace['attempt']}: "
            f"{trace['tool_requests']} requested, {trace['rejected_requests']} rejected | "
            f"relevant read: {', '.join(trace['retrieval_metrics']['relevant_retrieved']) or 'none'} | "
            f"missing: {', '.join(trace['retrieval_metrics']['relevant_missed']) or 'none'}"
        )
    return status


if __name__ == "__main__":
    raise SystemExit(main())
