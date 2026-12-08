# Final group project · Engineer an Agentic AppSec Workflow

Use the protected second half of Day 2 to build and evaluate a workflow for one AppSec question. Choose **Source Code Analysis** or **Dynamic Application Security Analysis**. Both tracks use the same deliverables and peer review rubric.

Work from the repository root in the [Python 3.12 course environment](../../README.md#setup--check-install). Use the pinned requirements and the local Ollama setup from Exercise 00. Keep credentials, session data, and unrelated local files out of prompts, reports, and Git. Put experiment artifacts under `scripts/exercise-00a/results/`, which Git ignores. Run `python --version` and use the [offline check](COMPONENTS.md#offline-checks) before starting.

## Four milestones

| Milestone | What your group produces |
| --- | --- |
| **Define and Evaluate** | A narrow security objective, scope and risk assessment, and a written evaluation plan with expected results, a baseline configuration, and acceptance criteria. Do this before changing the workflow. |
| **Design and Implement** | A runnable workflow with explicit stage responsibilities and intermediate outputs, security-relevant context, one reusable Agent Skill, one controlled custom tool, and one bounded DeepAgents task. One agent stage is sufficient. |
| **Execute and Investigate** | Saved execution records and a security assessment. Inspect a stage handoff, a tool result, and the underlying evidence. Record rejected requests, invalid responses, missing evidence, and failures as distinct outcomes. |
| **Improve and Measure** | A baseline and variant run on the same cases, a case-level comparison and regression check, and a retrospective. Change one meaningful variable and hold the other settings fixed. |

Use the [templates](TEMPLATES.md) and the [component catalog](COMPONENTS.md). An Agent Skill packages a review method. A tool provides a capability that Python bounds. A stage hands its output to the next stage. Start with the fewest stages that make these responsibilities clear. Keep MCP, extra agents, chatbots, and hosted observability for optional extensions.

## Track A — Source Code Analysis

Choose authorized local source or an approved open-source checkout, one weakness or security question, and a handful of files. Examples include a Django authentication control inventory, authorization on one Express operation, or a narrowly scoped SQL review. Choose how to profile the application, select context, inspect candidates, independently review supporting and contrary evidence, and report. Use the [manual AppSec methods](../../README.md#optional-final-group-lab-methods) to decide which controls and trust boundaries matter.

**Minimum project.** Review one security behavior using two independently reviewed fixture cases, ideally one that supports the hypothesis and one that challenges it. Use one bounded agent stage to choose or interpret evidence from a controlled reader, then verify citations and report a decision for each case. Compare one change, such as context selection or a stage instruction. Stop after you have paired records, one regression check, a supported or unresolved assessment, and a retrospective. You may choose your own fixture and evaluator.

**Optional starter.** Reuse the two invoice cases from [Exercise 08](../../scripts/exercise-08/INSTRUCTIONS.md), the [Exercise 02 context corpus and case key](../../scripts/exercise-02/context_dataset.json), and the [broken-access-control skill](../../scripts/exercise-08/skills/broken-access-control/SKILL.md). The shipped workflow collects allowlisted source, analyzes candidates, and independently validates them. The Exercise 04a reader bounds the source access. Run the baseline, copy [stage_instructions.json](../../scripts/exercise-08/stage_instructions.json) into the results directory as `capstone-static-instructions.json`, and change one instruction before running the variant. Both commands default to Exercise 08’s `deepseek-v4.1-flash-1017` with CheaperInference configured. Check that your key allows that model. For a local run, pull `qwen3.5:2b` in Ollama. Use the same model in both commands. Choose fresh output filenames on reruns.

```console
python scripts/exercise-08/deepagent_sast_demo.py --modes orchestrated --runs 1 --output scripts/exercise-00a/results/capstone-static-baseline.json
python scripts/exercise-08/deepagent_sast_demo.py --modes orchestrated --runs 1 --instructions scripts/exercise-00a/results/capstone-static-instructions.json --output scripts/exercise-00a/results/capstone-static-variant.json
```

Compare the two reports side by side by `case_id`. Inspect `stages`, `artifacts`, and the per-run `scores` for completion, evidence coverage, and what validation retained or rejected. Real line references establish where evidence came from. Read the cited code to check whether it supports the decision. [Exercise 06's four SQL fixtures](../../scripts/exercise-06/fixtures/) provide a different reviewed dataset and native discovery and decision scores.

**Offline starter.** Use the [scripted-stage pattern](DYNAMIC-START.md#scripted-model-fallback) and point `SKILL_DIR` at the broken-access-control skill. For the invoice cases, build two small `evidence.md` snapshots from the [course corpus](../../scripts/exercise-02/corpus/). Put `billing_routes.py` in the baseline and add `invoice_policy.py` in the variant. Label each excerpt with its artifact ID. Run the same scripted capture read for invoice detail and receipt in both configurations. Score each case's required artifact IDs from the reviewed case key against the lines actually returned. Record relevant artifacts read, required artifacts, and irrelevant artifacts read. Independently assess each route from the supplied source. The measured result is context coverage, and the scripted judgment remains separate from your assessment. Exercise 08's scripted-model tests also show how to supply a fixed model to its full workflow. Use this path if live runs produce invalid handoffs or provider latency consumes the build time.

**Stretch goals.** Review one operation in a vetted open-source checkout after establishing a baseline. Add one relevant source of context or use local MCP if it serves your objective. Account for missing files and unreviewed paths in the assessment. Open-source availability does not establish complete vulnerability ground truth.

## Track B — Dynamic Application Security Analysis

Choose an explicitly authorized course target or instructor-approved captures. Scope one endpoint, input, or behavior and record the permitted interaction and applicable role. Examples include identifying inputs, distinguishing a login redirect from a response from the intended route, and assessing whether an observed event belongs to the tested interaction. Keep collection application-controlled. Give the agent only the approved evidence needed to interpret the behavior.

**Minimum project.** Review one HTTP behavior using two independently reviewed observations or evidence cases, including one that is incomplete or irrelevant to the hypothesis. Use a reusable skill and one bounded DeepAgents task with a controlled evidence tool. Hand off the captured artifact and interaction metadata, check citations and record a decision per case, then compare one change in evidence selection, instructions, or validation. Stop after you have paired records, one regression check, an evidence-limited assessment, and a retrospective. HTTP-only and captured-evidence projects qualify.

**Optional starter.** Use [Exercise 09](../../scripts/exercise-09/INSTRUCTIONS.md) to capture the bundled loopback fixture's HTTP observation. The [dynamic starting point](DYNAMIC-START.md) gives the exact commands and a copyable bridge between the existing review stage, the XSS evidence-review skill, and a read-only evidence snapshot. Groups choose their evidence question, interpretation criteria, and measured change.

**Stretch goals.** Compare the HTTP evidence with a clearly labeled browser artifact or an instructor-approved capture that establishes route and session context. Existing Playwright and Chromium are optional for a live rendering of the bundled fixture. Skip added browser dependencies and retain the authorized target boundary.

## If your planned run stalls

- **Local inference unavailable or slow.** Switch at the first run checkpoint. Use the existing Exercise 08 [scripted-model test pattern](../../scripts/exercise-08/tests/test_agent_workflow.py) to run the bounded harness offline. Keep the scripted responses fixed where the experiment permits and measure one deterministic change in evidence availability or validation. Record whether the change affects the evidence accepted, a stage decision, or the failure status. Label model replies as scripted and live model behavior as unverified. The [Exercise 08 failure demo and Exercise 22 trace](COMPONENTS.md#offline-checks) are reference runs for understanding handoffs.
- **Browser, loopback, or external checkout unavailable.** Use the bundled HTTP and browser simulation for Track B or local fixture cases for Track A. Record artifact provenance and keep simulated results distinct from observations of a running application.
- **Invalid model output, optional integration unavailable, or time short.** Keep the failed attempt and the last valid handoff. Use the existing schema or a scripted reply to continue testing the deterministic boundary. Use a direct local tool and local JSON records. Complete the two-case minimum and one comparison before adding scope or running more repetitions.
