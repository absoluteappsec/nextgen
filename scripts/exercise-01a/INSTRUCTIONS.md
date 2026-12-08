# Exercise 01a · Evaluate an Agent Skill

For classes using CheaperInference, follow the [hosted setup](../../README.md#cheaperinference-classroom-setup). The model and timing details below describe the local Ollama runs.
**15–20 minutes, plus model response time.** In Exercise 01, you measured a security review prompt. Here you will package its review steps in a reusable Agent Skill and measure how the execution setup changes the results. Use the Python 3.12 course environment, the pinned requirements, and the same local Ollama configuration you used in Exercise 01. Run the commands from the repository root.

## 1. Find the methodology

Open the [Exercise 01 task-specific prompt](../exercise-01/prompts/task-specific.txt). Its numbered steps explain how to review the code. Its JSON instructions define what the evaluator expects back. Keep these roles separate as you read the [security-code-review skill](skills/security-code-review/SKILL.md).

To turn the prompt into a skill, put the numbered review steps in the Markdown body. Above them, between two lines containing `---`, add YAML **frontmatter** with `name` and `description`. The name is lowercase, uses hyphens between words, and matches the skill directory. The description says both what the skill does and when to use it. The runner still provides the JSON instructions, so other applications can reuse the review steps with their own output formats. Leave benchmark cases and answers out of the skill.

Validate the course examples.

```console
python scripts/exercise-01a/skill_eval.py validate-skills
```

## 2. Run three configurations

Each command evaluates the same six cases once. Start Ollama and pull `gemma4:e2b`. Choose fresh output filenames. If you select another local model with tool support, use the same `--model ID` and repetition count for all three commands.

```console
python scripts/exercise-01a/skill_eval.py direct --runs 1 --output scripts/exercise-00a/results/ex01a-direct.json
python scripts/exercise-01a/skill_eval.py harness --runs 1 --output scripts/exercise-00a/results/ex01a-harness.json
python scripts/exercise-01a/skill_eval.py skill --runs 1 --output scripts/exercise-00a/results/ex01a-skill.json
```

| Configuration | Instructions and execution |
| --- | --- |
| A · Direct | Invoke the model with the Exercise 01 task-specific prompt. |
| B · Harness | Give the full prompt directly to a minimal DeepAgents harness and tell it that this run has no skill to read. |
| C · Skill | Use the same harness and JSON instructions. Discover the review steps as a skill and ask the model to read them before answering. |

In C, DeepAgents 0.7.1 discovers the skill's name and description. The model can then request the body with `read_file`. This is **progressive disclosure**. A skill with supporting files can guide the model to read those files when they apply.

Look at the terminal's discovery and complete-read counts, or open `skill_evidence` in the JSON report. To trace a case, match its position in the run to its attempt number. For a single run, the first case is attempt 1. Check three things in order.

1. **Discovered.** The name appears in `discovered_skills` after the harness indexes the skill's metadata.
2. **Read.** A value of `1` in `successful_skill_reads` means the tool returned every line of the methodology.
3. **Applied.** Read the saved `reason` to see whether the answer cites the right control or missing check. A case can have a valid classification even when the model never requests the skill body.

## 3. Compare and change one step

```console
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex01a-direct.json scripts/exercise-00a/results/ex01a-harness.json scripts/exercise-00a/results/ex01a-skill.json
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex01a-harness.json scripts/exercise-00a/results/ex01a-skill.json
```

A versus B measures the effect of introducing the harness and its routing instruction. B versus C measures the effect of delivering the same methodology as a skill within that harness. The benchmark holds model ID, inference settings, cases, schema, and scoring fixed. B and C expose the same read tool. Only C has a file at the allowed path. Skill metadata, where the instructions appear, and the extra turn for a read can affect the results.

Start with **Successful and correct** (correct answers out of all attempts) and **Classification coverage** (valid answers out of all attempts). Then check which vulnerable cases were missed, which non-vulnerable cases were flagged, and how token usage changed. A skill can improve, worsen, or preserve results. Packaging makes a methodology reusable. Measure accuracy on the cases you care about.

- **Execution configurations differ** is expected in the comparison output. The comparer reports that A, B, and C intentionally deliver the instructions differently.
- **Tool results** appear as native Ollama tool messages. The final turn after a read uses JSON mode.
- **Invalid response** includes a truncated or malformed answer. **Execution failure** means the call or harness raised an error. If a run produces zero valid classifications, the runner still saves the report and exits with status 1. Use the report to find out what happened.

The graph limits each attempt to three model turns. Internal recovery may issue additional provider calls. Token totals use completed turns when usage is reported for every turn. The evidence log keeps available usage from individual completed turns, including when a later turn fails.

Copy the [security-code-review folder](skills/security-code-review/) to `scripts/exercise-00a/results/ex01a-edit/security-code-review/`. Keep the folder name and frontmatter name matched. In the copied `SKILL.md`, change one review step and predict what might change in the results. Keep the other settings fixed. Then compare the edited skill with C.

```console
python scripts/exercise-01a/skill_eval.py skill --skill-dir scripts/exercise-00a/results/ex01a-edit/security-code-review --runs 1 --output scripts/exercise-00a/results/ex01a-edited.json
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex01a-skill.json scripts/exercise-00a/results/ex01a-edited.json
```

## Optional walkthroughs

See the [skill catalog](SKILL_CATALOG.md) to explore framework references, a deterministic route inventory, a review of browser evidence, and the existing multi-skill example.

The `SKILL.md` content and linked resources are portable. Discovery paths, tool availability, and enforcement depend on the harness. This benchmark gives DeepAgents an in-memory copy of one skill file and checks tool calls in Python. It provides no shell, browser, HTTP, or host filesystem tool. A Markdown instruction does not grant or enforce permissions. Review third-party skills and scripts before loading them, and treat source and tool output as untrusted data.

Run the offline tests from the repository root.

```console
python -m unittest discover -s scripts/exercise-01a/tests -v
```

[Agent Skills specification](https://agentskills.io/specification)

## Trainer notes

<details>
<summary>Facilitation plan and live benchmark</summary>

Spend about three minutes comparing the prompt to the skill, five minutes launching A/B/C and tracing one case, five minutes discussing the comparison, and five minutes editing one review step and comparing it with C. Let students make a prediction before showing the reference results. Save the catalog and browser-evidence walkthrough for optional exploration.

One local Gemma skill run completed all six reads and classified all six cases, with five correct labels, 6,225 reported tokens, and about 11 seconds elapsed on one machine. Budget 18–42 model calls per student across the three modes at the configured limits. For 30–40 students running in parallel on their own machines that is 540–1,680 calls per comparison. One full repeat doubles it.

In one historical Nova Micro run, each mode attempted all six cases once. All three modes finished without execution failures.

| Mode | Successful and correct | Accuracy on classified cases | Invalid responses | Tokens |
| --- | ---: | ---: | ---: | ---: |
| A · Direct | 5/6 | 5/6 (83.3%) | 0 | 2,309 |
| B · Harness | 3/6 | 3/4 (75.0%) | 2 | 7,559 |
| C · Skill | 3/6 | 3/5 (60.0%) | 1 | 10,700 |

1. **Compare the denominators.** B and C tied on correct answers across all attempts. C produced one more valid answer. Ask students why its accuracy among classified cases was lower and which measure they would report to a reviewer.
2. **Separate discovery, reading, and reasoning.** In this run the skill was discovered on six attempts and the read tool succeeded on five. Ask students to trace one of their own C attempts and identify what each piece of evidence establishes. In the reference run, C called the profile ownership flaw broken access control where A and B called it SQL injection. Ask the class to check the code and assumptions before giving credit for the explanation.
3. **Discuss cost and experimental limits.** C used about 1.4 times the tokens of B in this run. Have students identify which attempts included a read and compare their token usage. Ask whether that cost changes how they would package or use the methodology. One pass on six cases gives an example for discussion. Use equal repetitions and independently labeled cases before drawing a broader conclusion.

</details>
