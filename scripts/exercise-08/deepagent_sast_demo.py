"""Run a small, bounded static authorization review and inspect the handoffs."""

import argparse
import json
import sys
from datetime import UTC, datetime
from functools import cache
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

EXERCISE_DIR = Path(__file__).resolve().parent
sys.path[:0] = [str(EXERCISE_DIR.parent / name) for name in ("exercise-04a", "exercise-01a")]

from course_fixtures import CONTEXT_DIR, ContextManifest

from baseline_eval import chat_model_id, chat_options, chat_provider, create_chat_model, save_report

from agent_workflow import (
    CONTRACTS, HOSTED_TIMEOUT_SECONDS, MODEL_LIMIT, RECURSION_LIMIT, TOOL_LIMIT,
    run_workflow, timing_limits, timestamp,
)
from skill_files import load_skill
from source_reader import FixtureStore
from workflow_contracts import SourceRef
from workflow_metrics import aggregate, fixture_truth, score_case, total_usage

INPUT_FILES = ("billing_routes.py", "invoice_policy.py", "operations_policy.py")
FIXTURE_CASES = ("invoice-detail", "invoice-receipt")
DEFAULT_MODEL = "qwen3.5:2b"
HOSTED_DEFAULT_MODEL = "deepseek-v4.1-flash-1017"
DEFAULT_INSTRUCTIONS = EXERCISE_DIR / "stage_instructions.json"


def load_instructions(path):
    instructions = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(instructions, dict) or instructions.keys() != CONTRACTS.keys() or any(
        not isinstance(text, str) or not text.strip() or len(text) > 6000 for text in instructions.values()
    ):
        raise ValueError("Instructions need nonempty context, analysis, and validation messages up to 6,000 characters each")
    return instructions


def catalog_ranges(store):
    ranges = []
    for entry in store.catalog():
        # Large optional files can be read in sections. All benchmark files fit in one result.
        sample = store.read({"artifact": entry.id, "start_line": 1, "end_line": 1})
        if sample.status == "ok":
            ranges.append(SourceRef(artifact=entry.id, start_line=1, end_line=sample.total_lines))
    return ranges


def teaching_fixture():
    manifest = ContextManifest.model_validate_json((CONTEXT_DIR / "context_dataset.json").read_bytes())
    # Narrow the existing manifest's snapshot to the billing source used here.
    selected = {item.id: item.file for item in manifest.artifacts if item.file in INPUT_FILES}
    store = FixtureStore(CONTEXT_DIR / "corpus", "scripts/exercise-02/corpus", selected)
    ranges = catalog_ranges(store)
    if len(ranges) != len(INPUT_FILES):
        raise ValueError("A required billing fixture is missing or inaccessible")
    cases = [case for case in manifest.cases if case.id in FIXTURE_CASES]
    if len(cases) != len(FIXTURE_CASES):
        raise ValueError("The Exercise 02 fixture cases are incomplete")
    return cases, store, ranges


def snapshot_hash(store):
    texts = {key: pair[1].content for key, pair in store.entries.items()}
    return sha256(json.dumps(texts, sort_keys=True).encode()).hexdigest()


def run_benchmark(args, instructions, skill, get_model):
    if args.vtm_dir:
        files = {f"vtm-source-{i}": name for i, name in enumerate(args.vtm_file, 1)}
        if any(not filename.endswith(".py") for filename in files.values()):
            raise ValueError("Select only Python files for the VTM source review")
        store = FixtureStore(args.vtm_dir, "vtm", files)
        if len(catalog_ranges(store)) != len(files):
            raise ValueError("Select readable regular Python files directly under the trusted VTM source directory")
        task = {"assignment": "Trace authorization for one protected operation in the selected Django source. "
                              "Treat unprovided routing or control implementations as missing evidence."}
        return [run_workflow(str(uuid4()), "orchestrated", task, store, instructions, skill, get_model)], snapshot_hash(store)

    cases, store, ranges = teaching_fixture()
    reports = []
    for mode in args.modes:
        for _ in range(args.runs):
            for case in cases:
                truth = fixture_truth(case)
                curated = [ref for ref in ranges if ref.artifact in truth["relevant_artifacts"]]
                task = {"assignment": case.description, **case.sample.model_dump(exclude_none=True)}
                run = run_workflow(str(uuid4()), mode, task, store, instructions, skill, get_model, curated=curated)
                run.update(case_id=case.id, ground_truth=truth, scores=score_case(run, truth, ranges))
                reports.append(run)
    benchmark_inputs = {"manifest": [case.model_dump(mode="json") for case in cases], "snapshot": snapshot_hash(store)}
    return reports, sha256(json.dumps(benchmark_inputs, sort_keys=True).encode()).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--modes", nargs="+", default=["direct", "orchestrated"], choices=["direct", "orchestrated", "no-validation"])
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--model", default=chat_model_id(DEFAULT_MODEL, hosted_model=HOSTED_DEFAULT_MODEL))
    parser.add_argument("--instructions", type=Path, default=DEFAULT_INSTRUCTIONS)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--vtm-dir", type=Path, help="Directory inside a dedicated, trusted VTM checkout")
    parser.add_argument("--vtm-file", action="append", default=[], help="Basename of a vetted VTM Python file, repeat up to four times")
    args = parser.parse_args(argv)
    if not 1 <= args.runs <= 5 or len(set(args.modes)) != len(args.modes):
        parser.error("Use one to five repetitions and select each mode only once")
    if bool(args.vtm_dir) != bool(args.vtm_file) or len(set(args.vtm_file)) != len(args.vtm_file) or len(args.vtm_file) > 4:
        parser.error("Supply a VTM source directory and one to four distinct Python basenames together")
    output_dir = EXERCISE_DIR.parent / "exercise-00a" / "results"
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    output = args.output or output_dir / f"exercise-08-{stamp}-{uuid4().hex[:8]}.json"
    if output.exists():
        parser.error("Use a fresh report filename")
    try:
        instructions = load_instructions(args.instructions)
        skill = load_skill(EXERCISE_DIR / "skills" / "broken-access-control").body
        stage_seconds, workflow_seconds = timing_limits()
        inference = chat_options(default_timeout=HOSTED_TIMEOUT_SECONDS)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    # Same course profile and client defaults. Allow more output for the stage schemas.
    configuration = {
        "provider": chat_provider(),
        "model_id": args.model,
        "inference": {**inference, "format": "stage_schema", "tool_turn_format": None},
    }
    @cache
    def get_model():
        return create_chat_model(args.model, format=None, default_timeout=HOSTED_TIMEOUT_SECONDS)

    try:
        runs, fingerprint = run_benchmark(args, instructions, skill, get_model)
        metrics = {mode: aggregate([run for run in runs if run["mode"] == mode])
                   for mode in dict.fromkeys(run["mode"] for run in runs)}
        report = {
            "timestamp": timestamp(), "dataset_sha256": fingerprint, "configuration": configuration,
            "limits": {"models_per_stage": MODEL_LIMIT, "tools_per_stage": TOOL_LIMIT, "stage_seconds": stage_seconds,
                       "workflow_seconds": workflow_seconds, "recursion_limit": RECURSION_LIMIT},
            "instructions": instructions, "skill_sha256": sha256(skill.encode()).hexdigest(),
            "contracts": {key: value.model_json_schema() for key, value in CONTRACTS.items()},
            "metrics": metrics, "runs": runs,
        }
        for run in runs:
            run["model_configuration"] = configuration
            run["token_usage"] = total_usage(run["stages"])
            stages = []
            for stage in run["stages"]:
                status = stage["error"] or stage["status"]
                if reason := stage.get("incomplete_reason"):
                    finish = stage.get("finish_reason")
                    status += f" ({reason}, finish={finish})" if finish else f" ({reason})"
                stages.append(f"{stage['stage']}={status}")
            print(f"{run['mode']} | {run.get('case_id', 'vtm')} | {run['status']} | {', '.join(stages)}")
        output.parent.mkdir(parents=True, exist_ok=True)
        save_report(output, report)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(metrics, indent=2))
    print(f"Saved {output}")


if __name__ == "__main__":
    main()
