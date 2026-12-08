"""Compare HTTP evidence with simulated or optional Playwright observations."""

import argparse
import json

from agentic_dast_xss import DEFAULT_MODEL, chat_model_id, HERE, HYPOTHESIS, fixture_html, interpret, observe_http

BROWSER_MS = 5000


def correlate(interaction, events):
    """Require the marker and the interaction associated with the browser page."""
    return [
        event for event in events
        if event["type"] == "alert" and event["message"] == interaction["marker"]
        and event["interaction"] == interaction["request"]
    ]


def browser_observation(http, start_browser, browser_error, headed=False):
    result = {"source": "playwright", "status": "unresolved", "events": [], "correlated_events": [],
              "render_mode": "captured_http_body", "document_url": None}
    if http["status"] != "observed" or http["body"] != fixture_html(http["marker"]):
        return {**result, "reason": "Expected local fixture response is unavailable"}
    events = result["events"]
    try:
        with start_browser() as playwright:
            browser = playwright.chromium.launch(headless=not headed, timeout=BROWSER_MS)
            try:
                context = browser.new_context(offline=True, service_workers="block")
                context.route("**/*", lambda route: route.abort())
                page = context.new_page()
                result["document_url"] = page.url

                def on_dialog(dialog):
                    if len(events) < 8:
                        events.append({"type": dialog.type, "message": dialog.message[:256],
                                       "interaction": http["request"], "document_url": page.url})
                    dialog.dismiss()

                page.on("dialog", on_dialog)
                # Render only the exact locally generated HTML on the fresh about:blank page.
                page.set_content(http["body"], wait_until="load", timeout=BROWSER_MS)
            finally:
                browser.close()
    except (browser_error, OSError) as exc:
        return {**result, "status": "execution_failure", "reason": type(exc).__name__,
                "detail": "Chromium launch or rendering failed. Check the optional runtime or use the simulated record."}
    result["correlated_events"] = correlate(http, events)
    if result["correlated_events"]:
        result["status"] = "runtime_observed"
    return result


def observe_browser(http, headed=False):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        return {"source": "playwright", "status": "unavailable", "events": [], "correlated_events": [],
                "detail": "Playwright is optional. Rerun without --live for the simulated record."}
    return browser_observation(http, sync_playwright, Error, headed)


def simulated_comparison():
    record = json.loads((HERE / "simulated_observations.json").read_text(encoding="utf-8"))
    record["browser"]["correlated_events"] = correlate(record["http"], record["browser"]["events"])
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Observe the local fixture with existing Chromium")
    parser.add_argument("--headed", action="store_true", help="Show the browser window in live mode")
    parser.add_argument("--model", action="store_true", help="Ask the configured model to review the evidence")
    parser.add_argument("--model-id", default=chat_model_id(DEFAULT_MODEL))
    args = parser.parse_args(argv)
    if args.headed and not args.live:
        parser.error("--headed requires --live")
    if args.live:
        http = observe_http()
        evidence = {"http": http, "browser": observe_browser(http, args.headed)}
    else:
        evidence = simulated_comparison()
    result = {"hypothesis": HYPOTHESIS, **evidence}
    if args.model:
        result["model_interpretation"] = interpret(result, args.model_id)
    print(json.dumps(result, indent=2))
    return int(args.live and (
        evidence["http"]["status"] == "execution_failure"
        or evidence["browser"]["status"] in {"unavailable", "execution_failure"}
    ))


if __name__ == "__main__":
    raise SystemExit(main())
