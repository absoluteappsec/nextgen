# Exercise 08 · Evaluate a three-stage agent workflow

**About 20 minutes plus model response time.** Follow one invoice review from evidence collection to a validated finding. Run from the repository root with the [course environment](../../README.md#setup--check-install). Hosted runs use `deepseek-v4.1-flash-1017` through [CheaperInference](../../README.md#cheaperinference-classroom-setup). If your key has an **Allowed models** list, add the exact ID `deepseek-v4.1-flash-1017` before running. Use `--model ID` to test another allowed model.

If DeepSeek is slow or unavailable, use a tested fallback: `--model qwen3-235b-a22b-2507` costs less, and `--model mercury-3` responds fastest. Add the ID to your key's **Allowed models** list first. Use one model for both your baseline and revised runs. If you switch models, rerun the baseline.

## 1. Run the comparison

```console
python scripts/exercise-08/deepagent_sast_demo.py --output scripts/exercise-00a/results/ex08-baseline.json
```

**Direct** reviews instructor-selected evidence in one analysis stage. **Orchestrated** runs the three stages below. Both use the same invoice cases and [review skill](skills/broken-access-control/SKILL.md).

Hosted calls default to a 120-second client timeout. The stage and per-case deadlines are 130 and 360 seconds. To change the client timeout, set `OPENAI_TIMEOUT_SECONDS` in your repository `.env`. Use the same timeout and model for the baseline and revised instruction runs, and give reruns a fresh report filename.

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

If the case stopped early, identify the last accepted artifact and the first failed stage. For `incomplete_stage`, look at the reason next to the stage in the terminal. The JSON report also records `incomplete_reason` and, when available, `finish_reason` and `artifact_status`.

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

**Model choice.** The default is `deepseek-v4.1-flash-1017`. On 2026-12-08, each candidate ran both invoice cases twice in both modes with the 120-second client timeout (`--runs 2`). Three models completed every orchestrated run and kept only the expected receipt finding:

| Model | Orchestrated runs completed | Seconds per orchestrated case (max) | Calls and tokens per student run | Cost per student run |
| --- | --- | --- | --- | --- |
| `deepseek-v4.1-flash-1017` (default) | 4/4 | 39 (42) | 11 calls, 34,000 tokens | $0.0044 |
| `qwen3-235b-a22b-2507` (lower cost) | 4/4 | 25 (39) | 13 calls, 24,000 tokens | $0.0019 |
| `mercury-3` (fastest) | 4/4 | 13 (14) | 11 calls, 35,000 tokens | $0.0061 |

A student run is one repetition of both modes on both cases. Costs use the CheaperInference catalog prices on the test date. The other candidates are not recommended:

- `glm-5.3-flash` completed 3/4 and averaged 134 seconds per orchestrated case, with a maximum of 164.
- `qwen3-coder-30b-a3b` completed 4/4, but validation kept a false positive. `llama-3.3-70b` completed 3/4 and also kept a false positive.
- `claude-haiku-5.5` completed 3/4. One analysis stage failed.
- `gemini-2.5-flash-lite` completed 2/4 and reported the wrong findings.
- `mistral-small-3.2-24b-instruct`, `gpt-4.1-nano`, and `qwen3.5-flash` completed 0/4.
- In earlier runs that day, `gpt-6-luna` and `gpt-oss-120b` stopped orchestrated cases at incomplete or invalid handoffs.
- The unpinned `deepseek-v4.1-flash` completed 4/4, but one direct call hit the 120-second timeout. Use the pinned ID.

For 40 students with three runs each, plan on about 1,300–1,600 calls and 3–4 million tokens. That is roughly $0.55 with DeepSeek, $0.25 with Qwen, or $0.75 with Mercury. These results come from two repetitions per case with a few runs at once. Concurrent load from a full class is unverified. If runs slow down when everyone starts, move some students to a fallback and have them rerun their baseline on that model. Ask students to distinguish successful handoffs from correct findings.

Budget two direct calls and up to 18 orchestrated calls per student across both cases. In [the workflow](agent_workflow.py), only context and validation can read approved source via the Exercise 04a tool. Validation receives no reader when there are zero candidates. Each stage allows up to three model turns and four read requests. The model can request a follow-up read on the second turn. The final turn is reserved for the handoff. Python checks [the handoff schema](workflow_contracts.py) and whether citations refer to evidence the stage had.

</details>
