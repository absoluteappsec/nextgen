# Exercise 12 · Profile an application with AI

Compare the application profile you get from a README with the profile you get from selected source files. Run from the repository root with [CheaperInference configured](../../../README.md#cheaperinference-classroom-setup) for `glm-5.3-flash`.

## 1. Start from the README

```console
python scripts/extras/exercise-12/readme_ingestion.py
```

The script fetches the Juice Shop README. Note what the answer says about the application's purpose, technology, and risks. Mark claims the README cannot support.

## 2. Add source evidence

Start Ollama for local embeddings, then build and query the source index.

```console
ollama pull embeddinggemma
python scripts/extras/exercise-12/profile_app.py
```

Find one new claim that the selected files support. Then use [the advanced prompt](prompt-advanced.txt) to ask for one detail your profile still lacks. Compare the new answer with the source.

## Optional second application

Use [BHIMA's README](https://raw.githubusercontent.com/third-culture-software/bhima/refs/heads/master/README.md) in `readme_ingestion.py`. For the source review, point `profile_app.py` at a separate BHIMA checkout or change both the repository URL and local checkout path. Compare the README-based and source-based profiles against your own notes.

**Instructor notes.** Ask students to distinguish a claim that has source evidence from an assumption they would need to verify. Use the README path if indexing takes too long.
