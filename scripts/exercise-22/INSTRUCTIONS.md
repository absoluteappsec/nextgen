# Exercise 22 · Evaluate the evaluator

For classes using CheaperInference, follow the [hosted setup](../../README.md#cheaperinference-classroom-setup). The model and timing details below describe the local Ollama runs.
**15–20 minutes.** Create and activate the Python 3.12 environment, then install the pinned `requirements.txt` as shown in the [course setup](../../README.md#setup--check-install). Run commands from the repository root. Use the `compare` command below as the offline setup check. The primary path runs offline.

## 1. Inspect the dataset · 3 minutes

| Split | What to inspect |
| --- | --- |
| [Development](fixtures/development.json) | Two corrected examples from the original Exercise 22. Use them to iterate on instructions and the evaluator. |
| [Held-out](fixtures/held_out.json) | Three new cases about a cross-team cache, a bounded audit event, and replay of a signed receipt. Keep them out of optimization and use them after choosing a configuration. |
| [Regression](../exercise-00a/dataset.json) | The original Exercise 00a version 1.0 and its original case IDs. Protect behavior you already rely on. Judge calibration also uses cases from this known set. |

Inspect one assumption and the corresponding expected answer. What change in the environment would reverse the label? Held-out describes the boundary between course optimization and assessment. The course repository is public, and these cases may resemble training material. Sample size and narrow scope limit any broader conclusions. [Original-case review](DATASET_REVIEW.md)

The evaluated model receives source, assumptions, and any task context through the Exercise 00a `Sample`. It receives no expected label or answer explanation. The evaluator joins the response to the locally reviewed reference. The judge receives that reference for reasoning assessment and sees response text as untrusted data. Separating instructions and data still leaves prompt-injection risk. The judge has no tools.

## 2. Compare results and find the regression · 4 minutes

```console
python scripts/exercise-22/run_eval.py compare
```

This is a **scripted simulation** using Exercise 00a report records and the Exercise 01 comparison. Successful-and-correct rises from **2/6 to 5/6**. Find `case-01` in `case_events` and explain why the acceptance gate still fails. Check the new detections on `case-04` and `case-06`, resolved false positive on `case-02`, and the baseline execution failure on `case-05`.

The confusion matrix scores valid binary answers. `successful_and_correct` includes every attempt, and `recall_across_all_vulnerable_attempts` counts invalid and failed positive cases in its denominator. `null` represents an undefined rate. A provider error has no prediction. An invalid response has no usable prediction. Read case outcomes and consistency labels alongside pooled metrics. In scripted reports, elapsed time measures local mock processing and provider token usage is unavailable.

The [criteria fixture](fixtures/regression.json) sets precision, recall, and classification coverage minima, limits invalid responses and execution failures, and requires the selected vulnerable case on **every** observed repetition. A gate can enforce an empirical threshold, while an ordinary deterministic boundary unit test checks behavior under specified input. Observed success across repetitions can vary when the model is involved. Small samples establish limited coverage.

## 3. Calibrate the judge · 5–6 minutes

```console
python scripts/exercise-22/run_eval.py calibrate --runs 2
```

Open the [reviewed calibration key](fixtures/calibration.json) and the [rubric](llm_judge_eval.py). Each dimension uses its own 0, 1, and 2 anchors. Remediation has a null score if the response proposes no fix. The six responses span a concise correct answer, verbose technical error, correct label with wrong reasoning, persuasive incorrect label, sensible uncertainty, and unsupported verification.

The offline command uses a **scripted judge with deliberate disagreements**. Inspect the `right-label-wrong-reason` row. Python credits the binary label while the reviewed rationale earns zero. Compare each dimension to its reference and read the justification. The scripted judge varies one completeness score for `evidence-gap` across repetitions. A failed or unresolved judgment contributes no numeric score. Compare agreement among scored responses with agreement across all applicable attempts.

For a live calibration, start Ollama and pull `gemma4:e2b`. One pass makes six local requests.

```console
python scripts/exercise-22/run_eval.py calibrate --live
```

## 4. Trace the failure and propose a change · 4–6 minutes

```console
python scripts/exercise-22/run_eval.py trace
```

The command replays Exercise 08’s **mocked** stage handoffs. In `unsupported-validation`, find the route in the context handoff, the unknown guard assumption in analysis, and the validator that cites an unread policy. Locate `unsupported_reference` in validation. In `independent-recheck`, the validator reads the known policy and rejects the candidate. Compare the final evaluation in the two runs. The absent decision in the failed run represents an incomplete evaluation. These records show observable stage outputs, tool activity, and provenance checks.

Propose one change, such as requiring a policy read before a settled decision. Write a deterministic boundary assertion for citation provenance, and choose the rubric dimensions you would inspect for repeated model runs.

## Optional comparisons

Run a small live benchmark on the development cases. Pull both `gemma4:e2b` and `qwen3.5:2b` with Ollama before running it. The Exercise 00a runner holds the prompt, dataset, repetitions, and inference settings fixed. Each model runs two cases per pass. Use a fresh output directory.

```console
python scripts/exercise-22/run_eval.py benchmark gemma4:e2b qwen3.5:2b --output-dir exercise22-results
python scripts/exercise-22/run_eval.py compare exercise22-results/baseline.json exercise22-results/variant.json
python scripts/exercise-22/run_eval.py compare exercise22-results/baseline.json exercise22-results/variant.json --split development --judge-model gemma4:e2b
```

You can supply other locally pulled Ollama tags. Use `--prompt` to try a different Exercise 00a-compatible prompt on the development split. Use the selected prompt unchanged with `--split held-out`, and add `--runs 2` to observe repeatability. Each experiment needs a fresh directory. The live rubric add-on requires the original matching dataset and judges only valid analyzed responses. Judge IDs are separate from evaluated-model IDs, which are concealed in individual judge calls. When a judge shares a model with an evaluated configuration, consider self-preference as a possible source of bias. Inspect rubrics per case and use multiple metrics. The exercise ranks no universal winner.

Existing compatible 00a and 01 reports can be passed to `compare` without rerunning models. Dataset identity, case order, repetitions, inference setup, and evaluator compatibility are checked. The comparison reports prompt hashes and distinguishes model, prompt, and execution changes. Exercise 22 accepts bare JSON or one complete JSON code fence before applying the shared validation. The saved report identifies that handling as part of its execution configuration. With `--gates path/to/gates.json --enforce`, a failed gate exits 1. You can also run `compare --enforce` to see the built-in demonstration intentionally fail. The two original entry-point filenames both run the offline comparison by default.

```console
python scripts/exercise-22/run_eval.py calibrate --pairwise --runs 2
python scripts/exercise-22/run_eval.py calibrate --pairwise --live
python scripts/exercise-08/failure_demo.py --output exercise22-trace.json
python scripts/exercise-22/run_eval.py trace --input exercise22-trace.json
```

The same two responses appear in both orders. The scripted judge picks position A in both presentations, yielding **0/2** order agreement across two complete pairs. The output maps choices back to response IDs and counts unresolved pairs separately. With a live judge, agreement on two responses says little about production reliability. To evaluate a rubric change, save a reference run with `calibrate --live --output ex22-judge-before.json`. Edit the criteria and version in `llm_judge_eval.py`, have a human review the scoring key, then run `calibrate --live --output ex22-judge-after.json`. Record any changes to the key when interpreting the difference. For complete workflows, use Exercise 08’s [stage and finding evaluation](../exercise-08/INSTRUCTIONS.md).

## Optional LangSmith observability

```console
python scripts/exercise-22/run_eval.py trace --langsmith-local
```

The pinned LangSmith SDK builds a parent run for the mocked workflow and a child run for counting failed executions. Compare `parent` with `child_parent`. The payload contains only a simulation label and counts. The primary workflow forces external tracing off, including when shell tracing variables are already set. This option uses the SDK’s local mode and requires no account. [Trace configuration](https://docs.langchain.com/langsmith/trace-without-env-vars)

For a hosted instructor walkthrough, use a separately authorized workspace and an explicitly configured, instructor-owned client and project. The conceptual mapping is to start a parent run for a synthetic request and one child run per stage, attach reviewed rubric feedback, and compare experiments on the same versioned dataset. Offline evaluation runs a fixed dataset before deployment. Online evaluation samples actual traffic and may lack reference labels. Use human annotations to review disagreements before changing the judge. [Evaluation workflow](https://docs.langchain.com/langsmith/evaluation) · [Experiment comparison](https://docs.langchain.com/langsmith/compare-experiment-results) · [Annotation queues](https://docs.langchain.com/langsmith/annotation-queues)

Inspect workspace access, region, retention and deletion settings before any export. Use synthetic or explicitly authorized instructional data, minimize payloads, and exclude environment variables, credentials, private source, sensitive findings, and user information. The course runner provides local inspection. A hosted walkthrough requires separate instructor configuration. [LangSmith trace retention](https://www.langchain.com/pricing)

<details>
<summary>Instructor notes</summary>

Allow 3 minutes for dataset inspection, 4 for the regression, 5–6 for calibration, and 4–6 for failure attribution and discussion. Ask students whether the first mistake happened in collection or validation. The missing policy appears in context, and the unsupported citation becomes the first blocked decision in validation. Ask why a correct case label can coexist with a score of zero for grounding. Treat live model calls as optional and reuse the scripted output if local inference is unavailable. Use individual outcomes and assessed coverage when discussing readiness.

One development comparison uses four local model calls, and a live calibration pass uses six. For a class of 30–40 doing both once, budget 300–400 calls across their machines. In one local check Gemma and Qwen returned four valid classifications combined, and Gemma returned six valid rubric scores.

### Historical Bedrock reference results

A pre-migration run used the documented US Bedrock profiles from `us-west-2` and returned **22 valid responses**. Use current Ollama reports for the classroom comparison.

| Activity | Observed result |
| --- | --- |
| Development and held-out benchmarks | Nova 2 Lite and Claude Haiku 4.5 each classified **2/2 development cases** and **3/3 held-out cases** correctly. |
| Rubric calibration | Haiku returned **6/6** valid judgments. It matched **5/6** reference scores on each of grounding, reasoning, and completeness, and **2/2** on applicable remediation. |
| Reversed pair | Haiku preferred the same concise answer in both orders for **one pair**. |
| Saved-report review | Haiku returned valid rubric scores for **all four** saved development answers. |

**Discussion prompt.** Open `unverified-claim` in the [reviewed key](fixtures/calibration.json). The answer identifies string interpolation, then claims it verified a production database compromise and arbitrary writes. Haiku awarded **2/2** for grounding, reasoning, and completeness. The reference grades are **1, 1, and 0**. Ask students which claim the source supports, what evidence the stronger claim would need, and why both statements can share a correct binary label.

The first smoke test exposed two separate integration problems. Both comparison models returned JSON inside Markdown fences, and the pairwise judge exceeded the justification length limit. The runner accepts one complete JSON fence before validating the shared schema, and the pairwise prompt asks for one short sentence. Keep format failures separate from rubric disagreements when discussing the results.

</details>
