import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2] / "exercise-01")]

import context_eval
import baseline_eval
import compare_results
from context_data import ContextManifest, artifacts_for_mode, load_benchmark
from evaluation import ModelResponse

VALID = ModelResponse('{"is_vulnerable":false,"vulnerability_type":null,"reason":"Mocked analysis."}')


class ContextEvaluationTest(unittest.TestCase):
    def setUp(self):
        self.benchmark = load_benchmark()
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def test_modes_keep_ground_truth_assumptions_and_source_identical(self):
        views = {
            mode: self.benchmark.evaluation_dataset(artifacts_for_mode(self.benchmark, mode))
            for mode in ("snippet", "relevant", "mixed")
        }
        self.assertEqual(len(views["snippet"].cases), 4)
        self.assertEqual(sum(case.ground_truth.is_vulnerable for case in views["snippet"].cases), 2)
        for initial, relevant, mixed in zip(*(view.cases for view in views.values()), strict=True):
            self.assertEqual(initial.id, relevant.id)
            self.assertEqual(relevant.id, mixed.id)
            self.assertEqual(initial.ground_truth, relevant.ground_truth)
            self.assertEqual(relevant.ground_truth, mixed.ground_truth)
            self.assertEqual(initial.sample, relevant.sample.model_copy(update={"context": None}))
            self.assertEqual(initial.sample, mixed.sample.model_copy(update={"context": None}))
            self.assertIsNone(initial.sample.context)

    def test_context_assembly_and_messages_exclude_ground_truth(self):
        prompt = context_eval.CONTEXT_PROMPT.read_text(encoding="utf-8")
        for mode in ("snippet", "relevant", "mixed"):
            selected = artifacts_for_mode(self.benchmark, mode)
            view = self.benchmark.evaluation_dataset(selected)
            for case in view.cases:
                if selected[case.id] is not None:
                    snippets = json.loads(case.sample.context)
                    self.assertEqual([item["id"] for item in snippets], selected[case.id])
                    for item in snippets:
                        self.assertEqual(item["content"], self.benchmark.artifacts[item["id"]].text)
                        self.assertEqual(set(item), {"id", "file", "content"})
                messages = baseline_eval.build_messages(prompt, case.sample)
                text = "\n".join(content for _, content in messages)
                self.assertNotIn(case.ground_truth.explanation, text)
                self.assertNotIn('"ground_truth"', text)
                self.assertIn(case.sample.source_code, text)

    def test_manifest_rejects_duplicate_missing_and_overlapping_artifacts(self):
        for problem in ("duplicate_id", "duplicate_file", "missing_ref", "overlap", "unsafe_path"):
            with self.subTest(problem=problem):
                data = self.benchmark.manifest.model_dump(mode="json")
                match problem:
                    case "duplicate_id":
                        data["artifacts"][1]["id"] = data["artifacts"][0]["id"]
                    case "duplicate_file":
                        data["artifacts"][1]["file"] = data["artifacts"][0]["file"]
                    case "missing_ref":
                        data["cases"][0]["relevant"].append("missing")
                    case "overlap":
                        data["cases"][0]["supplemental"].extend(data["cases"][0]["relevant"])
                    case "unsafe_path":
                        data["artifacts"][0]["file"] = "../settings.py"
                with self.assertRaises(ValueError):
                    ContextManifest.model_validate(data)

    def test_missing_file_fails_and_corpus_edits_change_identity(self):
        sandbox = self.folder / "benchmark"
        shutil.copytree(context_eval.EXERCISE_DIR / "corpus", sandbox / "corpus")
        shutil.copy(context_eval.EXERCISE_DIR / "context_dataset.json", sandbox)
        self.assertEqual(load_benchmark(sandbox).identity(), self.benchmark.identity())
        source = sandbox / "corpus" / "billing_routes.py"
        source.write_text(source.read_text(encoding="utf-8") + "\n# changed", encoding="utf-8")
        self.assertNotEqual(load_benchmark(sandbox).identity(), self.benchmark.identity())
        source.unlink()
        with self.assertRaisesRegex(ValueError, "Missing regular corpus file"):
            load_benchmark(sandbox)

    def test_context_reports_compare_with_invalid_and_failed_predictions(self):
        saved = []
        for mode in ("snippet", "relevant", "mixed"):
            output = self.folder / f"{mode}.json"
            adapter = Mock(side_effect=[VALID, ModelResponse("malformed"), TimeoutError(), VALID])
            with patch.object(context_eval, "ollama_invoker", return_value=adapter) as factory, redirect_stdout(io.StringIO()):
                self.assertEqual(context_eval.main([mode, "--output", str(output)]), 0)
            report = json.loads(output.read_bytes())
            self.assertEqual(factory.call_args.args[0], "gemma4:e2b")
            self.assertEqual(report["model_id"], "gemma4:e2b")
            self.assertEqual(report["provider"], "ollama")
            self.assertEqual(report["aggregate_metrics"]["invalid_responses"], 1)
            self.assertEqual(report["aggregate_metrics"]["execution_failures"], 1)
            self.assertEqual(len(adapter.call_args_list), 4)
            for case, call in zip(self.benchmark.manifest.cases, adapter.call_args_list, strict=True):
                self.assertEqual(call.args[0].source_code, case.sample.source_code)
            saved.append(compare_results.SavedReport.model_validate(report))
        for other in saved[1:]:
            mismatches, caveats = compare_results.check_compatibility(saved[0], other)
            self.assertEqual(mismatches, [])
            self.assertTrue(any("Execution configurations differ" in warning for warning in caveats))
            self.assertFalse(any("AWS" in warning for warning in caveats))

    def test_ollama_completion_preserves_token_usage_and_classifies(self):
        case = self.benchmark.evaluation_dataset(
            artifacts_for_mode(self.benchmark, "snippet")
        ).cases[0]
        token_usage = {"input_tokens": 20, "output_tokens": 10, "total_tokens": 30}
        with patch("langchain_ollama.ChatOllama") as chat:
            chat.return_value.invoke.return_value = Mock(
                text=VALID.text, usage_metadata=token_usage, response_metadata={"done_reason": "stop"},
            )
            result = baseline_eval.evaluate_case(case, context_eval.ollama_invoker("gemma4:e2b", "Prompt"))
        self.assertIsNotNone(result.prediction)
        self.assertEqual(result.token_usage, token_usage)


if __name__ == "__main__":
    unittest.main()
