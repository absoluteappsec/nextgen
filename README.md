## Requirements
* Python 3.12
* Ollama
* Local Ollama models `gemma4:e2b` for generation and `embeddinggemma` for retrieval

```
ollama pull gemma4:e2b
ollama pull embeddinggemma
```

Start the Ollama app or run `ollama serve` for local generation or retrieval. The course also supports hosted chat generation through CheaperInference.

## CheaperInference classroom setup

In the repository root, copy `.env.example` to `.env` and fill in the issued student key. The file is ignored by Git.

```dotenv
OPENAI_BASE_URL=https://api.cheaperinference.com/v1
OPENAI_API_KEY=ci_live_replace_me
```

Install the updated requirements, then run the baseline as a six-request check.

```sh
python -m pip install -r requirements.txt
python scripts/exercise-00a/baseline_eval.py
```

With `OPENAI_BASE_URL` set, chat generation uses that endpoint and defaults to `glm-5.3-flash`. Use the exercise's model option to select another model allowed by the key. For Exercise 22 the default hosted pair is `deepseek-v4.1-flash-1017` and `gpt-oss-120b`. Add the exact DeepSeek ID to any restricted key used for Exercises 08 and 22. Exercise 08 also lists two tested fallbacks, `qwen3-235b-a22b-2507` and `mercury-3`, for keys that allow them. Keep the same provider and model for comparisons that vary only prompts, context, or tools. Commands that embed or query a FAISS index still use local `embeddinggemma`. Remove `OPENAI_BASE_URL` from the shell and `.env` to use the documented local Ollama defaults.

**Instructor key provisioning.** Create a temporary key with **Change account settings** access in the CheaperInference dashboard. From the course environment, run the command below and enter the management key at the hidden prompt. Keep the admin key separate from the students’ `.env` files. Each student key is inference-only and allows `glm-5.3-flash`, `gpt-oss-120b`, and `gpt-5.6-luna`. If the provider’s create tool cannot set the allowlist, the script stops before creating any keys. The script writes a separate, private student setup file per key under `.course-student-keys/` and prints the saved filenames. Distribute each file privately to the assigned student, who saves its contents as their own `.env`. Revoke the temporary management key when finished. If a batch stops partway, check the saved files and dashboard before trying again. [CheaperInference API keys](https://api.cheaperinference.com/dashboard/keys)

```sh
python scripts/provision_student_keys.py --count 30
```

If the create tool cannot set a model allowlist, use the two-step command:

```sh
python scripts/provision_student_keys.py --count 30 --set-allowlist-in-dashboard
```

This creates inference-only keys and writes `student-NN.pending.env` files. Use the printed dashboard key names to set **Allowed models** to `glm-5.3-flash`, `gpt-oss-120b`, and `gpt-5.6-luna` on every key. Share a pending file only after saving its key's restriction. Students save the contents as their repository `.env`.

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

For optional VTM retrieval demos, run `python loaders/rebuild_vtm_ollama.py` once to build local indexes from the bundled course documents.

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
