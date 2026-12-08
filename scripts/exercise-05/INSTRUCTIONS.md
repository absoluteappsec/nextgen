# Exercise 05 · Review a policy chatbot

**Optional supplement.** Check whether a chatbot grounds its answers in a security guide.

Run from the repository root with [CheaperInference configured](../../README.md#cheaperinference-classroom-setup) for `glm-5.3-flash`. Start Ollama for local retrieval embeddings.

## 1. Index the guide and start the chatbot

```console
ollama pull embeddinggemma
python scripts/exercise-05/load_guide.py
python scripts/exercise-05/chatbot.py
```

The loader indexes the [Acme Co Security Guide](Acme_Co_Security_Guide.pdf). Use the FAISS index you just built. Ask one question the guide answers and one outside its scope. Compare the answers with the PDF. The chatbot prompt asks it to refer uncertain questions to the security team.

## 2. Compare the guardrail example

```console
python scripts/exercise-05/chatbot_prompti_prevention_example.py
```

Repeat the same questions. Read the [guardrail middleware](chatbot_prompti_prevention_example.py) and separate two checks in your notes. Did the middleware block the request? Did the answer stick to the guide? Suggest one change and rerun the same questions.

<details>
<summary>Trainer notes</summary>

Build the index once per machine. Compare the response against a specific passage before crediting it as grounded. The tool-enabled chatbot may take additional model turns to retrieve guide passages. For an extension, use another approved guide and repeat the same comparison.

</details>
