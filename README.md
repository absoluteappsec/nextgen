## Requirements
* Python 3.12
* Ollama
* Gemma3 and EmbeddingGemma in Ollama/local tasks

```
ollama pull gemma3
ollama pull embeddinggemma
```

* AWS/Bedrock Access (will be provided for in-person course)

## Setup & Check Install
Built targeting Python 3.12. Use other python versions at your own risk.
To run associated scripts:
```
# Create a virtual python environment
python3.12 -m venv venv

# Activate the virtual environment
source venv/bin/activate

# Install Dependencies
pip install -r requirements.txt

# Run the chatbot 
python scripts/exercise-00/chatbot.py
```

After checking your setup, run Exercise 00a to establish a security analysis baseline you can reuse throughout the course. [Exercise 00a instructions](scripts/exercise-00a/INSTRUCTIONS.md)

### Errors

If you see an error about OpenMP runtime, set the following:

```
export KMP_DUPLICATE_LIB_OK=TRUE
```

## Alternative LLM Options

* Ollama
* Gemma3 and EmbeddingGemma in Ollama/local tasks

```
ollama pull gemma3
ollama pull embeddinggemma
```

## Applied AppSec exercises

| Exercise | Classroom use |
| --- | --- |
| [06 · Hybrid Source Code Analysis](scripts/exercise-06/INSTRUCTIONS.md) | Primary student exercise, 15–20 minutes plus provider latency. Compare direct and candidate-guided review. The VTM review is optional. |
| [08 · Evaluate a three-stage agent workflow](scripts/exercise-08/INSTRUCTIONS.md) | Primary student exercise. Inspect context, analysis, and validation handoffs. |
| [09 · HTTP and browser evidence](scripts/exercise-09/INSTRUCTIONS.md) | Short demonstration with a local HTTP fixture and simulated browser evidence. Live Playwright and extended artifact review are optional. |
| [09a · Contextual Software Composition Analysis](scripts/exercise-09a/INSTRUCTIONS.md) | Five-minute demonstration with a fictional advisory and local deployment excerpts. |
| [22 · Evaluate the evaluator](scripts/exercise-22/INSTRUCTIONS.md) | Primary student exercise, 15–20 minutes. Compare saved experiments, calibrate a judge, and diagnose a regression offline. |

Use the Exercise 08 `SourceRef` and decision conventions across these activities. Start with a candidate hypothesis, then record supporting or contrary evidence, prerequisites, and what remains unresolved. Keep runtime observations and model judgments distinct. The supplemental [security-report skill](scripts/extras/exercise-23/skills/security-report/SKILL.md) covers location, relevant snippets, impact, and remediation for the final writeup.

### Day 2 final group project

The second half of Day 2 is reserved for the [final group project](docs/final-group-project/README.md), presentations, and peer review. Choose either Source Code Analysis or Dynamic Application Security Analysis.

### Optional final group lab methods

| Supplemental exercise | Method to reuse |
| --- | --- |
| [11](scripts/extras/exercise-11/INSTRUCTIONS.md), [12](scripts/extras/exercise-12/INSTRUCTIONS.md) | Profile the application and assess the risk of its assets and workflows. |
| [13](scripts/extras/exercise-13/INSTRUCTIONS.md) | Map routes and trust boundaries to establish the attack surface. |
| [14](scripts/extras/exercise-14/INSTRUCTIONS.md), [15](scripts/extras/exercise-15/INSTRUCTIONS.md), [16](scripts/extras/exercise-16/INSTRUCTIONS.md) | Inventory authorization mechanisms and verify which operations enforce them. |
| [17](scripts/extras/exercise-17/INSTRUCTIONS.md) | Review authentication and session controls. |
| [18](scripts/extras/exercise-18/INSTRUCTIONS.md) | Examine auditing and logging coverage. |
| [19](scripts/extras/exercise-19/INSTRUCTIONS.md) | Trace untrusted values into query or interpreter boundaries. |
| [20](scripts/extras/exercise-20/INSTRUCTIONS.md) | Review cryptography and key handling. |
| [21](scripts/extras/exercise-21/INSTRUCTIONS.md) | Review deployment configuration and defaults. |
