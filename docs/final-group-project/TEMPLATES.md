# Group project templates

Copy these sections into your group's working document. Use stable case and artifact IDs so another group can reproduce the comparison.

## Project plan

| Item | Your plan |
| --- | --- |
| Security objective | One question or behavior and why it matters |
| Application and scope | Version or fixture, authorized files or endpoints, roles, permitted interactions, and exclusions |
| Risk assessment | Asset, trust boundary, relevant control, plausible failure, and impact |
| Architecture | Stages with inputs, responsibilities, outputs, and stop conditions |
| Skill, context, and tool | Chosen methodology, allowed evidence, tool inputs and limits, and why each is needed |
| Bounded task and records | DeepAgents task, model and call limits, failure handling, saved artifact locations |

## Evaluation plan

Complete this before changing the workflow.

| Item | Your plan |
| --- | --- |
| Security task and application scope | What is under test and under which assumptions? |
| Expected behavior and ground truth | Which answers were independently established, by whom or from which evidence? What remains unknown? |
| Dataset | Case IDs, provenance, and which cases are reserved for regression or held-out assessment |
| Baseline configuration | Model and inference settings, prompt and skill versions, tools, stages, and repetitions |
| Evaluation criteria and metrics | Deterministic outcomes, denominators, and separate rubric anchors for evidence or reasoning |
| Anticipated failure modes | Missing context, invalid responses, unsupported citations, execution failures, or other task-specific failures |
| Intended change and experimental variables | What changes, what stays fixed, and what effect you expect |
| Acceptance criteria | Measurable threshold or case-level requirement and one regression check |
| Known limitations | Dataset size, unavailable evidence or services, and conclusions outside the evaluated scope |

For known cases, use relevant counts such as precision, recall, accuracy, retrieved evidence coverage, and failure rates. Report the numerator and denominator and leave undefined rates undefined. For unknown applications, record reviewed, supported, rejected, and unresolved findings alongside coverage indicators and execution behavior. Avoid precision or recall against unknown vulnerability ground truth. A lack of findings leaves unreviewed behavior unknown. Track latency, calls, and token usage when available. Rate evidence and reasoning independently from the correctness of a binary label.

## Security assessment

- **Application, scope, and objective** — Version or fixture, roles, authorized files or endpoints, and the security question.
- **Context and method** — Relevant application behavior, trust boundaries, controls, workflow, and evidence reviewed.
- **Findings or observations** — One row per distinct claim. Include contrary evidence where it affects the decision.

| ID and claim | Location or endpoint | Evidence and provenance | Controls and prerequisites | Potential impact | Assessment status | Remediation or next evidence |
| --- | --- | --- | --- | --- | --- | --- |
| | | Artifact ID and lines, or interaction ID and observation source | | | | |

- **Unresolved assumptions and limitations** — What is missing, why it matters, and which conclusion would require additional source or runtime evidence.

Use **candidate** for a hypothesis awaiting review, **statically supported** for a claim established by source under stated assumptions, **runtime observed** for behavior actually recorded, **rejected** for a claim contradicted by the evidence, and **unresolved** for insufficient evidence. A statically supported claim can stand on source evidence. Model confidence measures neither evidence quality nor exploitability. Mark replayed and simulated records by source.

## Engineering retrospective

| Item | Your result |
| --- | --- |
| Initial architecture and baseline | Stages, tools, model or scripted mode, and baseline results |
| Engineering change and updated results | What changed and the matched results with denominators |
| Important case-level differences | Improvements, regressions, new failures, and a regression check |
| Cost and latency | Time, calls, or token usage where available |
| Lessons from execution records | Earliest failing handoff, what the trace shows, and what remains unverified |
| Complexity and next steps | Whether the change justified its complexity, remaining limitations, and the next experiment |

## Group presentation and peer review

1. State the security question, scope, and risk.
2. Show the stages, skill, controlled tool, and safety boundary.
3. Explain your cases, ground truth, evaluation criteria, and one change.
4. Show baseline and updated results and one telling case.
5. Present the supported conclusions, failure modes, and limitations.
6. Explain the engineering trade-off and the next evidence you would collect.

| Peer review criterion | What to look for |
| --- | --- |
| Security methodology | Clearly scoped behavior, relevant controls, and reasonable prerequisites |
| Evaluation quality | Prespecified criteria, matched cases, separate deterministic and rubric judgments, and a regression check |
| Supporting evidence | Traceable citations or observations and decisions that follow from the evidence |
| Architecture | Each stage or capability serves the objective and justifies its cost |
| Security boundaries | Tool, target, data, and execution limits are observable and enforceable |
| Reproducibility | A peer can identify the configuration, rerun the check or replay, and find the same records |
| Limitations | Missing evidence, failure states, and unknown ground truth are reported explicitly |

Give one strength and one concrete improvement tied to a criterion. A negative result or a well-characterized failure can satisfy the project.
