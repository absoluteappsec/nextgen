"""Expose the existing fixture reader over local MCP stdio."""

import asyncio

from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from course_fixtures import load_fixture_store
from source_reader import TOOL_NAME, FixtureStore, ReadSourceInput, SourceResult


def create_server(store: FixtureStore) -> Server:
    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=[types.Tool(
            name=TOOL_NAME,
            description="Read an allowlisted file by artifact ID or exact repository-relative path. Lines are 1-based and inclusive.",
            input_schema=ReadSourceInput.model_json_schema(),
            output_schema=SourceResult.model_json_schema(),
            annotations=types.ToolAnnotations(read_only_hint=True, open_world_hint=False),
        )])

    async def call_tool(ctx, params):
        result = (store.read(params.arguments) if params.name == TOOL_NAME
                  else SourceResult(status="error", error_category="unknown_tool"))
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=result.model_dump_json())],
            structured_content=result.model_dump(mode="json"),
        )

    return Server("absolute-appsec-fixtures", on_list_tools=list_tools, on_call_tool=call_tool)


async def main() -> None:
    _, store = load_fixture_store()
    server = create_server(store)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
