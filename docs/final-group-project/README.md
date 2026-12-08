# Final group project · Build an agentic vulnerability analysis workflow

## The task

Your group will build an AI workflow that analyzes a real open-source application and reports the vulnerabilities it finds, with evidence for each one. Choose one track:

- **Track A: SAST (static analysis).** Your workflow explores the application's source code to find vulnerabilities.
- **Track B: DAST (dynamic analysis).** Your workflow tests a running copy of the application and interprets how it responds.

You will not finish a complete security assessment of the whole application. Instead, pick a focus, such as broken access control or injection, and build a workflow that does that job well. Then measure how well it works and improve it.

## What you build

Every workflow combines four parts. Each part comes from a course exercise, so you can start from working code.

| Part | What it does | Start from |
| --- | --- | --- |
| **Prompts** | Tell each stage what to look for and what to hand to the next stage. | [Exercise 01 prompts](../../scripts/exercise-01/prompts/) and [Exercise 08 stage instructions](../../scripts/exercise-08/stage_instructions.json) |
| **Skills** | Package a review method in a `SKILL.md` file that the agent loads when it needs it. | [Exercise 01a skill catalog](../../scripts/exercise-01a/SKILL_CATALOG.md) and [Exercise 23 skills](../../scripts/extras/exercise-23/skills/) |
| **Tools** | Let the agent read code or send requests. Python, not the model, decides what each tool is allowed to do. | [Exercise 04a reader](../../scripts/exercise-04a/source_reader.py), [read-only source backend](../../scripts/exercise-08/sast_scope.py), and [Exercise 09 HTTP collector](../../scripts/exercise-09/agentic_dast_xss.py) |
| **Deep agents** | Run each stage as a DeepAgents task with limits on model calls, tool calls, and time. Python checks each stage's output before the next one starts. | [Exercise 08 workflow](../../scripts/exercise-08/agent_workflow.py) and [Exercise 23 DeepAgents demo](../../scripts/extras/exercise-23/deepagent_skills_demo.py) |

A typical workflow has three to five stages, for example **map → find → verify → report**. Each stage should have one clear job and a structured output that the next stage can check.

## Target applications

| Track | Application | How to get it |
| --- | --- | --- |
| SAST | [Vulnerable Task Manager (VTM)](https://github.com/redpointsec/vtm), a Django app | `git clone https://github.com/redpointsec/vtm.git scripts/exercise-08/repo` |
| DAST | [OWASP Juice Shop](https://github.com/juice-shop/juice-shop), a Node.js and Angular app | `docker run --rm -p 127.0.0.1:3000:3000 bkimminich/juice-shop` |

Both applications are intentionally vulnerable and safe to test on your own machine. Use only these targets or others your instructor approves.

## Steps

### 1. Set up

Work from the repository root in the [course environment](../../README.md#setup--check-install). Run the [offline checks](COMPONENTS.md#offline-checks) that match your track. Then get your target application running or cloned.

Save all project output under `scripts/exercise-00a/results/`. Git ignores that folder.

### 2. Choose a focus and plan your test

Fill in the [project plan](TEMPLATES.md#project-plan) and [evaluation plan](TEMPLATES.md#evaluation-plan) before you build.

- **Pick a vulnerability class.** For example: missing authorization checks, SQL injection, cross-site scripting, or insecure session handling.
- **Set the scope.** Name the parts of the app your workflow will cover, such as all Django views in VTM or the Juice Shop login and basket APIs.
- **Build a small answer key.** Find at least **three known vulnerabilities** in your scope and at least **one area that looks risky but is safe**. You can find them by hand, use the course exercises, or use Juice Shop's published challenge list. This key lets you measure whether your workflow finds real issues and avoids false alarms.

### 3. Build the workflow

Build your stages using the four parts above. Your workflow must:

- explore the application itself, not just files or responses you hand-picked,
- use at least one skill and at least one custom tool that you wrote or adapted,
- run at least one bounded DeepAgents stage,
- cite evidence for every finding: file and line numbers for SAST, or the request and response for DAST,
- save a record of every run, including each stage's output, tool calls, failures, and time.

Keep the first version simple. Get one working path from start to report before adding stages.

### 4. Run a baseline and investigate

Run your workflow against the target and save the record. Then check its work:

- Which items in your answer key did it find? Which did it miss?
- Which findings are false alarms? Read the cited code or response to decide.
- Where did the workflow go wrong first? Look at the tool results and each stage's handoff.

Record failures by type: a blocked tool request, invalid model output, missing evidence, or a timeout. Each type points to a different fix.

### 5. Improve one thing and measure

Change **one** part of your workflow, such as a prompt, a skill, a tool, or a verification stage. Keep the model, target, and answer key the same. Run again and compare the results finding by finding. Report what improved and what got worse.

### 6. Report and present

Write a [security assessment](TEMPLATES.md#security-assessment) of your findings and an [engineering retrospective](TEMPLATES.md#engineering-retrospective). Then present your workflow and results using the [presentation outline](TEMPLATES.md#group-presentation-and-peer-review).

Label each finding:

- **supported**: the evidence shows the vulnerability exists.
- **rejected**: the evidence shows it does not.
- **unresolved**: there is not enough evidence to decide.

## Track A · SAST workflow

Your workflow reads VTM's source code and finds vulnerabilities in your chosen class. A strong SAST workflow usually has these stages:

1. **Map.** List the routes, views, and models, and the controls that protect them. The [route inventory script](../../scripts/exercise-01a/skills/application-discovery/scripts/list_routes.py) and the [application-discovery skill](../../scripts/exercise-01a/skills/application-discovery/SKILL.md) help here.
2. **Find.** Review each route in scope and list candidate vulnerabilities with file and line citations.
3. **Verify.** Re-read the code for each candidate and decide whether it is supported, rejected, or unresolved.
4. **Report.** Write each supported finding with its location, impact, and fix. Use the [security-report skill](../../scripts/extras/exercise-23/skills/security-report/SKILL.md).

**Starting code:**

- [Exercise 08](../../scripts/exercise-08/INSTRUCTIONS.md) has a working context → analysis → validation workflow. It can already review up to four VTM files:

  ```console
  python scripts/exercise-08/deepagent_sast_demo.py --vtm-dir scripts/exercise-08/repo/taskManager --vtm-file taskManager_urls.py --vtm-file models.py --output scripts/exercise-00a/results/capstone-vtm-baseline.json
  ```

- [`sast_scope.py`](../../scripts/exercise-08/sast_scope.py) gives a DeepAgents agent read-only access to a whole repository plus a skills folder, with `ls`, `read_file`, `glob`, and `grep` tools. Use it when your agent needs to explore beyond a few files.
- [Exercise 23](../../scripts/extras/exercise-23/INSTRUCTIONS.md) runs a DeepAgents review of VTM with the Django security and OWASP Top 10 skills.
- The [Django authorization reference](../../scripts/exercise-08/DJANGO_AUTHORIZATION_REFERENCE.md) shows what correct ownership checks look like.

## Track B · DAST workflow

Your workflow sends requests to a local Juice Shop, collects evidence, and decides what the evidence shows. A strong DAST workflow usually has these stages:

1. **Map.** Find the pages, API endpoints, and inputs in scope. Juice Shop's JavaScript bundle and its `/api` and `/rest` routes are good places to start.
2. **Plan.** For each input, choose the tests that match your vulnerability class.
3. **Test.** Send requests through your HTTP tool and save each request and response.
4. **Verify.** Check each response for clear evidence, and repeat a test when the result is unclear.
5. **Report.** Write each supported finding with the request, the response evidence, the impact, and a fix.

**Starting code:**

- [Exercise 09](../../scripts/exercise-09/INSTRUCTIONS.md) collects HTTP and browser evidence and keeps it tied to the request that produced it. Adapt its collector into a tool that only accepts `http://127.0.0.1:3000` URLs.
- The [dynamic starter](DYNAMIC-START.md) shows how to feed captured evidence to a bounded review stage with the [XSS evidence-review skill](../../scripts/exercise-01a/skills/xss-evidence-review/SKILL.md).
- [Exercise 04a](../../scripts/exercise-04a/INSTRUCTIONS.md) shows how to wrap a capability as a tool with strict limits, and optionally expose it over MCP.

Your HTTP tool must enforce these limits in Python:

- Allow only the local target host and port.
- Cap the number of requests per stage and per run.
- Block destructive actions that are out of scope, such as deleting other users' data.
- Never use [`fetch_url_tool.py`](../../scripts/exercise-08/fetch_url_tool.py). It is intentionally vulnerable to SSRF.

## Models

Hosted runs use `deepseek-v4.1-flash-1017`. If it is slow or unavailable, use `qwen3-235b-a22b-2507` or `mercury-3`. Local Ollama runs use `qwen3.5:2b`. Use **one model for every run you compare**. If you switch models, rerun your baseline.

## Minimum project

If time is short, a complete minimum project has:

- one vulnerability class and a small scope,
- an answer key with at least three known vulnerabilities and one safe area,
- a working workflow with at least one skill, one custom tool, and one bounded DeepAgents stage,
- a baseline run, one improvement, and a finding-by-finding comparison,
- a security assessment and a retrospective.

A failed run that you explain well still counts as a result.

## Rules

- Test only the approved targets, running on your own machine.
- Keep passwords, API keys, cookies, and session tokens out of prompts, reports, and Git.
- Let Python enforce every limit. Do not rely on the prompt to keep the agent in scope.
- Do not claim a vulnerability without evidence. A model's confidence is not evidence.

## If you get stuck

- **The model is slow or returns bad output.** Switch to a fallback model and rerun your baseline. Keep the failed record, because it is a result.
- **Your workflow runs out of time or calls.** Narrow the scope to fewer routes or endpoints before raising the limits.
- **The target will not run.** For SAST, review the cloned source directly. For DAST, ask your instructor for saved captures, and label your results **recorded**.
- **Too many false alarms.** Add or strengthen a verify stage that re-reads the code or repeats the request.

## Stretch goals

- Cover a second vulnerability class with a second skill.
- Combine tracks: use SAST findings to choose which endpoints to test with DAST.
- Run your workflow on a second open-source application with your instructor's approval. Without an answer key, report what you reviewed and leave the rest unknown.

See the [component catalog](COMPONENTS.md) for more reusable code.
