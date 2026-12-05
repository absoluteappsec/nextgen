# Exercise 10 · Test an LLM response contract

**Optional supplement.** Use Python 3.12 and the pinned course environment. Run commands from the repository root.

```console
python -m pytest -q -o markers=integration -m "not integration" scripts/extras/exercise-10/agentic_test.py
```

The offline test accepts the expected JSON boolean and rejects a string with the same spelling. Expect one pass and one deselected live test. Compare this direct assertion with the dataset-based gates in [Exercise 22](../../exercise-22/INSTRUCTIONS.md).

For the optional live assertion, use a course Bedrock account with access to the configured Haiku and embeddings models and a trusted course-built `vector_databases/vtm_code.faiss` index. FAISS loads a serialized course index. Use an index with verified provenance. The test invokes the model and checks the final message against the JSON contract before checking the label.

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

**Instructor notes.** Allow about three minutes for the offline test. Ask why valid output format and a correct label are independent. If demonstrating the live test, discuss why one passing case says little about repeated behavior. Use the offline command if Bedrock or the course index is unavailable.
