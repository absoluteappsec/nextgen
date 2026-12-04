# MCP dependency audit

The exercise uses the official MCP Python SDK 2.3.0 with its stdio server and client. The course does not enable SDK extras or an HTTP transport. The added pins are grouped at the end of `requirements.txt`. [MCP SDK 2.3.0 release](https://pypi.org/project/mcp/2.3.0/)

## Resolved and installed comparison

Built separate Python 3.12.15 virtual environments on macOS ARM64 from the original course requirements and from the same requirements plus `mcp==2.3.0`. Used the normal pip resolver for both installs and captured installed package metadata with `pip inspect`. Compared normalized names, versions, and declared dependencies for every package. The course resolved to 225 packages before and 234 after, excluding pip. Every existing package kept the same version and dependency declarations. Both environments passed `pip check`.

| Added package | Version |
| --- | --- |
| `mcp` | 2.3.0 |
| `mcp-types` | 2.3.0 |
| `httpx2` | 2.18.0 |
| `httpcore2` | 2.18.0 |
| `opentelemetry-api` | 1.46.0 |
| `sse-starlette` | 3.7.1 |
| `starlette` | 1.10.0 |
| `truststore` | 0.10.5 |
| `uvicorn` | 0.55.0 |

The existing `httpx` and `httpcore` pins are still installed. The SDK's dependencies include HTTP transport support even though this exercise uses stdio.

On Windows, the existing `portalocker` dependency requests `pywin32>=226`. The SDK also requires it and raises the minimum to 311. A platform-targeted wheel resolution selected the same Windows x64 CPython 3.12 wheel, version 312, for both bounds. Native execution and full install verification covered macOS ARM64.

## Reproduce the comparison

Save the original requirements from before the MCP pins were added, then use fresh Python 3.12 environments for both installs.

```console
python -m pip install -r requirements-before.txt
python -m pip check
python -m pip inspect > before.json
```

In a second environment:

```console
python -m pip install -r requirements.txt
python -m pip check
python -m pip inspect > after.json
```

Compare package names, versions, and `requires_dist` in each report's `installed` entries. Also run the offline exercise tests in the second environment to verify tool calling and stdio against the pinned APIs.
