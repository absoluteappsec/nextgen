import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from composition_analysis import Advisory, Deployment, FIXTURES, compare_version, run
from evaluation import ModelResponse


class CompositionTests(unittest.TestCase):
    def test_pep440_bounds_and_normalization(self):
        advisory = Advisory.model_validate_json((FIXTURES / "advisory.json").read_bytes())
        for version, expected in (("1.3.9", False), ("1.4", True), ("1.4.12", True), ("1.5.0", False)):
            with self.subTest(version=version):
                self.assertEqual(compare_version(
                    Deployment(id="worker", name="COURSE.demo_archive", version=version), advisory
                ), expected)
        with self.assertRaisesRegex(ValueError, "final releases"):
            compare_version(Deployment(id="worker", name=advisory.name, version="1.4rc1"), advisory)

    def test_context_does_not_change_confirmed_version_status(self):
        invocations = []

        def model(sample):
            candidate = sample.question.split()[2].rstrip(".")
            invocations.append(candidate)
            supported = candidate == "upload_worker"
            return ModelResponse(json.dumps({
                "candidate_id": candidate,
                "outcome": "supported" if supported else "unresolved",
                "explanation": "Fixture decision.",
                "evidence": [{"artifact": f"fixtures/{candidate}.txt", "start_line": 1, "end_line": 2}],
                "unresolved_assumptions": [] if supported else ["Whether the worker extracts uploads"],
            }))

        report = run(invoke=model)
        self.assertEqual(invocations, ["upload_worker", "worker_snapshot"])
        self.assertEqual(report["contextual_agreement"]["value"], 1)
        self.assertEqual(
            [(row["version_status"], row["contextual_exposure"]) for row in report["deployments"]],
            [("affected_version", "exposure_supported"), ("affected_version", "exposure_unresolved"),
             ("unaffected_version", "not_applicable")],
        )
        self.assertEqual(run()["deployments"][0]["contextual_exposure"], "not_run")

    def test_invalid_decision_leaves_version_match_intact(self):
        report = run(invoke=lambda _: ModelResponse("{}"))
        self.assertTrue(report["deployments"][0]["affected_range_match"])
        self.assertEqual(report["deployments"][0]["contextual_exposure"], "invalid_output")
        self.assertEqual(report["contextual_agreement"]["value"], 0)

    def test_advisory_alone_cannot_settle_application_exposure(self):
        def model(sample):
            return ModelResponse(json.dumps({
                "candidate_id": sample.question.split()[2].rstrip("."),
                "outcome": "supported", "explanation": "Only the advisory was cited.",
                "evidence": [{"artifact": "fixtures/advisory.json", "start_line": 1, "end_line": 2}],
                "unresolved_assumptions": [],
            }))

        self.assertEqual(run(invoke=model)["deployments"][0]["contextual_exposure"], "invalid_output")

    def test_advisory_requires_boolean_fictional_label(self):
        payload = json.loads((FIXTURES / "advisory.json").read_text(encoding="utf-8"))
        with self.assertRaises(ValidationError):
            Advisory.model_validate({**payload, "fictional": 1})

    def test_inconsistent_ground_truth_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / "fixtures"
            shutil.copytree(FIXTURES, folder)
            data = folder / "ground_truth.json"
            truth = json.loads(data.read_text(encoding="utf-8"))
            truth["updated_worker"]["contextual_exposure"] = "exposure_supported"
            data.write_text(json.dumps(truth), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "ground truth failed"):
                run(folder)


if __name__ == "__main__":
    unittest.main()
