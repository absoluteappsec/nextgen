import sys
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agentic_dast_xss import MAX_BYTES, collect_response, fixture_html, interaction_path, interpret, main as http_main
from agentic_dast_xss_playwright import browser_observation, correlate, main as browser_main, observe_browser, simulated_comparison
from evaluation import ModelResponse

MARKER = "course-1a2b3c4d5e6f"
URL = httpx.URL("http://127.0.0.1:12345" + interaction_path(MARKER))
OBSERVED = {"status": "observed", "marker": MARKER, "request": str(URL), "body": fixture_html(MARKER)}


class ByteStream(httpx.SyncByteStream):
    def __init__(self, body):
        self.body = body

    def __iter__(self):
        yield self.body


class DynamicEvidenceTests(unittest.TestCase):
    def test_model_review_is_skipped_when_http_evidence_is_unavailable(self):
        with patch("agentic_dast_xss.bedrock_invoker") as invoke:
            review = interpret({"http": {"status": "execution_failure"}}, "test-model")
        invoke.assert_not_called()
        self.assertEqual(review["status"], "not_run")
        self.assertIsNone(review["decision"])

    def test_settled_model_verdict_requires_fixture_source(self):
        with patch("agentic_dast_xss.bedrock_invoker") as factory:
            invoke = factory.return_value
            invoke.return_value = ModelResponse(
                '{"candidate_id":"xss-hypothesis","outcome":"rejected","explanation":"Fixture policy",'
                '"evidence":[{"artifact":"observations.json","start_line":1,"end_line":1}],'
                '"unresolved_assumptions":[]}'
            )
            result = interpret({"http": OBSERVED}, "test-model")
        self.assertEqual(result["status"], "invalid_output")
        sample = invoke.call_args.args[0]
        self.assertIn("re.fullmatch", sample.context)
        self.assertIn("textContent", sample.context)

    def test_http_and_browser_reviews_use_the_same_default_model(self):
        with patch("agentic_dast_xss.observe_http", return_value=OBSERVED), redirect_stdout(StringIO()):
            for main, module in ((http_main, "agentic_dast_xss"),
                                 (browser_main, "agentic_dast_xss_playwright")):
                with self.subTest(module=module), patch(f"{module}.interpret", return_value={}) as review:
                    self.assertEqual(main(["--model"]), 0)
                    self.assertEqual(review.call_args.args[1], "us.amazon.nova-2-lite-v1:0")

    def test_disallowed_urls_are_rejected_before_network(self):
        urls = [
            URL.copy_with(host="example.invalid"), URL.copy_with(port=12346),
            URL.copy_with(path="/other"), URL.copy_with(fragment="other"),
            URL.copy_with(username="user"),
        ]
        with httpx.Client(transport=httpx.MockTransport(lambda _: self.fail("Unexpected network call"))) as client:
            for url in urls:
                with self.subTest(url=url), self.assertRaises(ValueError):
                    collect_response(client, url, URL, MARKER)
        with self.assertRaises(ValueError):
            interaction_path("<invalid>")

    def collect(self, handler):
        with httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
            return collect_response(client, URL, URL, MARKER)

    def test_reflection_and_redirect_have_distinct_results(self):
        result = self.collect(lambda _: httpx.Response(200, stream=ByteStream(MARKER.encode())))
        self.assertTrue(result["reflected"])
        self.assertEqual(result["observation_type"], "http_response")

        def redirect(request):
            self.assertEqual(request.url, URL)
            return httpx.Response(302, headers={"Location": "http://example.invalid/elsewhere"})

        result = self.collect(redirect)
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["reason"], "Redirect not followed")

    def test_oversized_and_failed_requests(self):
        result = self.collect(lambda _: httpx.Response(200, stream=ByteStream(b"a" * (MAX_BYTES + 1))))
        self.assertIn("inspection limit", result["reason"])
        self.assertIsNone(result["body"])

        def timeout(_):
            raise httpx.ReadTimeout("mock")

        self.assertEqual(self.collect(timeout)["status"], "execution_failure")

    def test_response_must_finish_before_deadline(self):
        with patch("agentic_dast_xss.monotonic", side_effect=[0, 1, 4]):
            result = self.collect(lambda _: httpx.Response(200, stream=ByteStream(b"one chunk")))
        self.assertEqual(result["reason"], "HTTP deadline exceeded")
        self.assertEqual(result["status"], "unresolved")

    def test_dialog_requires_marker_interaction_and_expected_type(self):
        event = {"type": "alert", "message": MARKER, "interaction": str(URL)}
        self.assertEqual(correlate(OBSERVED, [
            {**event, "message": "welcome"}, {**event, "type": "prompt"},
            {**event, "interaction": str(URL) + "other"}, event,
        ]), [event])
        self.assertEqual(simulated_comparison()["browser"]["source"], "simulated")

    def test_browser_passive_observation_and_failure(self):
        start = MagicMock()
        chromium = start.return_value.__enter__.return_value.chromium
        context = chromium.launch.return_value.new_context
        page = context.return_value.new_page.return_value
        page.url = "about:blank"
        dialog = MagicMock(type="alert", message=MARKER)
        page.set_content.side_effect = lambda *args, **kwargs: page.on.call_args.args[1](dialog)
        actual = browser_observation(OBSERVED, start, TimeoutError)
        self.assertEqual(actual["status"], "runtime_observed")
        self.assertEqual(actual["correlated_events"][0]["message"], MARKER)
        self.assertEqual(actual["correlated_events"][0]["document_url"], "about:blank")
        context.assert_called_once_with(offline=True, service_workers="block")
        pattern, on_route = context.return_value.route.call_args.args
        self.assertEqual(pattern, "**/*")
        route = MagicMock()
        on_route(route)
        route.abort.assert_called_once_with()
        page.goto.assert_not_called()
        dialog.dismiss.assert_called_once()
        page.set_content.side_effect = None
        self.assertEqual(browser_observation(OBSERVED, start, TimeoutError)["status"], "unresolved")
        page.set_content.side_effect = TimeoutError("navigation")
        self.assertEqual(browser_observation(OBSERVED, start, TimeoutError)["status"], "execution_failure")
        start.reset_mock()
        self.assertEqual(browser_observation({**OBSERVED, "body": "other"}, start, TimeoutError)["status"], "unresolved")
        start.assert_not_called()

    def test_missing_optional_browser(self):
        with patch.dict(sys.modules, {"playwright.sync_api": None}):
            self.assertEqual(observe_browser(OBSERVED)["status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
