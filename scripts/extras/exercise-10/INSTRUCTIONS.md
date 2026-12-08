# Exercise 10 · Test an LLM response contract

**Optional supplement.** Use Python 3.12 and the pinned course environment. Run commands from the repository root.

```console
python -m pytest -q -o markers=integration -m "not integration" scripts/extras/exercise-10/agentic_test.py
```

The offline test accepts the expected JSON boolean and rejects a string with the same spelling. Expect one pass and one deselected live test. Compare this direct assertion with the dataset-based gates in [Exercise 22](../../exercise-22/INSTRUCTIONS.md).

For the optional live assertion, start Ollama, pull `gemma4:e2b` and `embeddinggemma`, then run `python loaders/rebuild_vtm_ollama.py` from the repository root. The test validates the final JSON before checking its label.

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

**Instructor notes.** Allow about three minutes for the offline test. Ask why valid output format and a correct label are independent. If demonstrating the live test, discuss why one passing case says little about repeated behavior. Use the offline command if Ollama or the local index is unavailable.
