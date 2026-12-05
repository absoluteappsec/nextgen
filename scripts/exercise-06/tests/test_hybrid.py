import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sca_deterministic_few_shot import FIXTURES, benchmark, discover, inspect_source, load_fixture, main
from course_evidence import numbered
from evaluation import ModelResponse


def fixture_decision(sample):
    candidate_id = sample.question.split()[4].rstrip(".")
    vulnerable = candidate_id in ("case_a", "case_d")
    line = {"case_a": 4, "case_b": 3, "case_c": 5, "case_d": 4}[candidate_id]
    return ModelResponse(json.dumps({
        "candidate_id": candidate_id, "outcome": "supported" if vulnerable else "rejected",
        "explanation": "Offline fixture response.",
        "evidence": [{"artifact": f"fixtures/{candidate_id}.py", "start_line": line, "end_line": line}],
        "unresolved_assumptions": [],
    }), token_usage={"input_tokens": 30, "output_tokens": 20, "total_tokens": 50})


class HybridTests(unittest.TestCase):
    def test_cli_uses_one_selected_model_for_both_strategies(self):
        for args, model_id in (
            ([], "us.amazon.nova-2-lite-v1:0"),
            (["--model-id", "eu.amazon.nova-2-lite-v1:0"], "eu.amazon.nova-2-lite-v1:0"),
        ):
            with self.subTest(model_id=model_id):
                invoke = Mock(side_effect=fixture_decision)
                with patch("sca_deterministic_few_shot.bedrock_invoker", return_value=invoke) as factory:
                    with redirect_stdout(StringIO()) as output:
                        self.assertEqual(main(args), 0)
                self.assertEqual(factory.call_count, 1)
                self.assertEqual(factory.call_args.args[0], model_id)
                self.assertEqual(factory.call_args.kwargs["max_tokens"], 512)
                self.assertEqual(invoke.call_count, 7)
                self.assertEqual(json.loads(output.getvalue())["model"]["id"], model_id)

    def test_only_complete_decisions_can_use_a_single_json_fence(self):
        for prefix, stop_reason, outcome in (
            ("", "end_turn", "TP"),
            ("Here is the answer:\n", "end_turn", "invalid_output"),
            ("", "max_tokens", "invalid_output"),
        ):
            with self.subTest(prefix=prefix, stop_reason=stop_reason):
                def model(sample):
                    decision = fixture_decision(sample)
                    return ModelResponse(prefix + "```json\n" + decision.text + "\n```", stop_reason=stop_reason)

                report = benchmark(*load_fixture(), invoke=model)
                row = report["strategies"]["direct"]["cases"][0]
                self.assertEqual(row["outcome"], outcome)

    def test_ast_records_exact_multiline_call_without_executing_source(self):
        source = "raise RuntimeError('do not execute')\ncursor.execute(\n    query, parameters\n)\n"
        candidates = discover(source, "example.py")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["location"], {"artifact": "example.py", "start_line": 2, "end_line": 4})
        self.assertIn("query, parameters", candidates[0]["snippet"])

    def test_discovery_excludes_unsupported_operations(self):
        source = "db.execute(query)\nmethod = cursor.execute\nmethod(query)\ncursor.executemany(query, values)"
        self.assertEqual(discover(source, "example.py"), [])
        self.assertEqual(inspect_source("cursor.execute(", "broken.py")["status"], "execution_failure")

    def test_unicode_source_keeps_ast_and_evidence_lines_aligned(self):
        source = 'label = "a\u2028b"\nentrée = cursor.execute("café")\n'
        candidate, = discover(source, "example.py")
        self.assertEqual(candidate["snippet"], 'cursor.execute("café")')
        self.assertEqual(candidate["location"]["start_line"], 2)
        self.assertIn('\n2: entrée =', numbered(source))

    def test_end_to_end_recall_includes_discovery_miss(self):
        data, locations = load_fixture()
        report = benchmark(data, locations, fixture_decision)
        self.assertEqual(report["candidate_completeness"]["value"], 0.75)
        direct = report["strategies"]["direct"]["metrics"]
        hybrid = report["strategies"]["hybrid"]["metrics"]
        self.assertEqual(direct["end_to_end_recall"]["value"], 1.0)
        self.assertEqual(hybrid["recall_on_classified_cases"]["value"], 1.0)
        self.assertEqual(hybrid["end_to_end_recall"]["value"], 0.5)
        self.assertEqual(hybrid["missed_vulnerabilities"], ["case_d"])
        self.assertEqual(hybrid["model_calls"], 3)
        row = report["strategies"]["hybrid"]["cases"][0]
        self.assertTrue(row["cites_annotated_operation"])
        self.assertEqual(row["review"]["token_usage"]["total_tokens"], 50)

    def test_invalid_citation_and_provider_failure_are_counted(self):
        def broken(sample):
            if "case_a." in sample.question:
                decision = json.loads(fixture_decision(sample).text)
                decision["evidence"][0]["end_line"] = 999
                return ModelResponse(json.dumps(decision))
            if "case_d." in sample.question:
                raise TimeoutError("private provider data")
            return fixture_decision(sample)

        report = benchmark(*load_fixture(), invoke=broken)
        metrics = report["strategies"]["direct"]["metrics"]
        self.assertEqual(metrics["outcomes"]["invalid_output"], 1)
        self.assertEqual(metrics["outcomes"]["execution_failure"], 1)
        self.assertEqual(metrics["end_to_end_recall"]["value"], 0)

    def test_right_label_with_unrelated_line_does_not_count_as_cited_detection(self):
        def model(sample):
            decision = json.loads(fixture_decision(sample).text)
            decision["evidence"][0].update(start_line=1, end_line=1)
            return ModelResponse(json.dumps(decision))

        metrics = benchmark(*load_fixture(), invoke=model)["strategies"]["direct"]["metrics"]
        self.assertEqual(metrics["end_to_end_recall"]["value"], 1.0)
        self.assertEqual(metrics["end_to_end_recall_with_operation_citation"]["value"], 0.0)

    def test_ground_truth_line_must_name_a_call(self):
        with tempfile.TemporaryDirectory() as temporary:
            fixture = Path(temporary) / "fixtures"
            shutil.copytree(FIXTURES, fixture)
            manifest = fixture / "ground_truth.json"
            content = json.loads(manifest.read_text(encoding="utf-8"))
            content["cases"][0]["line"] = 2
            manifest.write_text(json.dumps(content), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "No call"):
                load_fixture(fixture)


if __name__ == "__main__":
    unittest.main()
