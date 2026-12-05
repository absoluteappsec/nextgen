# Exercise 09 · HTTP and browser evidence for XSS review

**Short instructor demonstration · about 5 minutes.** Use Python 3.12 and the pinned course environment. Run commands from the repository root. Read the [XSS evidence-review skill](../exercise-01a/skills/xss-evidence-review/SKILL.md) before interpreting the output.

## Compare reflection and browser evidence

```console
python scripts/exercise-09/agentic_dast_xss.py
python scripts/exercise-09/agentic_dast_xss_playwright.py
```

1. In the first output, find the temporary loopback request, the test marker, the HTTP 200, and the returned HTML. Reflection establishes that the identifier appears in the response. The response also shows a first-party script that reads the DOM and displays the identifier. HTTP alone cannot show that the script ran.
2. The second command uses the bundled **simulated** comparison with its own request and marker. In `events`, find the unrelated welcome alert and the marker alert. Use `correlated_events` to check that the type, exact marker, and interaction all match. A live observation would establish that the page displayed the tested value in an alert. The trusted fixture script explicitly produces that behavior. The input is an inert identifier, so the event does not establish attacker-controlled execution.
3. Discuss what evidence would support the XSS hypothesis. A missing event, timeout, blocked redirect, or failed navigation leaves runtime verification unresolved. The report records failures and observations independently from the hypothesis. With course Bedrock access, add `--model` to either command to inspect a separate interpretation. Compare its citations and conclusion with the underlying observations.

Both model calls default to Nova 2 Lite (`us.amazon.nova-2-lite-v1:0`). Use the same model for both observations so the comparison varies the evidence. If the course account uses a supported EU source region, add `--model-id eu.amazon.nova-2-lite-v1:0` with `--model`. [Nova 2 Lite model card](https://docs.aws.amazon.com/bedrock/latest/userguide/model-card-amazon-nova-2-lite.html)

## Optional instructor run with Playwright

Use an existing compatible Playwright installation and Chromium runtime for your operating system. Neither is included in the pinned course requirements. The default simulated comparison and the HTTP command work without them. The live command prints an explanation if Playwright or Chromium is unavailable. A headed run also needs a graphical session.

```console
python scripts/exercise-09/agentic_dast_xss_playwright.py --live
python scripts/exercise-09/agentic_dast_xss_playwright.py --live --headed
```

The runner generates a fresh marker and owns both ends of one GET to an ephemeral IPv4 loopback port. The URL must match the exact fixture origin, path, and marker. The HTTP client ignores proxy settings and stops at redirects. It sets a three-second timeout for individual socket operations, checks an elapsed three-second budget after each chunk and at end of stream, rejects encoded bodies, and inspects at most 4 KiB. The browser renders only the exact expected fixture response on a fresh blank page. `document_url` reports that page separately from the HTTP interaction. The browser context is offline, blocks service workers, aborts routed requests, and uses fixture CSP to block resource loads and form submission. Browser launch and page loading each have a five-second timeout. Bedrock receives the evidence only when requested. The model has no tools, and its output cannot trigger requests or browser interactions.

## Optional extended evidence review · final group lab

Use the [review prompts](xss-prompts/) with instructor-supplied authorized lab artifacts. Compare response context against DOM behavior, identify unrelated browser events, and write one evidence-based decision with source references and prerequisites. For an authenticated route, record the required role and how the artifact establishes the session reached the intended page. A login redirect is evidence that the test did not reach that route. Keep any account or session material out of the report. Label the conclusion unresolved if the supplied evidence cannot connect execution to the authorized interaction.

<details>
<summary>Instructor notes</summary>

Spend two minutes on the HTTP artifact and two on the simulated browser comparison. Use the last minute to ask which event belongs to the interaction and what would establish attacker control. If using Playwright, run it before class to check Chromium is available. A live result should include an alert with the exact marker from the local fixture. Use the simulated record if it fails. For the optional extended review, give students one ambiguous event and ask them to explain what evidence is missing before they classify it.

For the optional model walkthrough, run one interpretation per artifact from the instructor account and share the decisions with the class.

In the sandbox comparison, both models got the same prompts and a 512-token output budget. Nova 2 Lite correctly rejected the caller-controlled JavaScript hypothesis for both artifacts. Nova Micro treated the marker as executable input. The shipped review also requires settled decisions to cite the fixture source. If a model reports XSS here, ask students to point to the exact line where the caller could change the script. The fixture permits the caller to change only the marker value.

</details>
