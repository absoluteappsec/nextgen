"""Discover and call one fixture tool over stdio, without a model."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from source_reader import TOOL_NAME, ReadSourceInput, SourceResult

SERVER_PATH = Path(__file__).resolve().with_name("fixture_mcp_server.py")


async def call_fixture(arguments: dict) -> tuple[list[str], SourceResult]:
    # Neither model input nor CLI input can choose the server or launch command.
    server = StdioServerParameters(
        command=sys.executable,
        args=["-s", str(SERVER_PATH)],
        env={"PYTHONUTF8": "1"},
    )
    async with Client(server, read_timeout_seconds=10) as client:
        tools = await client.list_tools()
        names = [tool.name for tool in tools.tools]
        if names != [TOOL_NAME]:
            raise RuntimeError("The local server did not expose the expected fixture tool")
        if tools.tools[0].input_schema != ReadSourceInput.model_json_schema():
            raise RuntimeError("The local server advertised an unexpected fixture input schema")
        reply = await client.call_tool(TOOL_NAME, arguments)
        if reply.is_error or reply.structured_content is None:
            raise RuntimeError("The MCP server rejected the request before returning a fixture result")
        return names, SourceResult.model_validate(reply.structured_content)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", help="Fixture artifact ID or repository-relative path")
    parser.add_argument("--start-line", type=int)
    parser.add_argument("--end-line", type=int)
    args = parser.parse_args(argv)
    try:
        names, result = asyncio.run(call_fixture({key: value for key, value in vars(args).items() if value is not None}))
    except (OSError, RuntimeError, TimeoutError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({"discovered_tools": names, "result": result.model_dump(mode="json")}, indent=2, ensure_ascii=True))
    return 0 if result.status == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
