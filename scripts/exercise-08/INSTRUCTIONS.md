# Exercise 08 · Evaluate a three-stage agent workflow

For classes using CheaperInference, follow the [hosted setup](../../README.md#cheaperinference-classroom-setup). The model and timing details below describe the local Ollama runs.
**About 20 minutes, plus local inference time.** Use Python 3.12 and the pinned course dependencies. From the repository root, start Ollama and run `ollama pull qwen3.5:2b`. The same model runs both modes. The failure demo and tests work offline.

## 1. Inspect the architecture

Open [agent_workflow.py](agent_workflow.py) and find `run_workflow()`. Each DeepAgent handles a single stage. DeepAgents manages its model and tool turns. LCEL (`collect | analyze | validate`) connects the stages in the order chosen by Python.

| Stage | Model decisions | Validated handoff |
| --- | --- | --- |
| Context | Decide which allowlisted source to read and which evidence to pass on | Entry points, source ranges, controls, ownership, missing information |
| Analysis | Decide which A01 checks apply and which observations warrant a candidate | Checks and their applicability, candidate IDs, CWE, location, evidence, assumptions, open questions |
| Validation | Independently read and challenge the evidence for each candidate | One decision per candidate with evidence and unresolved assumptions |

Python loads the [review skill](skills/broken-access-control/SKILL.md) and includes its methodology in every prompt. This uses the same skill content in the direct and agent runs. Exercise 01a shows harness-managed skill discovery. The analysis stage receives the selected excerpts from context through the application. Context and validation can request the Exercise 04a reader. The analysis stage has no tools.

The [Pydantic contracts](workflow_contracts.py) check types and required fields. Python also checks that cited lines came from the stage's available evidence and that every candidate receives one decision. A real citation can still point to code that fails to support a claim. Use the evidence to check what the model concluded.

## 2. Run the fixture comparison

```console
python scripts/exercise-08/deepagent_sast_demo.py --output scripts/exercise-00a/results/ex08-baseline.json
```

**Direct** supplies curated source to a single model call using the analysis instructions. **Orchestrated** lets the context stage choose evidence, hands that evidence to analysis, then validates the candidates. Both analyze the same invoice detail and receipt cases from Exercise 02 with the same model and inference settings. Several things change between modes, including where the evidence comes from and how many model calls are made. Curated context is an instructor-selected comparison.

The command prints each case's stage status and saves the full JSON report. If local inference is unavailable, save the mocked handoffs from step 5 and inspect their stage records and artifacts in the same way.

## 3. Inspect the intermediate artifacts and tool activity

Open `scripts/exercise-00a/results/ex08-baseline.json` in your editor. Pick one orchestrated case and locate its `stages` and `artifacts` entries.

- In the context stage, compare the requested files and returned line ranges with the references in `artifacts.context.source_artifacts`. `scores.context` measures full-file handoff coverage against the expected relevant files. A file can be read and left out of the handoff.
- In the analysis stage, read the check reasons, candidate locations, and unresolved questions. Find the route that actually calls each handler. Does the evidence establish that the control runs on that path?
- Check `model_invocations`, tool request outcomes, elapsed time, and provider token usage. A null usage total means that a required count was unavailable. The report includes timestamps, model settings, and links to accepted artifacts within the JSON. It stores observable activity rather than hidden reasoning.

## 4. Compare candidate and validated findings

A decision can be **supported** by checked static evidence under the application assumptions, **rejected** by checked evidence, or **unresolved** when evidence is insufficient. The old labels `CONFIRMED`, `DOWNGRADED`, and `FALSE_POSITIVE` described review judgments. In this exercise a supported decision establishes a static assessment under stated assumptions. Runtime verification would require separate evidence.

`scores.candidate` and `scores.final` show benchmark matches, unmatched candidates, duplicates, and misses at their respective stages. For the orchestrated run, compare the two scores on the same case to see what validation retained, rejected, or left unresolved. Direct mode reports candidates only. The scorer matches by CWE, behavior, and the exact source line registering the affected route. A match can still have flawed reasoning. Duplicate reports count against precision. Recall across all attempts also counts misses from failed workflows. A zero denominator appears as `null`.

Authentication gives the application an identity to check. It does not grant access to a particular invoice. Check the registered route and any middleware before drawing a conclusion. UUIDs and URL prefixes do not grant permission. Treat a check as inapplicable when evidence establishes that the related operation or boundary is absent. Use unknown when coverage is insufficient.

## 5. Watch failures propagate offline

If the live run stalls or a stage fails output validation, save the live report when available and continue with the scripted handoffs below. Check each case's status in the live report. A run can save a report and exit successfully even if a case failed.

```console
python scripts/exercise-08/failure_demo.py --output scripts/exercise-00a/results/ex08-mocked.json
python -m unittest discover -s scripts/exercise-08/tests -v
```

The mock first declares its inventory incomplete, so analysis never runs. Next it passes a partial but usable inventory and the analyst proposes a claim about a guard. The validator tries to cite a file it never read, so Python stops before accepting a decision. Finally the validator reads the guard and rejects the candidate. The provenance gate detects an unread citation. It cannot tell whether the model interpreted a real citation correctly.

Invalid or truncated final messages, unsafe tool requests, provider failures, and exceeded limits stop the required stage. An unknown artifact returns a recorded error and no source. The model can continue within its remaining budget and must still pass the evidence checks. Reports keep earlier accepted artifacts when a required stage fails. Partial model messages and tool results cannot become stage artifacts.

**Instructor checkpoint.** If a live case has yet to produce a complete handoff when the class reaches this section, show the scripted report and ask students to identify the last accepted artifact and the condition that stopped the next stage. Use a completed live case, if available, to discuss whether its citations actually support its conclusion.

## 6. Change one stage instruction and rerun

Copy [stage_instructions.json](stage_instructions.json) in your editor to `scripts/exercise-00a/results/ex08-revised-instructions.json`. Change one instruction, such as asking analysis to explicitly map the server-established caller to the owner of the accessed resource. Keep the model, corpus, and repetitions the same.

```console
python scripts/exercise-08/deepagent_sast_demo.py --instructions scripts/exercise-00a/results/ex08-revised-instructions.json --output scripts/exercise-00a/results/ex08-revised.json
```

Compare the two JSON reports. Did completion, context coverage, or the findings change? Did the change improve the evidence, or just the wording? This benchmark has two related cases and one expected finding. Use it to diagnose stages. Repeat before attributing changes to a prompt. More tool choices and stages create more opportunities to gather evidence and more ways to fail.

To inspect a freshly generated run without validation, use a separate filename.

```console
python scripts/exercise-08/deepagent_sast_demo.py --modes no-validation --output scripts/exercise-00a/results/ex08-candidates.json
```

## Capabilities and limits

The default workflow has an in-memory DeepAgents backend and a snapshot of three approved source files. It runs no analyzed source and exposes no shell, outbound requests, repository writes, or subagent delegation. The stage middleware filters tools before sending requests to the model and checks again at execution. If the provider supports required tool selection, Python requires an initial read in context and in validation when there are candidates. The model still selects the file. The Exercise 04a reader enforces the path allowlist and size and line limits. Treat source and tool replies as data. Tool descriptions and skill instructions guide the model. The application code enforces access.

Each stage permits up to three model calls and four source requests without retries. With Ollama, evidence stages use native tool calls for the read batch and schema-constrained JSON for the handoff. Validation receives no reader when analysis returns zero candidates. An oversized tool batch is rejected before execution. The harness checks its 70-second stage and 180-second per-case deadlines before and after model calls. Graph recursion is capped at 24 steps.

## Optional instructor walkthrough with VTM

The larger VTM Django application remains a static review target. Use a dedicated trusted checkout under `scripts/exercise-08/repo`. The workflow reviews up to four vetted Python files from one directory and reports missing context. This mode has no benchmark ground truth. Keep credentials out of the selected files, since source evidence may be read by the local model. [Vulnerable Task Manager](https://github.com/redpointsec/vtm)

```console
python scripts/exercise-08/deepagent_sast_demo.py --vtm-dir scripts/exercise-08/repo/taskManager --vtm-file taskManager_urls.py --vtm-file models.py --output scripts/exercise-00a/results/ex08-vtm.json
```

These files cover routing and ownership models. The checkout's `views.py` exceeds the shared reader's 32 KiB file limit, so use the walkthrough to discuss which conclusions the selected files can support.

Use the [Django authorization examples](DJANGO_AUTHORIZATION_REFERENCE.md) to walk through ownership checks, queryset scoping, and permissions for writes. The examples are instructor material for the VTM walkthrough and sit outside the benchmark prompts.

The legacy standalone file and directory helpers and the intentionally vulnerable URL fetch lesson remain in Exercise 08 for isolated instructor review. The benchmark and VTM walkthrough share the constrained reader and the same stage policy. The [multi-skill demonstration](../extras/exercise-23/INSTRUCTIONS.md) remains supplemental.

<details>
<summary>Trainer notes</summary>

Allow 3 minutes for architecture, 7 for inspecting a run, 3 for the failure demo, and 7 for changing an instruction and comparing saved results. If provider access is delayed, use the offline demo and inspect a previously saved run. Compare candidate and final results within one workflow before comparing separate runs. Ask the room to locate the earliest handoff where an error becomes visible, then identify which model decision or Python check should change.

For a class of 30–40 running both modes once, budget two direct calls plus up to 18 orchestrated calls per student across both cases. The configured gates can end attempts earlier. Have students read the stage failure before interpreting a missing final decision. The offline demo provides a predictable example of independent rechecking. In the matched fixture check, Qwen completed one orchestrated case and Gemma 4 E2B completed zero. Both completed two direct cases. Qwen is the default here because students need an observable handoff to compare. With the final empty-candidate schema, Qwen completed both cases in both modes in about 34 seconds, using 11 calls and 18,671 reported tokens on one machine. It still missed the receipt finding and retained an unsupported detail finding. Ask students to compare successful handoffs with the findings scored against the reviewed key. Use a saved report or the scripted example when the live model fails a stage.

</details>
