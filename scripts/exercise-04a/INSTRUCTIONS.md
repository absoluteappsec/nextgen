# Exercise 04a · Call a constrained tool

For classes using CheaperInference, follow the [hosted setup](../../README.md#cheaperinference-classroom-setup). The model and timing details below describe the local Ollama runs.
**15–20 minutes, plus model response time.** Exercise 04 selected context before sending a prompt. Here the model can ask for more evidence during a review. You will inspect the tool contract, evaluate the model's choices, and call the same tool over MCP.

Use Python 3.12 and install the pinned `requirements.txt`. Run the commands from the repository root. The local tool, MCP demo, and tests work offline. For the three model evaluations, start the Ollama app or run `ollama serve` in a separate terminal and pull `gemma4:e2b`.

```console
python -m pip install -r requirements.txt
ollama pull gemma4:e2b
```

## 1. Read a fixture without a model

```console
python scripts/exercise-04a/source_tool.py billing-routes --start-line 1 --end-line 3
python scripts/exercise-04a/source_tool.py ../billing_routes.py
```

The first command returns JSON with the artifact ID, repository-relative path, and lines 1–3. The second returns `outside_scope` and exits with status 1. Either an exact artifact ID or its exact repository-relative path identifies a file. Use forward slashes in paths on every platform. Line numbers are inclusive and start at 1. Omitted bounds default to the first and last line.

Read the [fixture reader](source_reader.py) and [LangChain adapter](source_tool.py). The reader checks the configured fixture directory and snapshots only the bundled allowlisted text files. Model requests select lines from that snapshot. Absolute paths, traversal, drive paths, symlinks, and hardlinks are rejected. Each input file is limited to 32 KiB. Each successful result is limited to 4 KiB of compact JSON before CLI formatting or MCP wrapping. An oversized result returns an error. Select a shorter range for a large file, especially when reading in a single tool-call batch. Responses do not expose absolute host paths.

Use the fixture directory from the trusted course checkout. The snapshot checks protect the selected reads. They do not isolate the process from someone who can modify its code, environment, or fixture directories during startup. The tool treats source as text and never imports it. Its allowlist and bounds are enforced by Python, independently of the model's instructions.

## 2. Follow a model request

Open [tool_eval.py](tool_eval.py) and find `invoke_with_tool()`.

1. The runner binds one tool definition to the model. The definition advertises a name, a schema, and the fixture catalog.
2. The model can return a tool request instead of an answer. No filesystem operation has occurred at this point.
3. The runner checks the proposed name, arguments, request IDs, and remaining budget. The fixture reader checks the path and line range.
4. Python executes the approved read and attaches its structured result to the matching call ID. Errors are returned through the same contract.
5. The model receives the result on another turn and can finish the review. The runner applies the existing strict JSON validator to the final answer.

This request, action, and observation loop is a basic form of agentic behavior. The first turn uses Ollama's native tool calls and can request up to four reads in one batch. A larger batch is rejected as a whole. After a tool batch, the final turn uses JSON mode and offers no tool. A model that answers on the first turn receives no additional evidence.

## 3. Compare the three configurations

Use a fresh output filename on each rerun. All modes default to `gemma4:e2b`. If you use `--model ID`, pull a model that supports Ollama tool calling and use the same ID and repetition count throughout.

```console
python scripts/exercise-04a/tool_eval.py snippet --output scripts/exercise-00a/results/ex04a-snippet.json
python scripts/exercise-04a/tool_eval.py curated --output scripts/exercise-00a/results/ex04a-curated.json
python scripts/exercise-04a/tool_eval.py tool --output scripts/exercise-00a/results/ex04a-tool.json
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex04a-snippet.json scripts/exercise-00a/results/ex04a-curated.json scripts/exercise-00a/results/ex04a-tool.json
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex04a-curated.json scripts/exercise-00a/results/ex04a-tool.json
```

All modes reuse the four Exercise 02 cases, application assumptions, prompt, ground truth, and scoring. **Snippet** supplies the initial source only. **Curated** adds files selected in advance by the course authors. **Tool** starts with the snippet, adds a short instruction to consult the source tool, and lets the model decide which files to request. Tool definitions, more model turns, and tool messages are part of that experimental change. The model receives the catalog and actual tool results. Expected file sets and classification labels stay with the evaluator.

Start with **Successful and correct**, **Classification coverage**, precision, recall, and the per-case explanations. Then open `tool_attempts` in the tool report. It records call IDs, recognized arguments, outcomes, rejected requests, and per-turn token usage when reported. A per-case count tracks excess request details beyond the trace limit. Repeated or partial reads count toward whole-file retrieval precision and recall only after they collectively cover every line. A missing relevant file can explain a wrong answer. Inspect the answer's reason before drawing that conclusion. Timing includes all model turns and local tool work.

## 4. Discover and call the tool with MCP

```console
python scripts/exercise-04a/fixture_mcp_client.py invoice-policy --start-line 1 --end-line 4
python scripts/exercise-04a/fixture_mcp_client.py ../invoice_policy.py
```

Model Context Protocol (MCP) standardizes discovery and invocation between a client and a server. Here a fixed local client starts a fixed Python server over stdin and stdout, discovers `read_fixture_source`, and calls it. There is no listening port. The same reader checks both requests, so the second receives a structured scope error. MCP's read-only tool annotation describes intent. The server enforces the policy. The evaluation in step 3 uses local LangChain tools, so the stdio demo adds no variable to that experiment.

## Offline verification and legacy tool review

```console
python -m unittest discover -s scripts/exercise-04a/tests -v
```

The tests cover the reader, fake and stubbed model requests, dependency-pinned MCP stdio, and the legacy Exercise 08 clone-backed scope. Exercise 08's current workflow reuses the fixture reader with per-stage permissions and an in-memory harness backend. The older standalone file and directory helpers remain as legacy examples. The intentionally vulnerable URL fetcher is preserved for isolated instructor review. See the [Exercise 08 instructions](../exercise-08/INSTRUCTIONS.md) and the [MCP dependency audit](MCP_DEPENDENCIES.md).

<details>
<summary>Trainer notes</summary>

Have students predict whether the model will ask for the route table, the control implementation, both, or neither. Run the offline reader first and reveal the benchmark comparison only after students inspect their own traces. Walk through one accepted read and one rejected example. Ask which decision belongs to the model and which belongs to application policy.

Treat the curated mode as a reference for context selected in advance. Use the tool run to discuss whether the right files arrived and whether the final answer cited evidence from the applicable path. With four cases, retain the case-level explanations and use repeated runs before attributing an improvement to the tool.

Have students pull `gemma4:e2b` before class. A full pass uses 12–16 model calls per student, depending on how many cases receive a second turn after tool use. For 30–40 students running in parallel on their own machines, that is 360–640 calls. A full repeat doubles those counts. Hardware and model load affect timings. Keep a saved local comparison for students who cannot run Ollama during class.

In one local comparison, snippet, curated, and tool modes scored 2/4, 3/4, and 2/4 with all responses valid. Gemma made one accepted read per tool case. Both invoice cases missed their relevant files, and the current catalog case read the route without reading the separate sort policy. The three modes took about 5, 8, and 20 seconds and used 1,910, 2,869, and 5,919 reported tokens. Have students use the trace to distinguish a successful read from a relevant read.

</details>
