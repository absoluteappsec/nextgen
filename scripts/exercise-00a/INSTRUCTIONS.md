# Exercise 00a · Establish a security analysis baseline

Start with a known set of cases, measure the current behavior, and save the results. In later exercises, rerun the same cases after changing a prompt, adding context, or introducing skills, tools, and agents. Change one part of the system at a time so you can compare its results to the baseline.

## Run the baseline

Use the course's Python 3.12 environment and pinned `requirements.txt`. Use the same AWS credentials and region or profile as the other Bedrock exercises. The runner loads `.env` through the course's existing dotenv convention. Keep credentials and `.env` files out of Git.

The default US Nova Micro inference profile accepts requests from `us-east-1`, `us-east-2`, and `us-west-2`. If your course account uses another region, pass a compatible model or inference profile ID with `--model`. For example, use `--model eu.amazon.nova-micro-v1:0` with a supported EU source region. [AWS Nova Micro model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-micro.html)

1. From the repository root, run the baseline as provided.

   ```console
   python scripts/exercise-00a/baseline_eval.py
   ```

   The default makes six independent requests to Amazon Nova Micro. The runner prints the result of each case and saves a timestamped JSON report under `scripts/exercise-00a/results/`. Keep that report as your **baseline**, the reference measurement you will compare with later runs.

2. Repeat with the same settings. This command records two passes together so you can compare case IDs within one report. Keep the same model, prompt, and dataset for this comparison.

   ```console
   python scripts/exercise-00a/baseline_eval.py --runs 2
   ```

   Model responses can vary across executions even at temperature zero. A case is **consistent** if every run returns the same valid binary classification, **inconsistent** if valid runs disagree, and **incomplete** if some or all runs have no valid classification and the available labels agree. Case-level consistency measures agreement even when the classification is wrong.

3. Open the saved JSON and find the prediction, ground truth, outcome, and time for each case. Review any failed or invalid responses alongside incorrect predictions. When both runs return the same label, compare their explanations and categories too.

## Follow one case through the code

1. Pick a case in `dataset.json`. Find its `sample` and `ground_truth` fields.
2. In `baseline_eval.py`, start with `main()` and follow the call to `evaluate_case()`. Inside that function, `invoke(case.sample)` sends the sample to the model. `build_messages()` shows the exact inputs to the request.
3. In `evaluation.py`, follow `validate_response()` and `classify()`. If a vulnerable case gets a valid `false` prediction, it becomes an FN. If the response leaves out `is_vulnerable`, it becomes an invalid response and reduces coverage.
4. Find the case in your saved report and look at how `calculate_metrics()` uses its outcome. Read `save_report()` later if you're curious about how the file gets written.

## Read the results

**Ground truth** is the reviewed expected answer for a code sample under its stated application assumptions. This dataset includes matched pairs with and without an effective security control. The model receives the code and assumptions. The evaluator compares the model's binary answer to the expected label afterward.

| Outcome | Meaning |
| --- | --- |
| True positive (TP) | The model flagged a vulnerable sample. |
| False positive (FP) | The model flagged a sample labeled non-vulnerable. |
| False negative (FN) | The model missed a vulnerable sample. |
| True negative (TN) | The model classified a sample labeled non-vulnerable correctly. |

| Metric | Calculation |
| --- | --- |
| Precision | TP divided by all valid positive predictions (TP + FP). |
| Recall | TP divided by all vulnerable cases with a valid prediction (TP + FN). |
| Accuracy | Correct predictions divided by all valid predictions. |
| Classification coverage | Valid predictions divided by all attempted cases. |
| Successful and correct | Correct predictions divided by all attempted cases. Use this alongside accuracy to account for attempts without a valid answer. |

A zero denominator appears as `undefined` in the terminal and `null` in JSON. An **execution failure** occurs when the model call raises an error, such as an AWS access failure or timeout. An **invalid response** occurs when a call returns without a usable answer, such as malformed JSON or a missing field. Both lower coverage and remain outside the confusion matrix. The report includes token usage when the integration provides it.

The score measures binary agreement with the ground truth. Inspect `vulnerability_type` and `reason` yourself to assess the quality of the analysis. Vulnerability verification requires its own evidence.

## Compare and reflect

- Which cases produced false positives or false negatives? Which control or application assumption should the explanation have addressed?
- Did any binary labels change? Did explanations or categories change even where binary classifications agreed?
- How did invalid responses or execution failures affect coverage and the successful-and-correct rate?
- What does this small, balanced dataset leave out? What additional cases would test whether an improvement generalizes?
- What single change would you try next? Which metric and case outcomes would show whether it helped?

After you save the baseline, you can use `--prompt PATH` for a different prompt, `--model ID` for another Bedrock model or inference profile, and `--output PATH` to save to a new JSON file of your choice. Keep your original report and compare by case ID using the dataset version and hash.

Run the offline tests from the repository root.

```console
python -m unittest discover -s scripts/exercise-00a/tests -v
```

Later exercises can reuse `evaluation.py`. Pass `evaluate_case` an adapter that accepts a `Sample` and returns a `ModelResponse` containing the candidate JSON text and optional usage metadata. The same validation, scoring, and consistency calculations then apply.
