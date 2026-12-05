"""Collect a bounded HTTP observation from the bundled loopback course fixture."""

import argparse
import json
import re
import sys
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from time import monotonic
from uuid import uuid4

import httpx

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "exercise-01a")]

from course_evidence import DECISION_FORMAT, numbered, review
from baseline_eval import DEFAULT_MODEL, bedrock_invoker
from evaluation import Sample
from skill_files import load_skill

LAB_PATH = "/lesson/reflection"
MAX_BYTES = 4096
HTTP_SECONDS = 3
HYPOTHESIS = "The observed reflection leads to attacker-controlled JavaScript execution."


def interaction_path(marker):
    if re.fullmatch(r"course-[a-f0-9]{12}", marker) is None:
        raise ValueError("Invalid course marker")
    return f"{LAB_PATH}?marker={marker}"


def fixture_html(marker):
    interaction_path(marker)
    # The lesson page owns this script. The input is a validated alphanumeric identifier.
    return "\n".join((
        "<!doctype html><meta charset='utf-8'>",
        "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; "
        "script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'\">",
        "<title>Course reflection fixture</title>",
        f"<p id='marker'>{marker}</p>",
        "<script>alert(document.getElementById('marker').textContent)</script>",
    ))


@contextmanager
def local_fixture(marker):
    """Own both the loopback listener and the only permitted request."""
    path = interaction_path(marker)
    body = fixture_html(marker).encode()

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(HTTP_SECONDS)
            super().setup()

        def do_GET(self):
            if self.path != path:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield httpx.URL(f"http://127.0.0.1:{server.server_port}{path}")
        finally:
            server.shutdown()
            thread.join()


def collect_response(client, url, authorized, marker):
    """Stream the one authorized GET. A redirect remains an HTTP observation."""
    if (url != authorized or url.scheme != "http" or url.host != "127.0.0.1"
            or url.raw_path != interaction_path(marker).encode() or url.userinfo or url.fragment):
        raise ValueError("Target is outside the course fixture")
    result = {"request": str(url), "marker": marker, "observation_type": "http_response",
              "status": "unresolved", "http_status": None, "reflected": None, "body": None}
    deadline = monotonic() + HTTP_SECONDS
    try:
        with client.stream("GET", url, follow_redirects=False) as response:
            result["http_status"] = response.status_code
            if response.is_redirect:
                return {**result, "reason": "Redirect not followed"}
            if response.status_code != 200:
                return {**result, "reason": "Unexpected HTTP status"}
            if response.headers.get("content-encoding", "identity").lower() != "identity":
                return {**result, "reason": "Encoded response not inspected"}
            body = bytearray()
            for chunk in response.iter_raw():
                if monotonic() >= deadline:
                    return {**result, "reason": "HTTP deadline exceeded"}
                if len(body) + len(chunk) > MAX_BYTES:
                    return {**result, "reason": "Response exceeded the inspection limit"}
                body.extend(chunk)
            if monotonic() >= deadline:
                return {**result, "reason": "HTTP deadline exceeded"}
    except httpx.HTTPError as exc:
        return {**result, "status": "execution_failure", "reason": type(exc).__name__}
    text = body.decode("utf-8", errors="replace")
    return {**result, "status": "observed", "reflected": marker in text, "body": text}


def observe_http():
    marker = f"course-{uuid4().hex[:12]}"
    try:
        with local_fixture(marker) as authorized:
            with httpx.Client(timeout=HTTP_SECONDS, trust_env=False, follow_redirects=False) as client:
                return collect_response(client, authorized, authorized, marker)
    except OSError as exc:
        return {"observation_type": "http_response", "marker": marker, "status": "execution_failure",
                "reason": type(exc).__name__}


def interpret(report, model_id):
    skill = load_skill(HERE.parent / "exercise-01a/skills/xss-evidence-review")
    invoke = bedrock_invoker(model_id, skill.body + "\n" + DECISION_FORMAT)
    artifact = "observations.json"
    evidence = json.dumps(report, indent=2)
    sample = Sample(
        source_code=numbered(evidence),
        assumptions="The local lesson fixture contains a known first-party script and an inert marker. "
                    "Simulated records are teaching data. A correlated event shows only the observed behavior.",
        question=f"Assess candidate xss-hypothesis: {HYPOTHESIS} Cite evidence as {artifact}. "
                 "Distinguish this observation from proof of attacker-controlled execution.",
    )
    return {"model_id": model_id, **review(invoke, sample, "xss-hypothesis", {artifact: evidence})}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="store_true", help="Ask Bedrock to review the captured evidence")
    parser.add_argument("--model-id", default=DEFAULT_MODEL)
    args = parser.parse_args(argv)
    observation = observe_http()
    result = {"hypothesis": HYPOTHESIS, "http": observation}
    if args.model:
        result["model_interpretation"] = interpret(result, args.model_id)
    print(json.dumps(result, indent=2))
    return int(observation["status"] == "execution_failure")


if __name__ == "__main__":
    raise SystemExit(main())
