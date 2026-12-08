# Exercise 04a · Call a constrained tool

**15–20 minutes plus model response time.** Compare a review with fixed evidence to one where the model chooses what to read.

Run from the repository root with the [course environment](../../README.md#setup--check-install). Set up [CheaperInference](../../README.md#cheaperinference-classroom-setup) for the comparison with `glm-5.3-flash`. The reader and MCP demo work offline.

## 1. Read a fixture

```console
python scripts/exercise-04a/source_tool.py billing-routes --start-line 1 --end-line 3
python scripts/exercise-04a/source_tool.py ../billing_routes.py
```

The first command returns lines 1–3. The second returns `outside_scope` and exits with status 1. The [reader](source_reader.py) serves text from a snapshot of approved files. You can use an artifact ID or an exact registered path. Line numbers start at 1 and include both endpoints. Omit both bounds to request the whole file.

## 2. Compare three reviews

Predict which file the model will ask for. All three runs cover the same four cases. **Snippet** supplies the starting source. **Curated** includes supporting files chosen in advance. **Tool** lets the model choose files from the same corpus.

```console
python scripts/exercise-04a/tool_eval.py snippet --output scripts/exercise-00a/results/ex04a-snippet.json
python scripts/exercise-04a/tool_eval.py curated --output scripts/exercise-00a/results/ex04a-curated.json
python scripts/exercise-04a/tool_eval.py tool --output scripts/exercise-00a/results/ex04a-tool.json
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex04a-snippet.json scripts/exercise-00a/results/ex04a-curated.json scripts/exercise-00a/results/ex04a-tool.json
```

Use new filenames if you rerun the commands. Compare **Successful and correct** and **Classification coverage** first. The execution-configuration warning is expected because the model gets different evidence in each mode.

## 3. Trace one tool call

Open `ex04a-tool.json` and pick a case under `tool_attempts`. Find the artifact the model requested, whether Python allowed the read, and which relevant files the model received. A partial read counts as a whole file only if the accepted reads cover every line. Check whether the model's answer uses the evidence it received.

The model can propose up to four reads in its first turn. Python checks the batch size and call IDs, then validates each read and matches its result to the call ID. The next turn asks for the final JSON answer. See [`invoke_with_tool()`](tool_eval.py) for the loop.

## 4. Discover and call the tool with MCP

```console
python scripts/exercise-04a/fixture_mcp_client.py invoice-policy --start-line 1 --end-line 4
python scripts/exercise-04a/fixture_mcp_client.py ../invoice_policy.py
```

The client starts a local server over stdin and stdout, discovers `read_fixture_source`, and calls it. Expect one successful read and one scope error. The benchmark in step 2 calls the reader through LangChain.

<details>
<summary>Trainer notes and offline checks</summary>

Have students predict a read, then trace one request and the corresponding answer. Ask what the model chose and which decision Python enforced. A full comparison takes 12–16 calls per student, or 360–640 for 30–40 students. Keep a saved comparison for anyone without provider access.

The reader limits inputs to 32 KiB and successful results to 4 KiB of compact JSON. It rejects paths outside the allowlist and linked files. Use a trusted checkout for the snapshot. See the [MCP dependency audit](MCP_DEPENDENCIES.md) and [Exercise 08](../exercise-08/INSTRUCTIONS.md) for how the reader is reused.

```console
python -m unittest discover -s scripts/exercise-04a/tests -v
```

</details>
