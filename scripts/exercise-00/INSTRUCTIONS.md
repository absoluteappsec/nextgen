# Exercise 0x00 - Lab Setup

## Objective
Install all libraries and support software needed to execute course scripts. Test functionality for both local (Ollama) and remote (AWS Bedrock) LLM access.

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

### 4. Configure the Environment (AWS Bedrock)
If you're using Ollama, follow the alternate setup below.

Use the AWS access and region provided by your instructor. If you received credentials for a `.env` file, create it at the repository root alongside `requirements.txt`. Set `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `AWS_DEFAULT_REGION`. Include `AWS_SESSION_TOKEN` if your instructor supplied one.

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

## Extras
### Alternate Instructions for Ollama/Local Only LLMs

### 4. Configure the Environment (Ollama)
Make sure Ollama is running locally with required models installed

```sh
ollama list
```
Should see EmbeddingGemma and Gemma3 installed
```
NAME                                 ID              SIZE      MODIFIED   
embeddinggemma:latest                85462619ee72    621 MB    2 weeeks ago    
gemma3:latest                        a2af6cc3eb7f    3.3 GB    2 weeks ago  
```
#### 4b. Install gemma3 (if not installed)
```sh
ollama pull gemma3
ollama pull embeddinggemma
```

### 5. Test Setup
From the repository root, run the local chatbot.
```sh
python scripts/exercise-00/chatbot_ollama.py
```
