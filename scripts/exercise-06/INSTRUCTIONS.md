# Exercise 06 · Hybrid Source Code Analysis

**Primary student exercise · 15–20 minutes plus provider latency.** From the repository root, use Python 3.12 and the pinned environment from the [course setup](../../README.md). Discovery and tests run offline. The comparison uses the course AWS credentials, region, and dotenv setup. It defaults to the US Nova 2 Lite inference profile, `us.amazon.nova-2-lite-v1:0`.

## 1. Inspect the candidate inventory · 4 minutes

```console
python scripts/exercise-06/sca_deterministic_few_shot.py --discover-only
```

Open the four Python files and [ground truth](fixtures/ground_truth.json). Read the shared assumptions about routes, input, and the SQLite cursor. In the JSON, find the snippet, operation, reason, source file, and inclusive lines. Compare `case_a` and `case_b`. Which line shows whether the caller's value changes SQL syntax? In `case_c`, identify the server-controlled mapping and the early return.

The standard-library AST rule reuses the name-spelling helper from Exercise 01a. It discovers direct calls spelled `cursor.execute(...)` anywhere in a parsed Python file, including multiline calls. It can match a non-database object named `cursor`. It misses different receivers, aliases, wrappers, dynamic dispatch, and other interfaces such as ORM calls and `executemany`. It neither imports nor executes source. The report should show **3/4** query sites discovered. Trace `case_d` manually to understand what the rule missed.

## 2. Compare two model workflows · 6 minutes

```console
python scripts/exercise-06/sca_deterministic_few_shot.py
```

For a course account in a supported EU source region, pass the EU profile to both strategies with:

```console
python scripts/exercise-06/sca_deterministic_few_shot.py --model-id eu.amazon.nova-2-lite-v1:0
```

Check the profile against the account's configured source region. Existing accounts with access to the legacy Qwen3 Coder model can use `--model-id qwen.qwen3-coder-30b-a3b-v1:0` for a separate comparison. [Nova 2 Lite model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-2-lite.html) · [Bedrock model lifecycle](https://docs.aws.amazon.com/en_en/bedrock/latest/userguide/model-lifecycle-legacy.html)

**Direct** reviews each complete, small source file. **Hybrid** reviews a candidate with its snippet and complete file context, and skips a file without a candidate. Both use the same assumptions, model, methodology, and two Django parameter-binding examples outside the benchmark. The discovery rule gives a repeatable inventory for its chosen pattern. The model can reason about binding, validation, reachability, and missing context. Driver and query semantics matter even when a project uses an ORM.

Read the rows for the two vulnerable cases. Compare the model's decision against the annotated call, input, and query construction. **Supported** means the source supports SQL injection under the fixture assumptions. **Rejected** requires evidence against the hypothesis. **Unresolved** records missing evidence or a prerequisite. A valid line reference establishes provenance. Read the cited code to decide whether it supports the claim. Static evidence can establish a flaw without executing the code.

## 3. Explain the measurements · 5–10 minutes

- `candidate_completeness` checks the annotated **query sites**, including safe queries and the vulnerable alias. Within this small dataset the hybrid runs at most three model calls, while direct runs four.
- `precision` divides correctly reported vulnerable cases by all cases reported as vulnerable. `recall_on_classified_cases` considers cases with a settled classification. `end_to_end_recall` divides detected vulnerabilities by **all** labeled vulnerable cases. Missed candidates, unresolved decisions, invalid outputs, and failed calls can all lower end-to-end recall. A zero denominator is shown as `null`.
- Compare `missed_vulnerabilities`, `incorrect_findings`, per-case evidence references, time, and token usage if provided. The label metrics score the case decision. `end_to_end_recall_with_operation_citation` also requires a reference to the annotated query line, with the same denominator. Read those citations to judge the reasoning. The report includes the fixture fingerprint, effective prompt, and model settings.
- The dataset has four synthetic snippets with one query per file and explicit assumptions. Use it to diagnose workflow and evidence. Generalizing measured performance to real applications would require more representative labeled cases, repeated runs, and review of other database interfaces.

If Bedrock is delayed, complete step 1 and run the offline scoring test. Its scripted decisions demonstrate how apparently perfect recall on classified hybrid cases can coexist with **1/2** end-to-end recall.

```console
python -m unittest discover -s scripts/exercise-06/tests -v
```

## Optional extended review · VTM

Use a trusted local checkout of Vulnerable Task Manager, such as the Exercise 08 checkout. Inspect one explicitly selected Python file. The hybrid run reviews at most four discovered calls and reports any remaining candidate count. A direct run can review a file even when the rule finds zero calls. Both are unscored and have incomplete repository context. The entry point accepts regular Python files up to 64 KiB. Check the selected source for sensitive material before sending it to Bedrock.

```console
python scripts/exercise-06/sca_deterministic_few_shot.py --source scripts/exercise-08/repo/taskManager/models.py --discover-only
python scripts/exercise-06/sca_deterministic_few_shot.py --source scripts/exercise-08/repo/taskManager/models.py --source-mode direct
```

<details>
<summary>Instructor notes</summary>

Use about 4 minutes for discovery, 6 for the model comparison, and 5–10 for discussion. Start the Bedrock comparison while students read the fixtures. The deterministic reference is 3/4 query sites and a hybrid ceiling of 1/2 end-to-end vulnerability recall. Provider outputs may vary. Ask students to explain the difference between a justified static finding, a plausible but unverified candidate, and a failed analysis run. Contrast true binding with the fixed column allowlist, then ask where an alias-aware rule would need additional evidence. Use the offline scoring test if provider access is delayed.

Before class, run the comparison with the students' AWS profile and check response validity and timing. A full comparison makes seven requests per student, or 196 requests for 28 students. If the account throttles concurrent calls, have students start discovery together and launch the model comparison in smaller groups.

In a sandbox Bedrock run, Nova 2 Lite found both vulnerable cases in direct review and one in hybrid review. Both modes incorrectly reported the fixed column mapping as vulnerable. Ask students to trace the request value through that mapping and decide whether the cited lines support the model's claim.

</details>
