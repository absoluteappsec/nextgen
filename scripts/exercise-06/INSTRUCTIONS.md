# Exercise 06 · Hybrid source code analysis

**15–20 minutes plus model response time.** Compare reviewing every file with reviewing only files a syntax rule flags.

Run from the repository root with the [course environment](../../README.md#setup--check-install). The live comparison uses `glm-5.3-flash` through [CheaperInference](../../README.md#cheaperinference-classroom-setup).

## 1. Find the query sites

```console
python scripts/exercise-06/sca_deterministic_few_shot.py --discover-only
```

Expect **3 of 4** annotated query sites. The rule looks for calls spelled `cursor.execute(...)`. Open [the fixtures](fixtures/) and [the answer key](fixtures/ground_truth.json). Find the query in `case_d` that the rule missed and explain why its spelling matters. The scanner parses the files without running them.

## 2. Compare the reviews

```console
python scripts/exercise-06/sca_deterministic_few_shot.py
```

**Direct** reviews all four files. **Hybrid** sends the discovered snippet and the full file for each candidate. It skips a file if discovery finds no candidate. Both strategies use the same model and review prompt.

In `strategies`, compare the two vulnerable cases. Read the cited lines and decide whether they support each conclusion. Check the fixed column mapping in `case_c` if either strategy flags it.

## 3. Explain the missed case

Compare `candidate_completeness`, `recall_on_classified_cases`, and `end_to_end_recall`. Candidate completeness counts query sites. End-to-end recall counts all known vulnerabilities, including any case discovery skipped or the model failed to classify. Which metric captures the cost of the missed candidate?

## Optional checks

If the model is unavailable, the offline tests show how hybrid review can classify every case it attempts correctly and still detect only **1 of 2** vulnerabilities.

```console
python -m unittest discover -s scripts/exercise-06/tests -v
```

With a trusted Exercise 08 VTM checkout, you can inspect one Python file. These reports have no answer key. Check the file before sending its contents to CheaperInference.

```console
python scripts/exercise-06/sca_deterministic_few_shot.py --source scripts/exercise-08/repo/taskManager/models.py --discover-only
python scripts/exercise-06/sca_deterministic_few_shot.py --source scripts/exercise-08/repo/taskManager/models.py --source-mode direct
```

<details>
<summary>Instructor notes</summary>

Spend about four minutes on discovery, six on comparison, and five to ten on discussion. One comparison makes seven calls per student, or 210–280 for a class of 30–40. Use the offline tests if inference is delayed. The hybrid recall ceiling is **1 of 2** on these fixtures. Ask students to explain the difference between a missed candidate, an unsupported finding, and a failed model call.

</details>
