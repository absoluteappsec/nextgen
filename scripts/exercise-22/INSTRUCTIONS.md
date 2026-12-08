# Exercise 22 · Evaluate the evaluator

**15–20 minutes.** Find a regression that the overall score hides, check a judge against human-reviewed examples, and trace one failed handoff. Run from the repository root with the [course environment](../../README.md#setup--check-install). Steps 1–4 work offline.

## 1. Pick the right test cases

Open the [development](fixtures/development.json), [held-out](fixtures/held_out.json), and [regression](../exercise-00a/dataset.json) datasets. Use development cases to refine a configuration. Run the held-out cases after choosing it. Use the regression cases to check behavior you already rely on. Pick one case and identify the assumption behind its expected answer.

## 2. Find the regression

```console
python scripts/exercise-22/run_eval.py compare
```

In this scripted comparison, **Successful and correct** rises from **2/6 to 5/6**. Find `case-01` in `case_events`. Why does the [acceptance gate](fixtures/regression.json) still fail? Check the case before deciding whether to accept the change.

## 3. Calibrate the judge

```console
python scripts/exercise-22/run_eval.py calibrate --runs 2
```

The scripted judge deliberately disagrees with some entries in the [reviewed key](fixtures/calibration.json). Find `right-label-wrong-reason`. Python credits the label, and the reviewed answer gives zero for grounding. Read the reason and identify what it gets wrong. Then compare the two `evidence-gap` scores to see where the judge varies between runs.

## 4. Trace a failed handoff

```console
python scripts/exercise-22/run_eval.py trace
```

In `unsupported-validation`, find the citation to a file the validator never read. In `independent-recheck`, find the read that lets the validator reject the candidate. Propose one deterministic check that would catch the first failure and one rubric dimension to assess model reasoning.

## Optional live comparisons

Follow the [CheaperInference setup](../../README.md#cheaperinference-classroom-setup). The live judge uses `deepseek-v4.1-flash-1017`. The benchmark compares it with `gpt-oss-120b`. Ensure student keys allow both model IDs. Both models receive the same prompt and cases. Hosted benchmark and judge calls use a 120-second client timeout by default. Set `OPENAI_TIMEOUT_SECONDS` in `.env` to override it. Use a fresh output directory.

```console
python scripts/exercise-22/run_eval.py calibrate --live
python scripts/exercise-22/run_eval.py benchmark deepseek-v4.1-flash-1017 gpt-oss-120b --output-dir exercise22-results
python scripts/exercise-22/run_eval.py compare exercise22-results/baseline.json exercise22-results/variant.json
```

To judge the saved answers against the development cases, use:

```console
python scripts/exercise-22/run_eval.py compare exercise22-results/baseline.json exercise22-results/variant.json --split development --judge-model deepseek-v4.1-flash-1017
```

The judge sees the reviewed reference and the answer. Consider whether it may favor answers from the same model. For a held-out check, rerun the benchmark with `--split held-out` and the chosen prompt.

## Optional live tournament

Run this command from the repository root after setting `OPENAI_BASE_URL` and `OPENAI_API_KEY` in the course `.env`. The tournament uses `glm-5.3-flash` and `gpt-oss-120b` for analysis and `gpt-5.6-luna` as the judge. Without `OPENAI_BASE_URL`, it uses the original Bedrock models and needs AWS credentials. [CheaperInference setup](../../README.md#cheaperinference-classroom-setup)

```console
python scripts/exercise-22/human_readable_llm_judge.py
```

The terminal shows a scorecard for each of the five cases and a final leaderboard ranked by case wins. On each scorecard, compare the models’ predictions with the ground-truth label and the judge’s verdict. Add `--verbose` to see raw model responses and tracebacks. One run makes 20 live requests.

## Optional offline extensions

```console
python scripts/exercise-22/run_eval.py calibrate --pairwise --runs 2
python scripts/exercise-22/run_eval.py trace --langsmith-local
```

The scripted pairwise judge picks the first position in both orders. Expect **0/2** agreement on which answer wins. The local LangSmith trace shows a parent run and a child run without uploading them.

<details>
<summary>Instructor notes</summary>

Allow about three minutes for the datasets, four for the regression, five for calibration, and four to six for the trace. Ask students to explain why a better aggregate score can still fail a case-specific gate. In calibration, distinguish exact label correctness from the [rubric](llm_judge_eval.py) scores for the explanation. Compare scored-response agreement with agreement over all attempts when the live judge leaves cases unresolved.

The optional development benchmark makes four model calls. A live calibration makes six. A class of 30–40 running both once makes 300–400 calls. Keep the scripted results available if provider access is delayed.

The optional live tournament makes 600–800 requests if 30–40 students run it once. For a shared walkthrough, run it once and pause on a scorecard where the judge’s score and binary verdict tell different stories.

</details>
