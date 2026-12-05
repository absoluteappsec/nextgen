"""Diagnose the existing mocked Exercise 08 handoffs."""

import json
import sys

from langsmith import trace, tracing_context

from ex22_data import SCRIPTS

sys.path.insert(0, str(SCRIPTS / "exercise-08"))

from failure_demo import demonstrate
from deepagent_sast_demo import teaching_fixture
from agent_workflow import CONTRACTS, StageFailure, check_evidence, covered, handoff_segments, observed_reads
from workflow_metrics import fixture_truth, score_case

RUN_IDS = ("incomplete-context", "unsupported-validation", "independent-recheck")
STAGES = ("context", "analysis", "validation")
EXPECTED_ERRORS = ("incomplete_stage", "unsupported_reference", None)


def diagnose_trace(path=None):
    if path:
        report = json.loads(path.read_bytes())
        if not isinstance(report, dict) or report.get("kind") != "mocked_handoffs":
            raise ValueError("Select the Exercise 08 failure_demo.py report")
        runs = report.get("runs")
    else:
        runs = [demonstrate(True), demonstrate(False), demonstrate(False, recheck_policy=True)]
    if (not isinstance(runs, list) or any(not isinstance(run, dict) for run in runs)
            or [run.get("run_id") for run in runs] != list(RUN_IDS)):
        raise ValueError("Expected the three Exercise 08 demonstration runs in their original order")
    if tuple(run.get("error") for run in runs) != EXPECTED_ERRORS:
        raise ValueError("Trace results do not match the three scripted scenarios")

    cases, _, catalog = teaching_fixture()
    truth = fixture_truth(next(case for case in cases if case.id == "invoice-detail"))
    observations = []
    for run in runs:
        stages, artifacts = run.get("stages"), run.get("artifacts")
        if not isinstance(stages, list) or not isinstance(artifacts, dict) or not stages:
            raise ValueError("Trace lacks stage records or artifacts")
        if any(not isinstance(row, dict) or "status" not in row or not isinstance(row.get("tool_requests"), list)
               for row in stages) or [row.get("stage") for row in stages] != list(STAGES[:len(stages)]):
            raise ValueError("Trace stages must follow the Exercise 08 handoff order")
        completed = {row["stage"] for row in stages if row["status"] == "complete"}
        if completed != artifacts.keys():
            raise ValueError("Trace artifacts must match completed stages")
        replay = {"artifacts": {}, "analysis_sources": []}
        for row in stages:
            stage = row["stage"]
            reads = observed_reads(row)
            if any(not covered(read, catalog) for read in reads):
                raise ValueError("Trace read falls outside the course fixture")
            if stage in completed:
                artifact = CONTRACTS[stage].model_validate(artifacts[stage])
                try:
                    check_evidence(stage, artifact, replay, row)
                except StageFailure as exc:
                    raise ValueError(f"Invalid saved {stage} provenance: {exc.category}") from exc
                replay["artifacts"][stage] = artifact
                if stage == "context":
                    replay["analysis_sources"] = handoff_segments(artifact.source_artifacts, reads)
        scores = score_case(run, truth, catalog)
        observations.append({
            "run_id": run["run_id"], "status": run["status"], "error": run["error"],
            "stage_status": [{"stage": stage["stage"], "status": stage["status"],
                              "error": stage["error"], "tool_requests": stage["tool_requests"],
                              "model_invocations": stage["model_invocations"], "seconds": stage["seconds"]}
                             for stage in stages],
            "missing_context": (artifacts.get("context") or {}).get("missing_information"),
            "artifacts": artifacts, "evaluation": scores,
        })
    return {
        "source": "Exercise 08 mocked handoffs",
        "diagnosis": "The context pass omitted the ownership policy. The validator could not substantiate its "
                     "claim using the route alone. Rereading the known ownership policy at validation supplied "
                     "the missing input and allowed the validator to reject the unsupported candidate.",
        "runs": observations,
    }


def local_trace(report):
    """Use LangSmith's local SDK objects with a fixed, sanitized payload."""
    counts = {"runs": len(report["runs"]),
              "failed": sum(run["status"] == "failed" for run in report["runs"])}
    with tracing_context(enabled="local"):
        with trace("exercise-22 simulation", parent="ignore", inputs={"kind": "mocked"}) as root:
            with trace("count failed runs", inputs={"runs": counts["runs"]}) as child:
                child.end(outputs={"failed": counts["failed"]})
            root.end(outputs=counts)
    return {"mode": "local", "parent": str(root.id), "child": str(child.id),
            "child_parent": str(child.parent_run_id), "outputs": counts}
