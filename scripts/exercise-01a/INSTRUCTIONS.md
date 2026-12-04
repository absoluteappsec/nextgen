# Exercise 01a · Evaluate an Agent Skill

**15–20 minutes, plus model response time.** In Exercise 01, you measured a security review prompt. Here you will package its review steps in a reusable Agent Skill and measure how the execution setup changes the results. Use the Python 3.12 course environment, the pinned requirements, and the same AWS Bedrock configuration you used in Exercise 01. Run the commands from the repository root.

## 1. Find the methodology

Open the [Exercise 01 task-specific prompt](../exercise-01/prompts/task-specific.txt). Its numbered steps explain how to review the code. Its JSON instructions define what the evaluator expects back. Keep these roles separate as you read the [security-code-review skill](skills/security-code-review/SKILL.md).

To turn the prompt into a skill, put the numbered review steps in the Markdown body. Above them, between two lines containing `---`, add YAML **frontmatter** with `name` and `description`. The name is lowercase, uses hyphens between words, and matches the skill directory. The description says both what the skill does and when to use it. The runner still provides the JSON instructions, so other applications can reuse the review steps with their own output formats. Leave benchmark cases and answers out of the skill.

Validate the course examples.

```console
python scripts/exercise-01a/skill_eval.py validate-skills
```

## 2. Run three configurations

Each command evaluates the same six cases once. Use a fresh output filename each time. If your course setup uses a different Bedrock model, pass the same `--model ID` to all three commands. Keep the region, profile, and number of repetitions fixed.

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

Look at the terminal's discovery and complete-read counts, or open `skill_evidence` in the JSON report. Attempts follow the same order as the report's runs and their cases. A discovered name shows the harness produced metadata. A complete read shows that the tool returned every line of the methodology. Check the response's reason separately for how the model applied the instructions. A valid classification can occur even when the model never requests the body.

## 3. Compare and change one step

```console
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex01a-direct.json scripts/exercise-00a/results/ex01a-harness.json scripts/exercise-00a/results/ex01a-skill.json
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex01a-harness.json scripts/exercise-00a/results/ex01a-skill.json
```

A versus B measures the effect of introducing the harness and its routing instruction. B versus C measures the effect of delivering the same methodology as a skill within that harness. Treat the comparison warning about execution configuration as expected. The benchmark holds model ID, inference settings, cases, schema, and scoring fixed. B and C expose the same tool for one read of the virtual skill path. Only C has a file at that path. Harness middleware, skill metadata, instruction placement, and the extra model turn a skill read can require all affect the comparison. On the final turn after a read, the pinned Bedrock adapter converts tool history to text when the tool is no longer offered. This can produce a warning in the terminal. The graph caps each attempt at three model turns. Internal recovery may issue additional provider calls. Report token totals use completed turns when the provider reports usage for every turn. The evidence log keeps the available usage from individual completed turns, including when a later turn fails.

Compare successful-and-correct rates, missed vulnerabilities, false alarms, and token counts. Inspect any invalid outputs and execution failures before attributing a difference to a skill. A skill can improve, worsen, or preserve the results. Packaging makes a methodology reusable. Measure accuracy separately on the cases you care about.

Copy the `security-code-review` folder into `scripts/exercise-00a/results/ex01a-edit/` so the copied directory is named `security-code-review`. In its `SKILL.md`, change one review step and predict how it might affect a result. Keep the output contract and other settings fixed. Then compare the edited skill with C.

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
