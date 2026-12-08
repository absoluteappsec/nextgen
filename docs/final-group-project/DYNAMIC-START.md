# Optional dynamic starter · Review a captured observation

This starter joins the Exercise 09 observation to the bounded Exercise 08 review stage. Its input is a small evidence snapshot and its output is one decision and a tool record. Your group still chooses the security question, cases, criteria, and engineering change.

## 1. Collect and register evidence

From the repository root, run the existing HTTP collector. Run the second command if you need a simulated HTTP and browser record.

```console
python scripts/exercise-09/agentic_dast_xss.py
python scripts/exercise-09/agentic_dast_xss_playwright.py
```

The HTTP collector owns one GET to its bundled IPv4 loopback fixture. It accepts no arbitrary target URL. Its JSON includes the request, marker, status, and observation. Use `http.status` to tell a successful observation from a collection failure. The second command defaults to a simulated artifact. Keep its original interaction and marker together. A live HTTP response can show reflection. A simulated event illustrates correlation. A live correlated event can establish the specific observed behavior, such as a page displaying a marker.

Run this from the repository root to create a workspace for the exercise.

```console
python -c "from pathlib import Path; Path('scripts/exercise-00a/results/capstone-dynamic').mkdir(parents=True, exist_ok=True)"
```

Save a small excerpt of one capture as UTF-8 text in `scripts/exercise-00a/results/capstone-dynamic/evidence.md`. Include its provenance, request or interaction ID, observed status, and relevant response or event lines. Use a snapshot with no credentials, cookies, or unrelated material. For your second case, use a separately reviewed observation or a clearly labeled incomplete excerpt. Save each original capture separately. Start with evidence small enough to fit in one reader result. The Exercise 04a reader accepts `.md` and `.py` fixtures, limits result size, and snapshots only registered files.

## 2. Connect the existing skill, tool, and review stage

Copy this bridge into `scripts/exercise-00a/results/capstone-dynamic/review_stage.py`. Run it with `python scripts/exercise-00a/results/capstone-dynamic/review_stage.py` from the repository root. Edit the assignment for your question. The example uses the Exercise 08 defaults. Configure CheaperInference with a key that allows `deepseek-v4.1-flash-1017`, or pull `qwen3.5:2b` for local Ollama. Use the same model and settings for both runs.

```python
import json
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path("scripts/exercise-08").resolve()))
from deepagent_sast_demo import DEFAULT_MODEL, HOSTED_DEFAULT_MODEL, load_skill
from agent_workflow import (
    HOSTED_TIMEOUT_SECONDS, StageFailure, StagePolicy, covered, observed_reads, timing_limits,
    parse_output, run_agent_stage, stage_prompt,
)
from baseline_eval import chat_model_id, chat_provider, create_chat_model
from langsmith import tracing_context
from source_reader import FixtureStore

WORK = Path("scripts/exercise-00a/results/capstone-dynamic")
SKILL_DIR = Path("scripts/exercise-01a/skills/xss-evidence-review")


def review(model, assignment):
    started = perf_counter()
    store = FixtureStore(WORK, WORK.as_posix(), {"capture": "evidence.md"})
    record = {
        "model_invocations": 0, "tool_requests": [], "turn_usage": [],
        "over_budget_requests": 0, "first_read_required": False, "stage": "evidence_review",
    }
    policy = StagePolicy(
        record, can_read=True, deadline=started + timing_limits()[0], require_first_read=True,
    )
    instructions = {
        "validation": "Read the capture and assess the supplied claim. Return one decision "
        "for review-1. If the evidence is unavailable or insufficient, return unresolved "
        "and name the missing evidence.",
    }
    prompt = stage_prompt("validation", instructions, load_skill(SKILL_DIR).body)
    task = {"candidate_id": "review-1", "assignment": assignment}
    try:
        with tracing_context(enabled=False):
            message = run_agent_stage("validation", prompt, task, model, store, policy)
        decisions = parse_output("validation", message).decisions
        if [decision.candidate_id for decision in decisions] != ["review-1"]:
            raise StageFailure("missing_or_duplicate_decisions")
        decision = decisions[0]
        if any(not covered(ref, observed_reads(record)) for ref in decision.evidence):
            raise StageFailure("unsupported_reference")
        record.update(status="complete", decision=decision.model_dump())
    except StageFailure as error:
        record.update(status="failed", error=error.category)
    except Exception as error:
        record.update(status="failed", error=type(error).__name__)
    return {**record, "seconds": perf_counter() - started}


if __name__ == "__main__":
    model = create_chat_model(
        chat_model_id(DEFAULT_MODEL, hosted_model=HOSTED_DEFAULT_MODEL),
        format=None, default_timeout=HOSTED_TIMEOUT_SECONDS,
    )
    assignment = "Assess the claim that the supplied HTTP observation shows marker reflection."
    report = {"mode": chat_provider(), "model_id": getattr(model, "model_name", None) or model.model,
              **review(model, assignment)}
    print(json.dumps(report, indent=2))
```

The registered artifact ID is `capture`. Exercise 08 handles tool filtering, call and time limits, and structured replies. The bridge checks the decision ID and cited lines, and records model calls, tool results, timing, and failures. A human reviewer checks whether the lines support the conclusion. A failed stage leaves the security question unresolved. If your question is about a different runtime behavior, select a relevant methodology from the [skill catalog](../../scripts/exercise-01a/SKILL_CATALOG.md) and adjust the decision criteria. Keep the artifact registration and bounded stage policy when adapting the bridge.

## 3. Run an experiment

Use the [evaluation template](TEMPLATES.md#evaluation-plan) to define your cases before changing the workflow. For each case, save the evidence, the baseline and variant records, and the independent review. Change one instruction, the context supplied, or a deterministic evidence check. Keep the cases and scoring fixed. Separately score whether the artifact was available, the citation was valid, and the evidence actually supported the claim. Own the review criteria and decide how to handle inconclusive evidence in the report.

### Scripted model fallback

With `review_stage.py` and `evidence.md` in place, copy this into the same directory as `scripted_review.py` and run `python scripts/exercise-00a/results/capstone-dynamic/scripted_review.py`. It uses [Exercise 08's test model](../../scripts/exercise-08/tests/test_agent_workflow.py) to check the existing stage without an Ollama server.

```python
import json
import sys
from pathlib import Path
from runpy import run_path

review = run_path(str(Path(__file__).with_name("review_stage.py")))["review"]
sys.path.insert(0, str(Path("scripts/exercise-08/tests").resolve()))
from test_agent_workflow import ModelWithTools, read_calls, reply

model = ModelWithTools(responses=[
    read_calls(1, artifact="capture"),
    reply(decisions=[{
        "candidate_id": "review-1", "outcome": "unresolved",
        "explanation": "The supplied capture is incomplete.",
        "evidence": [], "unresolved_assumptions": ["Need the complete original observation."],
    }]),
])
report = review(model, "Review the incomplete capture for the claimed behavior.")
print(json.dumps({"mode": "scripted_model", **report}, indent=2))
```

This example scripts the decision. It checks whether the harness read the registered artifact and accepted a valid handoff. For a boundary check, try an unapproved path selector and expect the read to be rejected. Try an unknown artifact ID and expect an `unknown_artifact` tool result and an unresolved decision. For a measured offline comparison, replay two fixed scripted replies through schema validation alone and through schema validation plus the cited-line check. Keep the running bridge's provenance check enabled. Include one reply that cites a line outside the recorded read and one that cites an available line. Count which handoffs each replay accepts and check that the valid citation still passes. Use the [decision contract](../../scripts/exercise-08/workflow_contracts.py) to build your cases. These are deterministic boundary results with scripted replies.
