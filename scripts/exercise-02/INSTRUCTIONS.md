# Exercise 02 · Measure the effect of context

For classes using CheaperInference, follow the [hosted setup](../../README.md#cheaperinference-classroom-setup). The model and timing details below describe the local Ollama runs. Retrieval embeddings still use local Ollama.
**10–15 minutes, plus model response time.** In Exercise 01 you varied the prompt. Here you keep the prompt fixed and vary the evidence the model receives. Use Python 3.12, the pinned course requirements, and a running local Ollama server. Start the Ollama app or run `ollama serve` in a separate terminal, then run these commands from the repository root.

```console
ollama pull gemma4:e2b
```

## 1. Run three configurations

The benchmark has four cases from a fictional invoice and catalog application. A route can enforce a control before the handler runs. A similar route can use the same framework and skip that control. All three configurations use the same handler code, application assumptions, ground truth, model settings, and output format. Each command makes four model calls.

| Configuration | Evidence sent |
| --- | --- |
| A · Snippet | The initial handler and application assumptions. |
| B · Relevant | The initial input plus supporting artifacts selected for that execution path. |
| C · Mixed | The same relevant artifacts plus archived plans or controls from unrelated paths. |

Predict how the results might change, then run each command once. Choose fresh output filenames on a rerun. Each command uses `gemma4:e2b` by default. If you use another local Ollama model, pull it first and supply the same `--model ID` to all commands.

```console
python scripts/exercise-02/context_eval.py snippet --output scripts/exercise-00a/results/ex02-snippet.json
python scripts/exercise-02/context_eval.py relevant --output scripts/exercise-00a/results/ex02-relevant.json
python scripts/exercise-02/context_eval.py mixed --output scripts/exercise-00a/results/ex02-mixed.json
```

## 2. Compare the reports

```console
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex02-snippet.json scripts/exercise-00a/results/ex02-relevant.json scripts/exercise-00a/results/ex02-mixed.json
python scripts/exercise-01/compare_results.py scripts/exercise-00a/results/ex02-relevant.json scripts/exercise-00a/results/ex02-mixed.json
```

Start with **Successful and correct** (correct labels across all attempts) and **Classification coverage** (valid labels across all attempts). Then check precision, recall, and which cases changed. Treat the execution-configuration warning as expected here because the supplied artifacts differ. The reports include per-case reasons, errors, timings, and reported tokens. If every response is invalid or fails, the runner still saves a report and exits with status 1.

Pick one case and open its reasons across the three reports. Use the report's `supplied_artifacts` list and the [corpus](corpus/) to trace the actual route to its handler. Compare your reading with the reviewed answer in [context_dataset.json](context_dataset.json). Ask whether a change in classification is supported by the applicable code. Do the added artifact names describe similar concepts, or does the code actually run on this request? An archived plan can describe a control that was never deployed.

## 3. Discuss uncertainty

Missing context can hide an effective control or conceal that a supposed control never runs. The shared output format requires a true or false label. When key evidence is missing, the prompt asks for a provisional answer and an explanation of uncertainty. This format supports a small classroom benchmark. A production verification workflow needs a way to represent insufficient evidence.

**Optional.** Pick one snippet-only answer. Write the appropriate next action as a human reviewer. Would you keep the provisional label, abstain until you see the route table, or ask for a different artifact? What additional metric would help if the system were allowed to abstain? Keep your notes separate from the benchmark schema.

Four hand-authored cases illustrate specific context problems. Keep the cases and labels fixed across runs, and use your results to discuss what happened on these cases. Exercise 04 uses the same corpus to test whether a retriever can find the relevant evidence.

## Optional Juice Shop context walkthrough

The [Juice Shop walkthrough](JUICE_SHOP_SUPPLEMENT.md) uses Ollama for both generation and retrieval embeddings. It loads a persisted FAISS index that includes pickle data. Use only an index you generated locally from the approved course material or one whose provenance you explicitly trust.

<details>
<summary>Trainer notes · Live comparison</summary>

Have students pull `gemma4:e2b` before class and predict the effect of each context configuration before running it. The benchmark uses the same locally hosted model, temperature, JSON mode, and context window across all three configurations. For 30–40 students, one pass through all modes is 360–480 calls across their machines, with 12 calls per student. One full repeat doubles those counts. There is no Bedrock inference profile for this exercise. Cold model loads and latency will vary by machine. If local inference cuts into class time, use a saved Ollama comparison and have students trace the receipt case from its route registration.

In one local `gemma4:e2b` run, all 12 responses were valid. Snippet, relevant, and mixed context scored 2/4, 3/4, and 2/4 respectively. Mixed context missed the receipt's missing ownership check. The three modes took about 5, 8, and 9 seconds, and Ollama reported 1,910, 2,869, and 3,725 total tokens. This was one machine with the model already available. Have students trace each route to its handler and compare their evidence with the model's reason. Ask which errors came from missing evidence and which came from misreading evidence already supplied. Repeat each configuration equally before drawing a broader conclusion.

</details>
