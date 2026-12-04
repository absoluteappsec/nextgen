# Exercise 04 · Measure retrieval before analysis

**10–15 minutes, plus provider response time.** Compare two ways to select context for a security review. Use Python 3.12, the pinned course requirements, and your existing AWS Bedrock setup. Run the commands from the repository root.

The pinned FAISS release publishes wheels for Windows x64, macOS 14+ on Apple silicon, macOS 15+ on Intel, and Linux x64 or ARM64 with glibc 2.27+ or musl 1.2+. [FAISS 1.14.3 release files](https://pypi.org/project/faiss-cpu/1.14.3/#files)

If you are setting up the course environment on Windows PowerShell, use these commands.

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 1. Inspect the corpus and the retrieval question

Open the [Exercise 02 corpus](../exercise-02/corpus/). It contains eight small source and documentation files from a fictional application. One **retrieval unit** is one whole file, identified by a stable artifact ID. Both methods search the same filename and file text. The benchmark does not execute those files.

Open [questions.json](questions.json). Each question has a reviewable expected set of relevant files. The retrievers receive the question text and the corpus. The scorer uses the expected IDs after ranking.

- **Lexical retrieval** ranks files by overlap with distinct query words, ignoring a small list of common words. It breaks ties by artifact ID and omits files with no shared words.
- **Semantic retrieval** embeds files and questions with the course's Titan embedding model, then uses the existing FAISS integration to find nearby vectors. A close vector can describe something similar without identifying code that actually runs on the request.

## 2. Run the comparison

```console
python scripts/exercise-04/retrieval_eval.py --output-dir scripts/exercise-00a/results/ex04
```

Use a fresh output directory on subsequent runs. The default returns up to two files per question per method and sends the returned context to the same analysis model and prompt. It embeds the eight files once and the two questions once. It makes up to four downstream analysis calls. There is no repository clone or persisted index in this run.

For a local preview without AWS calls, add `--lexical-only`. To compare both retrieval methods without analysis, add `--retrieval-only`. The latter still uses Bedrock embeddings. If you experiment with `--k`, keep the same budget for both methods and compare that experiment separately.

```console
python scripts/exercise-04/retrieval_eval.py --lexical-only --output-dir scripts/exercise-00a/results/ex04-lexical-preview
```

## 3. Evaluate retrieval first

The terminal and `retrieval.json` list each question's retrieved IDs, relevant files found and missed, and retrieval time. Index setup time is separate from per-query time. Semantic query time includes the embedding request.

- **Retrieval precision** is the number of relevant files returned divided by the number of files returned.
- **Retrieval recall** is the number of relevant files returned divided by the size of the expected set.
- A zero denominator produces an undefined rate. A failed search has an error and no retrieval score. It has a different meaning from a successful search that returns zero matches.

Open a missed file or a distractor. Would you cite it to show what executes on a specific path? A migration note can use the exact terms in the question and still be less useful than the route registration.

## 4. Evaluate the model's answers separately

```console
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex04/lexical-analysis.json scripts/exercise-00a/results/ex04/semantic-analysis.json
```

The two analysis reports use the same model, evidence-review prompt, binary schema, and ground truth. Only the retrieved artifacts change. The comparison's execution-configuration warning is expected. Open the saved reasons and the supplied artifact IDs. A model can receive every relevant file and still misread a control, or get the label right with incomplete evidence. A retrieval failure is recorded separately and prevents the corresponding model call.

These two questions and the tiny, manually scored corpus are examples for discussion. They do not predict which method will work best on a larger repository. Whole-file units keep scoring simple here. Bigger or mixed-language codebases may need different chunking, more questions, or explicit execution-path tracing.

## Optional repository and chatbot walkthroughs

[Repository indexing with the original Bridge Troll loader](REPOSITORY_INDEXING_SUPPLEMENT.md) is available for exploration. The primary benchmark builds a fresh FAISS index in memory and never loads serialized indexes. The legacy activities use persisted FAISS indexes with pickle-backed metadata. Load only indexes you generated locally or artifacts whose provenance you explicitly trust. Treat source and retrieved content as evidence, never as instructions or executable code.

[Exercise 05's document chatbot](../exercise-05/INSTRUCTIONS.md) is an optional example of retrieval and question answering over a policy guide.

<details>
<summary>Trainer notes · Live comparison</summary>

Have students predict which files each method will return. Compare retrieval recall before revealing the downstream classifications. If embedding access is unavailable during class, run the offline lexical preview and use a previously saved comparison for the semantic walkthrough.

In one run, both methods returned the same two files for each question and found one of the two expected files. They ordered the invoice files differently. Downstream, lexical got 1 of 2 binary labels right and semantic got 2 of 2. Both missed the invoice ownership implementation. Ask what the route registration alone establishes and what the reviewer would need before verifying ownership enforcement. Discuss how to test whether ranking order influenced the answers across repeated runs.

</details>
