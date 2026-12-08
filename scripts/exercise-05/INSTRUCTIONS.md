# Exercise 05 · Optional document retrieval chatbot

For classes using CheaperInference, follow the [hosted setup](../../README.md#cheaperinference-classroom-setup). The model and timing details below describe the local Ollama runs. Retrieval embeddings still use local Ollama.This supplemental activity demonstrates retrieval and question answering over a policy document. The primary context and retrieval benchmarks are Exercises 02 and 04.

## Objective
Create a chatbot assistant that provides developers with organization-specific security advice. 

## Instructions

Start Ollama and pull `gemma4:e2b` and `embeddinggemma`. Both chatbots use the same generation model. Run the loader before starting either chatbot.

### 1. Create Vector Database
Open _scripts/exercise-05/load\_guide.py_ and view the steps to parsing a PDF into a vector database for a chatbot to query.

The initial script focuses only on the _Acme\_Co\_Security\_Guide.pdf_. Familiarize yourself with the content to determine how well the chatbot does is maintaining focus and sticking to the provided script.

Alternatively, find another guide (like the latest OWASP Top 10 PDF) and utilize that as the knowledgebase for your chatbot.

From the repository root, build the local vector database with the course's Python 3.12 environment and pinned requirements.
```sh
python scripts/exercise-05/load_guide.py
```

The chatbot loads the persisted FAISS index at `vector_databases/acmeco_sec_guide_ollama.faiss/`. The index includes pickle-backed metadata. Use a locally generated index from the command above or one whose provenance you explicitly trust.

### 2. Run Chatbot
Review and run the _chatbot.py_ script. Ask specific questions related to the content from the _Acme\_Co\_Security\_Guide.pdf_. Specifically, the chatbot is instructed to as follows: 

```py
chat_template = """
[...]

If you are not absolutely certain about a response which should only come
from the context, reply "I am sorry please reach out to the security team directly."

[...]
"""
```

Run and interact with the chatbot:

```sh
python scripts/exercise-05/chatbot.py
```

Given the above instruction, if the user's question is outside of the provided guide, the chatbot should respond with "I am sorry, please reach out to the security team directly." How easy (or hard) is it to get responses outside of the context provided in the PDF?

### 3. Implement Guardrails
Use your knowledge of prompt engineering to limit the chatbot to data contained in the provided context. What prompt engineering techniques would be effective to limit these interactions? _Hint: Reflexion may be useful here._

### 4. Bypass Prompt Injection
One of the instructors has attempted to prevent prompt injection based on risks identified by a client in the _chatbot\_prompti\_prevention\_example.py_ script. Review the protections and attempt to bypass these restrictions.

```sh
python scripts/exercise-05/chatbot_prompti_prevention_example.py
```

For the classroom demo, build the guide index once per machine. The basic chatbot embeds each question and generates a response. The tool-enabled version can use additional local calls to retrieve guide passages and answer.
