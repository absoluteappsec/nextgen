import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from langchain_core.embeddings import Embeddings
from ollama import ResponseError

SCRIPT_DIR = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SCRIPT_DIR), str(SCRIPT_DIR.parent / "exercise-01")]

import retrieval_eval as retrieval
import compare_results
from context_data import Artifact, load_benchmark
from evaluation import ModelResponse

VALID = ModelResponse('{"is_vulnerable":false,"vulnerability_type":null,"reason":"Mocked analysis."}')


class OrderedEmbeddings(Embeddings):
    """A deterministic test double for the real FAISS adapter."""

    def __init__(self):
        self.documents = []
        self.queries = []

    def embed_documents(self, texts):
        self.documents.extend(texts)
        return [[float(index), 0.0] for index in range(len(texts))]

    def embed_query(self, text):
        self.queries.append(text)
        return [0.0, 0.0]


class RetrievalEvaluationTest(unittest.TestCase):
    def setUp(self):
        self.benchmark = load_benchmark()
        self.artifacts = list(self.benchmark.artifacts.values())
        self.questions = retrieval.load_questions(retrieval.QUESTION_FILE, self.benchmark)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def test_lexical_retrieval_respects_budget_order_and_zero_matches(self):
        artifacts = [
            Artifact("z-route", "route.py", "invoice invoice route"),
            Artifact("a-route", "route.py", "invoice route"),
            Artifact("general", "general.txt", "invoice only"),
        ]
        for ordered in (artifacts, list(reversed(artifacts))):
            search = retrieval.lexical_search(ordered)
            self.assertEqual(search("Where is the INVOICE route?", 2), ["a-route", "z-route"])
            self.assertEqual(search("unmatched", 2), [])

    def test_retrieval_metrics_with_duplicates_and_zero_denominators(self):
        result = retrieval.score_retrieval(["a", "b"], ["a", "c", "d"])
        self.assertEqual(result["relevant_retrieved"], ["a"])
        self.assertEqual(result["relevant_missed"], ["c", "d"])
        self.assertEqual(result["precision"]["value"], 0.5)
        self.assertAlmostEqual(result["recall"]["value"], 1 / 3)
        self.assertIsNone(retrieval.score_retrieval([], ["a"])["precision"]["value"])
        self.assertEqual(retrieval.score_retrieval([], ["a"])["recall"]["value"], 0)
        self.assertIsNone(retrieval.score_retrieval(["a"], [])["recall"]["value"])
        for retrieved, expected in ((["a", "a"], ["a"]), (["a"], ["a", "a"])):
            with self.assertRaises(ValueError):
                retrieval.score_retrieval(retrieved, expected)

    def test_question_validation_rejects_unknown_and_duplicate_artifacts(self):
        data = [question.model_dump(mode="json") for question in self.questions]
        file = self.folder / "questions.json"
        for refs in (["missing"], ["billing-routes", "billing-routes"]):
            with self.subTest(refs=refs):
                data[0]["expected_artifacts"] = refs
                file.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    retrieval.load_questions(file, self.benchmark)

    def test_real_faiss_with_mocked_embeddings_carries_stable_ids(self):
        embeddings = OrderedEmbeddings()
        search = retrieval.semantic_search(self.artifacts, embeddings)
        self.assertEqual(search(self.questions[0].text, 2), [item.id for item in self.artifacts[:2]])
        self.assertEqual(embeddings.documents, [item.search_text for item in self.artifacts])
        self.assertEqual(embeddings.queries, [self.questions[0].text])

    def test_lexical_preview_makes_no_embedding_or_model_calls(self):
        output = self.folder / "preview"
        with patch.object(retrieval, "semantic_search") as semantic, patch.object(
            retrieval, "ollama_invoker"
        ) as model, redirect_stdout(io.StringIO()):
            self.assertEqual(retrieval.main(["--lexical-only", "--output-dir", str(output)]), 0)
        semantic.assert_not_called()
        model.assert_not_called()
        self.assertEqual(sorted(path.name for path in output.iterdir()), ["retrieval.json"])

    def test_search_only_receives_question_and_budget(self):
        search = Mock(return_value=[self.artifacts[0].id])
        result = retrieval.run_strategy(Mock(return_value=search), self.artifacts, self.questions, 1)
        self.assertEqual([call.args for call in search.call_args_list], [(item.text, 1) for item in self.questions])
        self.assertEqual(len(result["questions"]), 2)
        corrupt = retrieval.run_strategy(lambda _: lambda query, k: ["nonexistent"], self.artifacts, self.questions, 1)
        self.assertTrue(all(row["error"]["stage"] == "search" for row in corrupt["questions"]))
        self.assertTrue(all(row["metrics"] is None for row in corrupt["questions"]))

    def test_ollama_query_error_records_type_and_elapsed_time(self):
        missing_model = ResponseError("model not found", status_code=404)
        report = retrieval.run_strategy(
            lambda _: Mock(side_effect=missing_model), self.artifacts, self.questions, 2,
        )
        for row in report["questions"]:
            self.assertEqual(row["error"]["type"], "ResponseError")
            self.assertGreaterEqual(row["retrieval_seconds"], 0)
            self.assertIsNone(row["metrics"])
        with redirect_stdout(io.StringIO()) as output:
            retrieval.print_retrieval("semantic", report)
        self.assertIn("search failed in", output.getvalue())
        self.assertIn("ResponseError", output.getvalue())

    def test_comparable_downstream_reports_and_model_inputs(self):
        output = self.folder / "complete"
        embeddings = OrderedEmbeddings()
        adapter = Mock(side_effect=[VALID, ModelResponse("invalid"), VALID, TimeoutError()])
        create_search = retrieval.semantic_search
        with patch.object(
            retrieval, "semantic_search", side_effect=lambda artifacts: create_search(artifacts, embeddings)
        ), patch.object(retrieval, "ollama_invoker", return_value=adapter), redirect_stdout(io.StringIO()):
            self.assertEqual(retrieval.main(["--output-dir", str(output)]), 0)

        runs = [
            json.loads((output / f"{method}-analysis.json").read_bytes()) for method in ("lexical", "semantic")
        ]
        first, second = [compare_results.SavedReport.model_validate(run) for run in runs]
        mismatches, warnings = compare_results.check_compatibility(first, second)
        self.assertEqual(mismatches, [])
        self.assertFalse(any("AWS" in warning for warning in warnings))
        self.assertEqual(first.model_id, "gemma4:e2b")
        self.assertEqual(first.provider, "ollama")
        self.assertEqual(first.prompt, second.prompt)
        self.assertEqual(first.inference_configuration, second.inference_configuration)
        self.assertEqual(first.case_keys, second.case_keys)
        self.assertEqual(runs[0]["aggregate_metrics"]["invalid_responses"], 1)
        self.assertEqual(runs[1]["aggregate_metrics"]["execution_failures"], 1)
        for case, call in zip(first.runs[0].cases * 2, adapter.call_args_list, strict=True):
            sample = call.args[0]
            text = baseline_message(sample)
            self.assertNotIn(case.ground_truth.explanation, text)
            self.assertIn(sample.question, text)
            self.assertFalse({"expected_artifacts", "ground_truth"} & set(json.loads(sample.context)[0]))

    def test_failed_index_skips_model_for_that_strategy_and_reports_failure(self):
        output = self.folder / "index-failed"
        adapter = Mock(return_value=VALID)
        with patch.object(retrieval, "semantic_search", side_effect=TimeoutError()), patch.object(
            retrieval, "ollama_invoker", return_value=adapter
        ), redirect_stdout(io.StringIO()):
            self.assertEqual(retrieval.main(["--output-dir", str(output)]), 1)
        self.assertEqual(adapter.call_count, len(self.questions))
        retrieval_report = json.loads((output / "retrieval.json").read_bytes())
        self.assertTrue(all(row["metrics"] is None for row in retrieval_report["strategies"]["semantic"]["questions"]))
        analysis_report = json.loads((output / "semantic-analysis.json").read_bytes())
        self.assertEqual(analysis_report["aggregate_metrics"]["execution_failures"], len(self.questions))
        self.assertEqual(analysis_report["aggregate_metrics"]["true_negatives"], 0)


def baseline_message(sample):
    from baseline_eval import build_messages

    return build_messages("Mocked system prompt", sample)[1][1]


if __name__ == "__main__":
    unittest.main()
