# Instructor notes · Final group project

Use the updated presentation for sequence and project expectations, especially slides 5 and 107–111. Use the classroom checkout for commands and capabilities. Keep the second half of Day 2 for student work, group presentations, and peer review.

## Preflight checklist

### Verified offline functionality

- [ ] Verify Python 3.12 and the course's pinned environment on the classroom platform. Run the [offline commands](COMPONENTS.md#offline-checks) for the activities you will use. The revision was checked on macOS ARM64. The test suite used the [course's OpenMP workaround](../../README.md#errors).
- [ ] Rehearse the Track A starter with `failure_demo.py` and Exercise 22's trace. Expect an incomplete context stage to stop, an unread citation to fail provenance checks, and the independent reread to record a rejected candidate. These are scripted reference cases. Run the Exercise 08 scripted-model tests to exercise the actual agent harness.
- [ ] Rehearse the Track B starter from [the copyable bridge](DYNAMIC-START.md). Check the simulated browser record for the exact correlated event. With a scripted model, verify a permitted read, an out-of-scope rejection, and a missing artifact with an unresolved decision. Read the cited lines before accepting a conclusion.
- [ ] If demonstrating MCP, run the Exercise 04a stdio example. Expect discovery of `read_fixture_source` and a limited read. It was verified with the pinned SDK and local fixture server.

### Required live functionality for the live paths

- [ ] For any live model run, verify that the course AWS profile or credentials, source region, and permissions allow the chosen Bedrock inference profile. Use the existing dotenv conventions and ensure example runs and handoffs contain no credentials. Use saved or scripted evidence if access fails. The minimum project can be completed offline.
- [ ] From the repository root, run `python scripts/exercise-00/chatbot.py` on the classroom Python 3.12 environment. Ask one question and wait for a streamed answer. If students use a different AWS identity, repeat the check with one student account. Follow the [lab setup instructions](../../scripts/exercise-00/INSTRUCTIONS.md).
- [ ] For live Track B HTTP collection, run `python scripts/exercise-09/agentic_dast_xss.py` on the classroom image. It should open its own loopback listener, return one HTTP 200, and report the inert marker in the response. The loopback example was verified during preparation of this guide. Use the simulated HTTP artifact if the classroom environment blocks the listener.

### Optional live functionality

- [ ] Test existing Playwright and Chromium with Exercise 09's `--live` only if using that walkthrough. The browser renders the captured fixture response in an offline context. Retain the bundled simulation if the runtime is unavailable.
- [ ] If showing live retrieval or judging, verify Titan embedding or judge access separately. Plan a saved comparison for either. For an optional VTM walkthrough, prepare a vetted checkout before class and select the files permitted by Exercise 08.

### Known unverified integrations

- [ ] This guide's live checks used Bedrock and the bundled HTTP fixture. Titan embeddings, the live judge, Playwright, and hosted tracing require separate checks in the classroom environment. Playwright was absent from the course environment used for this verification. The stock Exercise 09 command has a separate tool-free interpreter from the capstone bridge.

### Live starter reference results

- **Dynamic.** One Nova Micro run per case and configuration returned four valid decisions. Both configurations supported the claim when the capture included the reflected marker in the response body and left it unresolved when the response body was unavailable. The instruction variant asked for the response body line and cited a narrower range on the complete case. It did not change the verdicts. Keep the independent evidence review when discussing citation quality.
- **Static.** The default Nova Micro profile completed one of two cases in each configuration. The detail case retained an incorrect finding even though the relevant policy was available. The receipt case stopped on invalid context output. Tightening the validation instruction did not improve either result in this run. Nova 2 Lite also failed to complete either case in either configuration in a separate check. Ask which stage each failure implicates. For a predictable minimum project, use the guide's offline context experiment. It exercised the bounded stage with fixed scripted replies. Adding the policy raised relevant artifact coverage from 2/3 to 3/3 across two cases and added one irrelevant artifact for the receipt case.
- **Exercise 06 alternative fixtures.** The live Nova 2 Lite comparison returned valid decisions on all seven model calls. Discovery found three of four annotated query sites. Direct review found two of two labeled vulnerabilities and candidate-guided review found one of two. Both reported one false positive. Use this for a live comparison of discovery coverage and end-to-end recall. Groups using these fixtures still need their bounded DeepAgents task.
- **Optional Exercise 10 supplement.** The live response-contract test reached Bedrock and rejected a response that included prose and fenced JSON. Use its offline contract test if you need a predictable demonstration of strict parsing.

### Available fallback workflows

- [ ] Prepare sanitized saved records and label each `recorded`, `scripted`, or `simulated` as appropriate. Use Exercise 08 mocked handoffs and a scripted agent with an actual deterministic context or provenance check for Track A. For Track B use the Exercise 09 simulation and a scripted agent with an actual deterministic evidence check. Keep the same cases across the comparison and record which behaviors were verified offline.
- [ ] If a repository cannot be reached, return to the course corpus. If model output fails validation, retain the error and the last valid artifact. If an optional integration or browser is unavailable, use the direct tool and existing local artifacts. Groups can earn full credit through the [minimum project](README.md) under these conditions.

## Classroom handoff and pacing

Verify against the GitHub `main` commit containing the finished guide. Put its full SHA and the checkout command in the instructor handoff. If verification happens before merge, record the tested base SHA and the working-tree verification, then replace the handoff with the release SHA after merge.

```console
git switch --detach <full-classroom-commit-sha>
```

Allow about 15 minutes for groups to choose an objective, minimal case set, and evaluation plan. Check the plan before implementation changes. About 25 minutes into the build, have each group show a usable handoff or switch to the relevant fallback. Ask where a wrong conclusion first became visible, what evidence supports the decision, and which change the evaluation actually tested. Protect the final block for presentations and peer feedback. Allow about five minutes to present and two minutes for feedback, with parallel reviews if needed.

Have one person per group run the live comparison. For 30–40 students in groups of four or five, expect roughly 6–10 concurrent groups if everyone starts together. At the Exercise 08 cap of three model calls per stage, two cases and two configurations can use up to 36 model calls per group for one repetition. The optional single-stage dynamic bridge caps the same comparison at 12 calls. More repetitions multiply those counts. Start with one repetition and review latency and available token records before expanding. Keep the existing exercise profile, verify its availability, and avoid assuming a fixed cost from the call ceiling.

## Presentation and repository cross-check

| Slides | Classroom treatment |
| --- | --- |
| 23–24 | Verify Python 3.12 before setup and use the actual baseline runner options to repeat and save results. The setup chatbot needs the course FAISS index and Bedrock model and embedding access. Offer an offline check. |
| 44–46, 53, 59 | The references and route script shown are illustrative. Link the Django and Express references and `list_routes.py`. The dynamic skill reviews evidence. Context `mixed` adds distractors to relevant context. Exercise 04 uses a local corpus of eight small artifacts and needs Titan for semantic retrieval. |
| 67–81 | The slides describe MCP transports and integrations generally. The course ships a working local stdio client and server. The benchmark and Exercise 08 use the reader directly. The default 08 cases come from the fictional billing fixtures. A vetted VTM checkout is optional and has unknown vulnerability ground truth. |
| 87–92, 108–109 | Exercise 09 collects a fixed loopback response and includes simulated browser evidence and optional live rendering. Its optional model reviewer has no tools. The capstone's bounded evidence-review task is a student adaptation. Exercise 09a covers a fictional advisory and local deployment excerpts. Keep both activities as short demonstrations before the protected lab. |
| 103–105 | Exercise 08 stops on a failed required stage. Exercise 22 uses offline scripted examples in its primary activity. Live benchmarking and judges are optional. Keep native 08 case and stage records separate from the compatible Exercise 00a-format comparison inputs. |
