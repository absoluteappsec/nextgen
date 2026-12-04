# Exercise 01 · Evaluate prompt changes

Measure how changing the instructions affects security code review. Use the same six cases and Bedrock runner from Exercise 00a. A **prompt** is the text that tells the model what to do. The runner supplies the same code and application assumptions and validates the model's response. Each prompt includes the instructions for the required JSON format.

Use your Python 3.12 course environment and the same Bedrock configuration as [Exercise 00a](../exercise-00a/INSTRUCTIONS.md). Run the commands from the repository root. The examples use the course's default Nova Micro profile and two runs per prompt, or twelve model calls per report. If you selected a different model in Exercise 00a, pass that same `--model ID` to every benchmark command. Use the same AWS region and profile throughout.

## 1. Inspect your baseline

Open the [original baseline prompt](../exercise-00a/prompts/baseline.txt). Identify what it asks the model to do and the three fields each answer must contain. Leave the file as provided.

Open your saved Exercise 00a JSON report. Find its `prompt`, `model_id`, `inference_configuration`, `dataset`, and `runs`. Under `aggregate_metrics`, find the number of correct classifications out of all attempts in `successful_and_correct`. For a direct comparison, the reference report needs the same settings and two runs. If your saved report meets those conditions, use its path in place of `ex01-baseline.json` below. Otherwise, capture a two-run reference with the original prompt.

```console
python scripts/exercise-00a/baseline_eval.py --runs 2 --output scripts/exercise-00a/results/ex01-baseline.json
```

Choose a fresh output filename for each experiment. The runner preserves already saved reports.

## 2. Try the task-specific prompt

Read [task-specific.txt](prompts/task-specific.txt). The prompt turns the general task into a short code review procedure. It asks who controls each input, what needs protection, and which controls are on the path to the resource or operation. For access control, it asks whether permission covers the specific action or object. For injection, it asks whether untrusted input can become part of an interpreted instruction. The reason should cite code or an assumption that supports the decision.

Keep the original JSON contract. Use `true` or `false` for `is_vulnerable`, include the applicable category or `null` in `vulnerability_type`, and give a short `reason`.

```console
python scripts/exercise-00a/baseline_eval.py --prompt scripts/exercise-01/prompts/task-specific.txt --runs 2 --output scripts/exercise-00a/results/ex01-task-specific.json
```

## 3. Change one instruction

Save a copy of `task-specific.txt` as `scripts/exercise-01/prompts/my-task-specific.txt`. Change one review instruction and write down what you expect to see. For example, ask the model to identify where the caller's permission comes from when it discusses access control. Leave the JSON instructions as provided. Keep the model, dataset, inference settings, and number of runs fixed.

```console
python scripts/exercise-00a/baseline_eval.py --prompt scripts/exercise-01/prompts/my-task-specific.txt --runs 2 --output scripts/exercise-00a/results/ex01-custom.json
```

## 4. Add worked examples

Read [few-shot.txt](prompts/few-shot.txt). A **few-shot prompt** includes a small number of worked examples. This version keeps the task-specific instructions and adds two pairs of standalone examples. Within each pair, similar-looking code gets a different result because a security control changes. The examples show how to support both vulnerable and non-vulnerable answers.

Keep prompt examples separate from the evaluation cases. Showing the model a benchmark case or its expected answer can reward recognition of the example instead of applying the review method to a new case. Use independently written examples and keep evaluation cases, hints, and explanations out of your prompt.

```console
python scripts/exercise-00a/baseline_eval.py --prompt scripts/exercise-01/prompts/few-shot.txt --runs 2 --output scripts/exercise-00a/results/ex01-few-shot.json
```

## 5. Compare the results

Use the offline comparison command with a reference report followed by one or more alternatives. The bracketed value next to each case shows consistency across repetitions. The outcomes appear in run order for each case.

```console
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex01-baseline.json scripts/exercise-00a/results/ex01-task-specific.json scripts/exercise-00a/results/ex01-custom.json scripts/exercise-00a/results/ex01-few-shot.json
```

To isolate the effect of the worked examples, use the original task-specific report as the reference. To isolate your own instruction change, compare the edited version against that same reference.

```console
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex01-task-specific.json scripts/exercise-00a/results/ex01-custom.json scripts/exercise-00a/results/ex01-few-shot.json
```

The comparer warns and skips pairs with conflicting recorded settings, AWS regions or configured profiles, dataset identities, schemas, scoring versions, or run counts. If a report lacks AWS metadata, confirm the same AWS setup was used. Older reports may also lack explicit schema and scoring metadata. A comparison involving one of these reports is provisional, so rerun the configuration named in the warning to verify those settings.

- Start with the successful-and-correct rate and coverage. Higher accuracy with lower coverage can mean the prompt returned usable answers only on easier cases. Check invalid outputs and execution failures separately.
- Compare precision and recall alongside their denominators. Look at specific cases that changed, such as a false negative becoming a true positive or a previously correct decision becoming a false positive. Check whether each change repeats.
- Open the saved `reason` and `vulnerability_type` beside the ground-truth explanation. A correct binary answer can still cite the wrong control, identify the wrong weakness, or rely on an unsupported assumption. Assess the evidence separately from the score.
- Compare time and reported token totals. Time includes client setup and network calls. Token counts show how many attempts reported usage. A longer prompt can add tokens and instructions without improving decisions. Conflicting directions or irrelevant examples can make answers less useful. Use the saved evidence before attributing a difference to prompt length or claiming an improvement on this small dataset.

## Optional supplement · Juice Shop prompt frameworks

The original [Juice Shop walkthrough](JUICE_SHOP_SUPPLEMENT.md) uses vector retrieval and covers the Basic, APE, RACE, COSTAR, and Reflexion prompts. It remains available as a separate activity with its original script and prompts.

```console
python scripts/exercise-01/prompt_engineering.py
```

## Discussion · What belongs in an Agent Skill?

Which parts of the prompt would you want to reuse on a different codebase? Consider identifying trust boundaries, tracing caller-controlled data, checking authorization at the resource or operation, and citing evidence. Which details should stay with this experiment, such as the output schema or examples? How would you use the same benchmark later to measure the effect of packaging the review procedure into an Agent Skill?

## Trainer notes

<details>
<summary>Live benchmark and discussion prompts</summary>

Use this exercise early in the course. Have students predict how the prompt changes will affect false positives and false negatives. Then let them run the comparison on their own reports before showing these results.

In a live Nova Micro benchmark, each prompt ran twice on the same six cases with the same model settings. All responses were valid.

| Prompt | Correct classifications | False positives | False negatives | Precision | Recall | Total tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Baseline | 6/12 | 6 | 0 | 50.0% | 100% | 3,014 |
| Task-specific | 8/12 | 4 | 0 | 60.0% | 100% | 4,682 |
| Few-shot | 8/12 | 0 | 4 | 100% | 33.3% | 12,119 |

1. **Discuss the accuracy tie.** Both variants got 8 of 12 classifications right. The task-specific prompt caught all three vulnerable cases in both runs and still produced false positives. The few-shot prompt eliminated false positives, missed both access-control weaknesses in both runs, and used about 2.6 times as many tokens as the task-specific prompt. Which would you choose for a first-pass security review? What would change your answer?
2. **Read the evidence behind a true positive.** In `case-01`, the task-specific prompt correctly flagged the profile lookup as vulnerable but called it SQL injection. Have students identify the missing ownership check and explain what the bound SQL parameter actually protects.
3. **Ask what the benchmark can support.** Two runs give 12 attempts on six distinct cases. Use them to examine repeatability and discuss tradeoffs on this dataset. What new, independently labeled cases would you add before trusting either prompt on unfamiliar code?

</details>
