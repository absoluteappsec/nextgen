"""Offline example of an incomplete handoff and an unsupported conclusion."""

import argparse
import json
from pathlib import Path

from langchain_core.messages import AIMessage

from deepagent_sast_demo import DEFAULT_INSTRUCTIONS, load_instructions, teaching_fixture
from agent_workflow import run_workflow
from baseline_eval import save_report

ROUTE = {"artifact": "billing-routes", "start_line": 1, "end_line": 6}
POLICY = {"artifact": "invoice-policy", "start_line": 1, "end_line": 6}


def reply(**values):
    return AIMessage(content=json.dumps({"status": "complete", **values}))


def demonstrate(incomplete, recheck_policy=False):
    _, store, _ = teaching_fixture()

    def stage(name, payload, policy):
        if name == "context":
            route = store.read(ROUTE)
            policy.record["tool_requests"].append(route.model_dump(exclude={"content"}))
            return reply(
                status="incomplete" if incomplete else "complete",
                entry_points=[{"description": "Invoice detail route", "source": ROUTE}],
                source_artifacts=[ROUTE], security_controls=[], ownership_relationships=[],
                missing_information=["Ownership policy implementation was not collected"],
            )
        if name == "analysis":
            return reply(
                checks=[{"name": "ownership", "applicability": "applies", "reason": "Invoice is private"}],
                candidates=[{
                    "id": "candidate-1", "cwe": "CWE-639", "behavior": "missing_object_authorization",
                    "location": ROUTE, "evidence": [ROUTE], "observation": "The analyst doubts the named guard checks ownership.",
                    "assumptions": ["Guard implementation remains unknown"],
                }],
                unresolved_questions=["What does the ownership guard do?"],
            )
        # The first validator cites an unread implementation. The second actually reads it.
        policy.record["tool_requests"].append(store.read(ROUTE).model_dump(exclude={"content"}))
        if recheck_policy:
            policy.record["tool_requests"].append(store.read(POLICY).model_dump(exclude={"content"}))
        return reply(decisions=[{
            "candidate_id": payload["analysis"]["candidates"][0]["id"],
            "outcome": "rejected" if recheck_policy else "supported",
            "evidence": [ROUTE, POLICY], "unresolved_assumptions": [],
            "explanation": ("The attached guard rejects requests from nonowners before the handler runs."
                            if recheck_policy else "The guard supposedly omits the ownership check."),
        }])

    run_id = "incomplete-context" if incomplete else "independent-recheck" if recheck_policy else "unsupported-validation"
    return run_workflow(
        run_id, "orchestrated",
        {"assignment": "Review invoice detail"}, store, load_instructions(DEFAULT_INSTRUCTIONS),
        "Observe the stage handoff.", mock=stage,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Optional fresh JSON report filename")
    args = parser.parse_args()
    reports = [demonstrate(True), demonstrate(False), demonstrate(False, recheck_policy=True)]
    for report in reports:
        print(f"{report['run_id']} -> {report['error'] or report['status']}")
        for stage in report["stages"]:
            print(f"  {stage['stage']}: {stage['status']}")
        candidates = report["artifacts"].get("analysis", {}).get("candidates", [])
        decisions = {item["candidate_id"]: item for item in report["artifacts"].get("validation", {}).get("decisions", [])}
        for item in candidates:
            decision = decisions.get(item["id"])
            print(f"  Candidate: {item['observation']}")
            if decision:
                print(f"  {decision['outcome']}: {decision['explanation']}")
    if args.output is not None:
        try:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            save_report(args.output, {"kind": "mocked_handoffs", "runs": reports})
        except OSError as exc:
            parser.error(str(exc))


if __name__ == "__main__":
    main()
