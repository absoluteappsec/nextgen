# Exercise 08 · Evaluate a three-stage agent workflow

**About 20 minutes plus model response time.** Follow one invoice review from evidence collection to a validated finding. Run from the repository root with the [course environment](../../README.md#setup--check-install). Hosted runs use `gpt-6-luna` through [CheaperInference](../../README.md#cheaperinference-classroom-setup). If your key has an **Allowed models** list, add the exact ID `gpt-6-luna` before running.

## 1. Run the comparison

```console
python scripts/exercise-08/deepagent_sast_demo.py --output scripts/exercise-00a/results/ex08-baseline.json
```

**Direct** reviews instructor-selected evidence in one analysis stage. **Orchestrated** runs the three stages below. Both use the same invoice cases and [review skill](skills/broken-access-control/SKILL.md).

If requests time out, add `OPENAI_TIMEOUT_SECONDS=120` to your repository `.env` and rerun with a fresh report filename. The default is 60 seconds. At 120 seconds the stage and per-case deadlines become 130 and 360 seconds. Use the same timeout and model for the baseline and revised instruction runs.

| Stage | What it passes along |
| --- | --- |
| Context | Source ranges and facts about the route and its controls. |
| Analysis | Candidate findings, supporting evidence, and open questions. |
| Validation | One decision per candidate after independently checking the evidence. |

## 2. Trace one case in the report

Open `scripts/exercise-00a/results/ex08-baseline.json` and pick one orchestrated case. Check its status before interpreting its findings. A report can contain a failed case even when the command exits successfully.

1. In `stages`, find which files context read. Compare those reads with `artifacts.context.source_artifacts` to see what reached analysis.
2. Find an authorization check or candidate in `artifacts.analysis`. Follow its cited route and middleware. Does the control actually run on that route?
3. Compare `scores.candidate` with `scores.final`. Find whether validation supported, rejected, or left a candidate unresolved. Read the cited source to decide whether the reasoning holds.

If the case stopped early, identify the last accepted artifact and the first failed stage.

## 3. Replay a failed handoff offline

```console
python scripts/exercise-08/failure_demo.py --output scripts/exercise-00a/results/ex08-mocked.json
```

Compare `unsupported-validation` with `independent-recheck`. The first validator cites a file it never read. The second reads the guard and rejects the candidate. Find the record that explains why the first decision was blocked.

## 4. Change one instruction

Copy [stage_instructions.json](stage_instructions.json) to `scripts/exercise-00a/results/ex08-revised-instructions.json`. Edit one instruction. For example, ask analysis to connect the authenticated caller to the owner of the accessed invoice.

```console
python scripts/exercise-08/deepagent_sast_demo.py --instructions scripts/exercise-00a/results/ex08-revised-instructions.json --output scripts/exercise-00a/results/ex08-revised.json
```

Keep the model and cases fixed. Compare completion, evidence coverage, and findings with your baseline. Choose fresh output filenames for further runs.

## Optional walkthroughs

Skip validation to inspect candidate findings, or run the offline tests.

```console
python scripts/exercise-08/deepagent_sast_demo.py --modes no-validation --output scripts/exercise-00a/results/ex08-candidates.json
python -m unittest discover -s scripts/exercise-08/tests -v
```

For the instructor VTM walkthrough, put a trusted [Vulnerable Task Manager](https://github.com/redpointsec/vtm) checkout at `scripts/exercise-08/repo`. Review the selected files before sending them to CheaperInference. This run has no answer key.

```console
python scripts/exercise-08/deepagent_sast_demo.py --vtm-dir scripts/exercise-08/repo/taskManager --vtm-file taskManager_urls.py --vtm-file models.py --output scripts/exercise-00a/results/ex08-vtm.json
```

See the [Django authorization examples](DJANGO_AUTHORIZATION_REFERENCE.md) for ownership checks and queryset scoping.

<details>
<summary>Trainer notes and tool limits</summary>

Plan about 20 minutes for setup, report inspection, and one instruction change. Save a live fixture report in advance. If a live run stalls, use the scripted handoffs. Ask students which check blocked a decision and what the cited evidence actually shows.

In one hosted Luna run with the 120-second client timeout, both direct reviews completed, and the receipt review found the expected issue. Both orchestrated runs stopped at the context handoff. Use the report's stage status to distinguish an incomplete handoff from a timeout.

Budget two direct calls and up to 18 orchestrated calls per student across both cases. In [the workflow](agent_workflow.py), only context and validation can read approved source via the Exercise 04a tool. Validation receives no reader when there are zero candidates. Each stage allows up to three model turns and four read requests. Python checks [the handoff schema](workflow_contracts.py) and whether citations refer to evidence the stage had.

</details>
