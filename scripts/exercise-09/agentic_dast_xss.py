"""Collect a bounded HTTP observation from the bundled loopback course fixture."""

import argparse
import json
import re
import sys
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from inspect import getsource
from pathlib import Path
from threading import Thread
from time import monotonic
from uuid import uuid4

import httpx

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "exercise-01a")]

from course_evidence import DECISION_FORMAT, Decision, artifact_lines, numbered, review
from baseline_eval import DEFAULT_MODEL, chat_model_id, chat_provider, chat_invoker
from evaluation import Sample
from skill_files import load_skill

LAB_PATH = "/lesson/reflection"
MAX_BYTES = 4096
HTTP_SECONDS = 3
HYPOTHESIS = "The caller can control which JavaScript instructions the lesson fixture executes."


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
    if report["http"]["status"] != "observed":
        return {"model_id": model_id, "status": "not_run", "decision": None,
                "reason": "HTTP evidence was unavailable. The hypothesis remains unresolved."}
    skill = load_skill(HERE.parent / "exercise-01a/skills/xss-evidence-review")
    interpretation = """Assess who controls the JavaScript instructions, not the value shown in an alert.
Supported requires evidence that the caller supplies executable instructions.
Reject the hypothesis if the fixture constrains input to a marker and a fixed first-party
script reads and displays it as text. Use unresolved if that distinction is unclear.
An HTTP body shows source text. Only a live browser observation records execution.
A simulated event illustrates correlation and is not runtime evidence.
"""
    artifact = "observations.json"
    evidence = json.dumps(report, indent=2)
    fixture_id = "fixture-source.py"
    fixture_source = "\n\n".join(getsource(function).strip() for function in (interaction_path, fixture_html))
    artifacts = {artifact: evidence, fixture_id: fixture_source}
    schema = Decision.model_json_schema()
    reference = schema["$defs"]["SourceRef"]
    schema["properties"]["evidence"]["items"] = {"anyOf": [
        {**reference, "properties": {
            "artifact": {"const": name},
            **{key: {"type": "integer", "minimum": 1, "maximum": len(artifact_lines(text))}
               for key in ("start_line", "end_line")},
        }}
        for name, text in artifacts.items()
    ]}
    invoke = chat_invoker(model_id, skill.body + "\n" + interpretation + DECISION_FORMAT, format=schema)
    sample = Sample(
        source_code=numbered(evidence),
        context=numbered(fixture_source),
        assumptions="The numbered Python excerpt is the fixture source. "
                    "A record labeled simulated is teaching data.",
        question=f"Assess candidate xss-hypothesis: {HYPOTHESIS} Cite evidence as {artifact}. "
                 f"Cite the fixture source as {fixture_id}. A settled decision must cite the fixture source.",
    )
    return {
        "model_id": model_id,
        "provider": chat_provider(),
        **review(invoke, sample, "xss-hypothesis", artifacts,
                 required_artifact=fixture_id),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="store_true", help="Ask the configured model to review the captured evidence")
    parser.add_argument("--model-id", default=chat_model_id(DEFAULT_MODEL))
    args = parser.parse_args(argv)
    observation = observe_http()
    result = {"hypothesis": HYPOTHESIS, "http": observation}
    if args.model:
        result["model_interpretation"] = interpret(result, args.model_id)
    print(json.dumps(result, indent=2))
    return int(observation["status"] == "execution_failure")


if __name__ == "__main__":
    raise SystemExit(main())
