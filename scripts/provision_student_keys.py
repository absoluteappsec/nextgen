"""Provision student inference keys using CheaperInference's authenticated MCP tool."""

import argparse
import asyncio
import json
import os
import re
from datetime import datetime
from getpass import getpass
from pathlib import Path

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult

from course_chat import CHEAPERINFERENCE_URL, STUDENT_MODELS

MCP_URL = "https://api.cheaperinference.com/mcp"
CREATE_TOOL = "create_api_key"
SECRET = re.compile(r"\bci_live_[A-Za-z0-9_-]+")


class ProvisioningError(RuntimeError):
    pass


def key_arguments(schema, name, *, dashboard_allowlist=False):
    properties = schema.get("properties", {})
    arguments = {"name": name}
    if "scopes" in properties:
        arguments["scopes"] = ["inference"]
    elif "scope" in properties:
        arguments["scope"] = ["inference"] if properties["scope"].get("type") == "array" else "inference"
    else:
        raise ProvisioningError("The create tool did not advertise a way to limit keys to inference.")

    allowlist_names = ("allowed_models", "allowedModels", "model_allowlist", "modelAllowlist")
    for field in allowlist_names:
        if field in properties:
            arguments[field] = list(STUDENT_MODELS)
            break
    else:
        policy = properties.get("policy", {}).get("properties", {})
        for field in allowlist_names:
            if field in policy:
                arguments["policy"] = {field: list(STUDENT_MODELS)}
                break
        else:
            if not dashboard_allowlist:
                raise ProvisioningError(
                    "The create tool cannot set a model allowlist. No keys were created. "
                    "Use --set-allowlist-in-dashboard to create the batch for manual restriction."
                )
    if "name" not in properties or set(schema.get("required", [])) - arguments.keys():
        raise ProvisioningError("The create tool's required arguments differ from the supported schema. Run --inspect.")
    return arguments


def student_secret(result):
    if not isinstance(result, CallToolResult) or result.is_error:
        raise ProvisioningError("The provider rejected a key creation request. Check the dashboard before retrying.")
    payloads = [json.dumps(result.structured_content or {})]
    payloads.extend(item.text for item in result.content if item.type == "text")
    keys = set(SECRET.findall("\n".join(payloads)))
    if len(keys) != 1:
        raise ProvisioningError("The provider did not return exactly one key. Check the dashboard before retrying.")
    return keys.pop()


def failure_summary(exc):
    if isinstance(exc, ProvisioningError):
        return str(exc)
    if isinstance(exc, ExceptionGroup):
        return next((message for error in exc.exceptions if (message := failure_summary(error))), None)
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if isinstance(status, int):
        return status_summary(status)
    if isinstance(exc, httpx2.TimeoutException):
        return "The request to CheaperInference timed out."
    if isinstance(exc, httpx2.RequestError):
        return "The request to CheaperInference failed at the network layer."
    return None


def status_summary(status):
    if status == 401:
        return "CheaperInference rejected the admin key (HTTP 401)."
    if status == 403:
        return "CheaperInference denied access (HTTP 403). Check the management scope and IP restrictions."
    return f"CheaperInference returned HTTP {status}."


async def provision(args, management_key, progress=None):
    progress = {} if progress is None else progress

    async def record_http_status(response):
        if response.status_code >= 400:
            progress["status"] = response.status_code

    progress["step"] = "connecting to CheaperInference"
    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {management_key}"}, timeout=30, follow_redirects=False,
        event_hooks={"response": [record_http_status]},
    ) as http:
        async with streamable_http_client(MCP_URL, http_client=http) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                progress["step"] = "listing management tools"
                tools = await session.list_tools()
                tool = next((entry for entry in tools.tools if entry.name == CREATE_TOOL), None)
                if tool is None:
                    raise ProvisioningError("The admin key must have Change account settings access.")
                if args.inspect:
                    print(json.dumps(tool.input_schema, indent=2))
                    return

                # Validate the schema before creating the batch or making any changes to the account.
                sample = key_arguments(
                    tool.input_schema, args.output_dir.name + "-01",
                    dashboard_allowlist=args.set_allowlist_in_dashboard,
                )
                pending = not any(field not in {"name", "scope", "scopes"} for field in sample)
                if pending:
                    print("These keys will have no model allowlist until you edit them in the dashboard.", flush=True)
                args.output_dir.mkdir(mode=0o700, parents=True, exist_ok=False)
                for number in range(1, args.count + 1):
                    progress["step"] = f"creating student key {number}"
                    name = f"{args.output_dir.name}-{number:02d}"
                    result = await session.call_tool(CREATE_TOOL, {**sample, "name": name})
                    secret = student_secret(result)
                    suffix = ".pending.env" if pending else ".env"
                    destination = args.output_dir / f"student-{number:02d}{suffix}"
                    with os.fdopen(os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
                        file.write(f"OPENAI_BASE_URL={CHEAPERINFERENCE_URL}\nOPENAI_API_KEY={secret}\n")
                    print(f"Saved {destination.name} for dashboard key {name}", flush=True)
                print(f"Saved {args.count} student credentials in {args.output_dir}")
                if pending:
                    print("Before distributing these files, set Allowed models on every key to "
                          + ", ".join(STUDENT_MODELS) + ".")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--inspect", action="store_true", help="Show the create-tool schema without creating keys")
    parser.add_argument(
        "--set-allowlist-in-dashboard", action="store_true",
        help="Create inference-only keys and mark files pending when the server leaves model limits to the dashboard",
    )
    parser.add_argument("--output-dir", type=Path, default=(
        Path(__file__).resolve().parents[1] / ".course-student-keys"
        / datetime.now().strftime("student-%Y%m%d-%H%M%S")
    ))
    args = parser.parse_args(argv)
    if args.count < 1:
        parser.error("--count must be at least 1")
    if not args.inspect and args.output_dir.exists():
        parser.error("Choose a new output directory. Check your dashboard before repeating a partial batch.")
    management_key = getpass("CheaperInference admin key (input hidden): ").strip()
    if not management_key.startswith("ci_live_"):
        parser.error("Enter a CheaperInference key with Change account settings access.")
    progress = {}
    try:
        asyncio.run(provision(args, management_key, progress))
    except Exception as exc:
        # Provider errors and transport exceptions can include credentials or response bodies.
        message = failure_summary(exc)
        if not message and "status" in progress:
            message = status_summary(progress["status"])
        if not message:
            step = progress.get("step", "starting")
            message = f"The provisioning client encountered an unexpected error while {step}."
        if not args.inspect and args.output_dir.exists():
            saved = len(list(args.output_dir.glob("student-*.env")))
            message += f" Saved {saved} student files. Check the dashboard before retrying this batch."
        parser.exit(1, f"{message}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
