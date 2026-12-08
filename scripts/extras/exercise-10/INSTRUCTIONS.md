# Exercise 10 · Test an LLM response contract

**Optional supplement.** Check the shape of an answer before scoring its label. Run from the repository root with the course Python environment.

## Run the offline test

```console
python -m pytest -q -o markers=integration -m "not integration" scripts/extras/exercise-10/agentic_test.py
```

Expect one pass and one deselected test. The contract accepts JSON `true` and rejects the string `"true"`. Compare this one-response check with [Exercise 22’s dataset gates](../../exercise-22/INSTRUCTIONS.md).

## Optional live assertion

Configure [CheaperInference](../../../README.md#cheaperinference-classroom-setup) for `glm-5.3-flash`. Start Ollama for retrieval, then build the local index.

```console
ollama pull embeddinggemma
python loaders/rebuild_vtm_ollama.py
```

macOS and Linux:

```sh
ABSAPPSEC_LIVE_TESTS=1 python -m pytest -q -o markers=integration -m integration scripts/extras/exercise-10/agentic_test.py
```

Windows PowerShell:

```powershell
$env:ABSAPPSEC_LIVE_TESTS = "1"
python -m pytest -q -o markers=integration -m integration scripts/extras/exercise-10/agentic_test.py
Remove-Item Env:ABSAPPSEC_LIVE_TESTS
```

**Instructor notes.** Allow three minutes for the offline test. Ask what you learn from a valid answer with the wrong label, then discuss what one live pass can tell you about reliability.
