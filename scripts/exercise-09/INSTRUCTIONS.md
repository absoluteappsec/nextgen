# Exercise 09 · Compare HTTP and browser evidence

**Five-minute instructor demo.** Use the bundled fixture to distinguish reflected text from evidence of script execution.

## 1. Compare the two reports

From the repository root, run:

```console
python scripts/exercise-09/agentic_dast_xss.py
python scripts/exercise-09/agentic_dast_xss_playwright.py
```

1. In the HTTP report, find the status, marker, and returned HTML. The marker appears in the response. The HTML also contains a fixed script that reads and displays it.
2. In the simulated browser report, compare `events` with `correlated_events`. Which event matches the exact marker and interaction?
3. State what each report establishes. The simulation illustrates event matching. The fixture lets the caller choose the marker text, while the fixture controls the script.

## Optional instructor checks

With [CheaperInference configured](../../README.md#cheaperinference-classroom-setup), add `--model` to either command to get a separate `glm-5.3-flash` interpretation. Compare its citations with the fixture source. To observe a real browser event, use an existing Playwright and Chromium installation.

```console
python scripts/exercise-09/agentic_dast_xss_playwright.py --live
```

The live browser renders the bundled loopback fixture response in an offline context. Use the simulated report if Chromium is unavailable. For the final group lab, use the [review prompts](xss-prompts/) with instructor-approved captures and record any evidence gaps.

<details>
<summary>Instructor notes</summary>

Spend two minutes on each report and one minute discussing who controls the script. In a live run, look for an alert with the exact marker. For the optional model comparison, send one request per report and check the model's conclusion against the fixed script.

</details>
