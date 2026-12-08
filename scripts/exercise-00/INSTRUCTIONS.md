# Exercise 0x00 - Lab Setup

## Objective
Install all libraries and support software needed to execute course scripts. Verify local Ollama inference and retrieval.

## Instructions
### 1. Clone Repository
Clone the course repository from GitHub
```sh
git clone https://github.com/absoluteappsec/nextgen
cd nextgen
```

### 2. Create Virtual Environment
Setup and run an isolated Python 3.12 environment
```sh
python3.12 -m venv venv
source venv/bin/activate
export KMP_DUPLICATE_LIB_OK=TRUE
```

### 3. Install Dependencies
Install the required python packages
```sh
pip install -r requirements.txt
```

### 4. Start Ollama and pull the models

For a class using issued CheaperInference keys, follow the [hosted setup](../../README.md#cheaperinference-classroom-setup). This chatbot still needs Ollama and `embeddinggemma` to query the supplied index. The local generation model is only needed for local chat.

Start the Ollama app or run `ollama serve` in a separate terminal. Then run:

```sh
ollama pull gemma4:e2b
ollama pull embeddinggemma
```

### 5. Test Setup
From the repository root, run the chatbot.
```sh
python scripts/exercise-00/chatbot.py
```
Ask “How can you help me?” and wait for the reply to finish streaming. The wording can vary. Type `exit` to quit.

```
Juice Shop Assistant (type 'exit' to quit)

You: How can you help me?
I can help you explore and understand the OWASP Juice Shop codebase.

You: exit
Goodbye!
```
