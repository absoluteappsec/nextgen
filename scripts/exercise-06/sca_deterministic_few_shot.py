"""Compare direct and hybrid source review on four local SQL-query cases."""

import argparse
import ast
import io
import json
import sys
import tokenize
from collections import Counter
from hashlib import sha256
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS / "exercise-01a/skills/application-discovery/scripts")]

from course_evidence import DECISION_FORMAT, EVIDENCE_MAX_TOKENS, numbered, review
from baseline_eval import CLIENT_CONFIG, INFERENCE, bedrock_invoker, save_report
from evaluation import Case, Dataset, GroundTruth, NonBlank, Sample, StrictModel, classify, rate
from list_routes import dotted
from pydantic import Field, PositiveInt
from workflow_contracts import SourceRef

FIXTURES = HERE / "fixtures"
DEFAULT_MODEL = "us.amazon.nova-2-lite-v1:0"
MODES = ("direct", "hybrid")
MAX_SOURCE_BYTES = 64 * 1024
PROMPT = """Review the supplied Python for SQL injection under the stated assumptions.
Trace the source of attacker-controlled values, SQL construction, binding, validation,
and whether the execution is reachable. Check the driver and relevant controls. An ORM
can provide safe parameter binding, while raw SQL fragments or driver-specific APIs can
still introduce risk. Treat absent routing or controls as missing evidence where relevant.
Trace intermediate assignments. Check whether input can control SQL syntax or only select
from fixed server-owned values. Cite the execution line in a settled decision.
Supported means the cited source establishes SQL injection under the assumptions.
Rejected means the cited source disproves it for this operation.
Teaching examples (assume a reachable Django cursor and a request-controlled username):
cursor.execute("SELECT * FROM users WHERE username = '%s'" % username)
is supported because it interpolates SQL before execution.
cursor.execute("SELECT * FROM users WHERE username = %s", [username])
is rejected because Django binds the username separately.
""" + DECISION_FORMAT


class FixtureCase(GroundTruth):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    line: PositiveInt


class FixtureIndex(StrictModel):
    version: NonBlank
    assumptions: NonBlank
    cases: list[FixtureCase] = Field(min_length=1)


def load_fixture(folder=FIXTURES):
    index = FixtureIndex.model_validate_json((folder / "ground_truth.json").read_bytes())
    cases = []
    locations = {}
    for item in index.cases:
        source = (folder / f"{item.id}.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        if not any(isinstance(node, ast.Call) and node.lineno == item.line for node in ast.walk(tree)):
            raise ValueError(f"No call at the annotated line in {item.id}")
        if item.cwe not in (None, "CWE-89"):
            raise ValueError(f"Unexpected CWE for SQL fixture {item.id}")
        locations[item.id] = item.line
        cases.append(Case(
            id=item.id, description="SQL injection review",
            sample=Sample(source_code=source, assumptions=index.assumptions),
            ground_truth=GroundTruth(**item.model_dump(exclude={"id", "line"})),
        ))
    return Dataset(version=index.version, cases=cases), locations


def discover(source, artifact):
    tree = ast.parse(source, filename=artifact)
    # AST columns are UTF-8 byte offsets. Split once even when a file has many calls.
    lines = source.encode("utf-8").split(b"\n")
    candidates = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and dotted(node.func) == "cursor.execute":
            first, last = node.lineno - 1, node.end_lineno - 1
            if first == last:
                snippet = lines[first][node.col_offset:node.end_col_offset]
            else:
                snippet = b"\n".join([lines[first][node.col_offset:], *lines[first + 1:last],
                                      lines[last][:node.end_col_offset]])
            candidates.append({
                "location": SourceRef(artifact=artifact, start_line=node.lineno, end_line=node.end_lineno).model_dump(),
                "operation": "cursor.execute",
                "reason": "Direct call with the literal receiver name cursor and method execute",
                "snippet": snippet.decode("utf-8"),
            })
    return sorted(candidates, key=lambda item: item["location"]["start_line"])


def inspect_source(source, artifact):
    started = perf_counter()
    try:
        candidates = discover(source, artifact)
    except (SyntaxError, ValueError, RecursionError) as exc:
        return {"status": "execution_failure", "error": type(exc).__name__, "candidates": [],
                "execution_seconds": perf_counter() - started}
    return {"status": "complete", "candidates": candidates, "execution_seconds": perf_counter() - started}


def analyze(invoke, source, artifact, case_id, assumptions, candidate=None):
    sample = Sample(
        source_code=numbered(source),
        assumptions=assumptions,
        question=f"Assess SQL injection for {case_id}. Cite this source as {artifact}."
                 + (" Focus on the supplied candidate." if candidate else " Consider the supplied file."),
        context=json.dumps(candidate) if candidate else None,
    )
    return review(invoke, sample, case_id, {artifact: source})


def summarize(rows):
    counts = Counter(row["outcome"] for row in rows)
    missed = [row["id"] for row in rows if row["expected_vulnerability"] and row["outcome"] != "TP"]
    tp, fp = counts["TP"], counts["FP"]
    return {
        "outcomes": dict(counts),
        "precision": rate(tp, tp + fp),
        "recall_on_classified_cases": rate(tp, tp + counts["FN"]),
        "end_to_end_recall": rate(tp, tp + len(missed)),
        "end_to_end_recall_with_operation_citation": rate(
            sum(row["outcome"] == "TP" and row["cites_annotated_operation"] for row in rows),
            tp + len(missed),
        ),
        "missed_vulnerabilities": missed,
        "incorrect_findings": [row["id"] for row in rows if row["outcome"] == "FP"],
        "invalid_outputs": counts["invalid_output"],
        "execution_failures": counts["execution_failure"],
        "model_calls": sum(row["review"] is not None for row in rows),
        "execution_seconds": sum(row["execution_seconds"] for row in rows),
    }


def benchmark(dataset, locations, invoke=None):
    fixture_snapshot = json.dumps({"dataset": dataset.model_dump(), "locations": locations}, sort_keys=True)
    report = {"dataset_version": dataset.version, "dataset_sha256": sha256(fixture_snapshot.encode()).hexdigest(),
              "discovery": {}}
    results = {mode: [] for mode in MODES} if invoke else {}
    for case in dataset.cases:
        artifact = f"fixtures/{case.id}.py"
        source = case.sample.source_code
        discovery = inspect_source(source, artifact)
        candidates = discovery["candidates"]
        expected_line = locations[case.id]
        found = any(item["location"]["start_line"] == expected_line for item in candidates)
        report["discovery"][case.id] = {
            **discovery, "expected_line": expected_line, "expected_call_discovered": found,
            "ground_truth": case.ground_truth.model_dump(),
        }
        for mode, rows in results.items():
            started = perf_counter()
            review_result = None
            cites_operation = None
            if mode == "hybrid" and discovery["status"] != "complete":
                outcome = "execution_failure"
            elif mode == "hybrid" and not candidates:
                outcome = "no_candidate"
            else:
                # The teaching corpus has one query execution per file.
                review_result = analyze(invoke, source, artifact, case.id, case.sample.assumptions,
                                        candidates[0] if mode == "hybrid" else None)
                outcome = review_result["status"]
                if outcome == "complete":
                    decision = review_result["decision"]
                    cites_operation = any(
                        ref["artifact"] == artifact and ref["start_line"] <= expected_line <= ref["end_line"]
                        for ref in decision["evidence"]
                    )
                    decision = decision["outcome"]
                    outcome = ("unresolved" if decision == "unresolved"
                               else classify(decision == "supported", case.ground_truth.is_vulnerable))
            rows.append({
                "id": case.id, "expected_vulnerability": case.ground_truth.is_vulnerable,
                "outcome": outcome, "review": review_result, "cites_annotated_operation": cites_operation,
                "execution_seconds": perf_counter() - started
                + (discovery["execution_seconds"] if mode == "hybrid" else 0),
            })

    report["candidate_completeness"] = rate(
        sum(row["expected_call_discovered"] for row in report["discovery"].values()), len(dataset.cases)
    )
    report["strategies"] = {mode: {"metrics": summarize(rows), "cases": rows} for mode, rows in results.items()}
    return report


def inspect_file(path, invoke, strategy):
    if path.suffix != ".py" or not path.is_file():
        raise ValueError("Select a trusted regular Python source file")
    with path.open("rb") as stream:
        data = stream.read(MAX_SOURCE_BYTES + 1)
    if len(data) > MAX_SOURCE_BYTES:
        raise ValueError("Source file exceeds 64 KiB")
    encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
    source = data.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")
    result = inspect_source(source, path.name)
    if invoke and result["status"] == "complete":
        result["strategy"] = strategy
        # Keep the unscored extension bounded and surface coverage explicitly.
        selected = result["candidates"][:4] if strategy == "hybrid" else [None]
        if strategy == "hybrid":
            result["omitted_candidate_count"] = len(result["candidates"]) - len(selected)
        result["reviews"] = [
            analyze(invoke, source, path.name, f"query-{i}", "Only the selected file is available.", candidate)
            for i, candidate in enumerate(selected, 1)
        ]
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--discover-only", action="store_true", help="Run structural discovery offline")
    parser.add_argument("--source", type=Path, help="Optionally review one trusted local VTM Python file")
    parser.add_argument("--source-mode", choices=MODES, help="Choose a strategy for --source (default: hybrid)")
    parser.add_argument("--model-id", default=DEFAULT_MODEL,
                        help=f"Bedrock model or inference profile for both strategies (default: {DEFAULT_MODEL})")
    parser.add_argument("--output", type=Path, help="Save JSON to a new file in an existing directory")
    args = parser.parse_args(argv)
    if args.source_mode and not args.source:
        parser.error("--source-mode requires --source")
    try:
        invoke = (None if args.discover_only
                  else bedrock_invoker(args.model_id, PROMPT, max_tokens=EVIDENCE_MAX_TOKENS))
        result = (inspect_file(args.source, invoke, args.source_mode or "hybrid") if args.source
                  else benchmark(*load_fixture(), invoke=invoke))
        if invoke:
            result["model"] = {"id": args.model_id, "system_prompt": PROMPT,
                               "inference": {**INFERENCE, "max_tokens": EVIDENCE_MAX_TOKENS},
                               "client_config": CLIENT_CONFIG}
        if args.output:
            save_report(args.output, result)
        print(json.dumps(result, indent=2))
    except (OSError, SyntaxError, ValueError, LookupError) as exc:
        parser.exit(1, f"{exc}\n")
    return int(result.get("status") == "execution_failure")


if __name__ == "__main__":
    raise SystemExit(main())
