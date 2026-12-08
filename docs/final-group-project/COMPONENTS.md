# Reusable course components

Run commands from the repository root in the Python 3.12 course environment. Use fresh output filenames or directories when a runner saves a report.

| Project need | Where to start | Requirements and useful outputs |
| --- | --- | --- |
| Model invocation and baseline | [00a runner](../../scripts/exercise-00a/baseline_eval.py) and [dataset](../../scripts/exercise-00a/dataset.json) | `create_chat_model` and `chat_invoker`. The CLI accepts `--model`, `--runs`, and `--output`. Use the course setup for either CheaperInference or Ollama. |
| Prompt variants and saved results | [01 instructions](../../scripts/exercise-01/INSTRUCTIONS.md), [prompt variants](../../scripts/exercise-01/prompts/), and [comparison tool](../../scripts/exercise-01/compare_results.py) | Pass `--prompt` to 00a. Pass a baseline JSON followed by one or more compatible variant reports to the offline comparison tool. Compare matched cases and execution failures. |
| Agent Skill loading and references | [01a skill loader](../../scripts/exercise-01a/skill_files.py), [skill benchmark](../../scripts/exercise-01a/skill_eval.py), and [skill catalog](../../scripts/exercise-01a/SKILL_CATALOG.md) | Use `load_skill` to include the method in a stage prompt, as in 08, or inspect 01a's `skill` mode for DeepAgents discovery. The catalog links authorization, discovery, code review, XSS evidence, and Django and Express references. |
| Application profiling and context | [Manual methods](../../README.md#optional-final-group-lab-methods), [route inventory](../../scripts/exercise-01a/skills/application-discovery/scripts/list_routes.py), and [02 context comparison](../../scripts/exercise-02/INSTRUCTIONS.md) | Route inventory runs offline on selected source files. The 02 runner compares `snippet`, `relevant`, and `mixed` modes with `gemma4:e2b` via local Ollama. Use the [context case key](../../scripts/exercise-02/context_dataset.json) to score evidence selection. |
| Lexical and semantic retrieval | [04 instructions](../../scripts/exercise-04/INSTRUCTIONS.md) and [retrieval code](../../scripts/exercise-04/retrieval_eval.py) | `--lexical-only` runs offline. `--retrieval-only` compares lexical search and FAISS semantic search with local Ollama `embeddinggemma` embeddings and skips downstream analysis. Inspect retrieval coverage before interpreting analysis scores. |
| Controlled tool and MCP | [04a reader](../../scripts/exercise-04a/source_reader.py), [tool adapter](../../scripts/exercise-04a/source_tool.py), and [MCP walkthrough](../../scripts/exercise-04a/INSTRUCTIONS.md#4-discover-and-call-the-tool-with-mcp) | The direct reader enforces registered paths and size limits. The shipped MCP client starts the course server over stdio and exposes `read_fixture_source` with the same scope checks. The MCP exercise uses the already pinned SDK and its [audited dependencies](../../scripts/exercise-04a/MCP_DEPENDENCIES.md). No external server is needed. |
| DeepAgents and orchestration | [08 workflow](../../scripts/exercise-08/agent_workflow.py), [stage contracts](../../scripts/exercise-08/workflow_contracts.py), and [workflow instructions](../../scripts/exercise-08/INSTRUCTIONS.md) | Reuse the in-memory bounded stage, per-stage tool policy, and explicit handoffs. The full workflow uses LCEL. The benchmark uses `deepseek-v4.1-flash-1017` on CheaperInference or `qwen3.5:2b` in local Ollama. The [scripted-model tests](../../scripts/exercise-08/tests/test_agent_workflow.py) run the harness offline. |
| Hybrid static analysis | [06 implementation](../../scripts/exercise-06/sca_deterministic_few_shot.py) and [reviewed cases](../../scripts/exercise-06/fixtures/ground_truth.json) | `--discover-only` gives deterministic candidate locations. The full comparison uses local Ollama. Compare discovery completeness with end-to-end decisions. |
| Dynamic evidence | [09 instructions](../../scripts/exercise-09/INSTRUCTIONS.md) and [capstone starter](DYNAMIC-START.md) | HTTP uses the bundled loopback fixture. The browser command defaults to a simulation. `--live` needs existing Playwright and Chromium. `--model` enables a separate Ollama interpretation, with the tag selected by `--model-id`. |
| Composition analysis | [09a implementation](../../scripts/exercise-09a/composition_analysis.py) and [fictional case key](../../scripts/exercise-09a/fixtures/ground_truth.json) | The local range check runs offline. Optional `--model` assesses application exposure on the affected deployments with local Ollama. |
| Deterministic evaluation | [00a scoring](../../scripts/exercise-00a/evaluation.py), [08 workflow scoring](../../scripts/exercise-08/workflow_metrics.py), and [22 regression comparison](../../scripts/exercise-22/INSTRUCTIONS.md) | Reuse the evaluator matching your case and artifact shape. Compare Exercise 08 reports by native case and stage fields. Exercise 22 `compare` accepts compatible Exercise 00a-format reports. |
| LLM-as-a-Judge | [22 judge rubric and code](../../scripts/exercise-22/llm_judge_eval.py) and [reviewed calibration examples](../../scripts/exercise-22/fixtures/calibration.json) | `calibrate` uses scripted judgments by default. `calibrate --live` uses a local Ollama judge. Use independent reviews and inspect disagreements alongside deterministic results. |
| Execution observability | [08 mocked handoffs](../../scripts/exercise-08/failure_demo.py) and [22 trace review](../../scripts/exercise-22/trace_review.py) | Save local JSON records. Exercise 22 `trace --input` accepts the Exercise 08 mocked-handoff format. Optional `trace --langsmith-local` illustrates trace nesting without uploading. |
| Reporting | [Security-report skill](../../scripts/extras/exercise-23/skills/security-report/SKILL.md), [course report template](../../data/scr_template.md), and [capstone assessment template](TEMPLATES.md#security-assessment) | Adapt the finding structure to your evidence. Keep observed behavior and the interpretation of that behavior visible in each decision. |

## Offline checks

For a quick setup check, run the Exercise 22 comparison. It should report a scripted improvement from 2/6 to 5/6 successful-and-correct attempts and a failed regression gate.

```console
python scripts/exercise-22/run_eval.py compare
```

Select only the checks relevant to your project. The simulated browser command also works when the local environment cannot open a loopback listener.

```console
python scripts/exercise-01a/skill_eval.py validate-skills
python scripts/exercise-01a/skills/application-discovery/scripts/list_routes.py scripts/exercise-01a/skills/application-discovery/assets/example_routes.py
python scripts/exercise-04/retrieval_eval.py --lexical-only --output-dir scripts/exercise-00a/results/capstone-lexical
python scripts/exercise-04a/source_tool.py billing-routes --start-line 1 --end-line 3
python scripts/exercise-04a/fixture_mcp_client.py invoice-policy --start-line 1 --end-line 4
python scripts/exercise-06/sca_deterministic_few_shot.py --discover-only
python scripts/exercise-08/failure_demo.py --output scripts/exercise-00a/results/capstone-mocked-handoffs.json
python scripts/exercise-22/run_eval.py trace --input scripts/exercise-00a/results/capstone-mocked-handoffs.json
python scripts/exercise-09/agentic_dast_xss_playwright.py
python scripts/exercise-09a/composition_analysis.py
python scripts/exercise-22/run_eval.py calibrate --runs 2
```
