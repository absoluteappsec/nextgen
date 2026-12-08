"""Compare fictional advisory version matches with application exposure."""

import argparse
import json
import sys
from pathlib import Path
from typing import Literal

from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import Version
from pydantic import Field, TypeAdapter, field_validator

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from course_evidence import DECISION_FORMAT, numbered, review
from baseline_eval import DEFAULT_MODEL, chat_model_id, chat_provider, chat_invoker
from evaluation import NonBlank, Sample, StrictModel, rate

FIXTURES = HERE / "fixtures"
PROMPT = """Assess application exposure to the supplied fictional advisory. The caller already
checked the version range. Trace application usage, configuration, and each advisory
prerequisite. Supported means the supplied deployment evidence supports exposure to this
advisory. Rejected requires affirmative evidence against the exposure hypothesis.
If routing, usage, or controls are missing, leave the decision unresolved. Absence
of a matching call in a partial snapshot does not establish unreachability.
Use the numbered advisory and usage excerpts. Keep exposure distinct from exploitability.
""" + DECISION_FORMAT


class Advisory(StrictModel):
    fictional: bool
    id: NonBlank
    ecosystem: Literal["pypi"]
    name: NonBlank
    affected: NonBlank
    prerequisites: NonBlank

    @field_validator("fictional")
    @classmethod
    def require_fictional(cls, value):
        if not value:
            raise ValueError("Only fictional advisories belong in this exercise")
        return value


class Deployment(StrictModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    name: NonBlank
    version: NonBlank


class Manifest(StrictModel):
    ecosystem: Literal["pypi"]
    deployments: list[Deployment] = Field(min_length=1)


class Expected(StrictModel):
    version_status: Literal["affected_version", "unaffected_version"]
    contextual_exposure: Literal["exposure_supported", "exposure_unresolved", "not_applicable"]
    reason: NonBlank


def compare_version(deployment, advisory):
    name = canonicalize_name(deployment.name, validate=True)
    if name != canonicalize_name(advisory.name, validate=True):
        raise ValueError("The fixture deployment must name the advisory package")
    version = Version(deployment.version)
    if version.is_prerelease or version.is_devrelease:
        raise ValueError("This lesson covers final releases only")
    return SpecifierSet(advisory.affected).contains(version, prereleases=False)


def run(folder=FIXTURES, invoke=None):
    manifest = Manifest.model_validate_json((folder / "manifest.json").read_bytes())
    advisory_text = (folder / "advisory.json").read_text(encoding="utf-8")
    advisory = Advisory.model_validate_json(advisory_text)
    truth = TypeAdapter(dict[str, Expected]).validate_json((folder / "ground_truth.json").read_bytes())
    ids = [item.id for item in manifest.deployments]
    if len(ids) != len(set(ids)) or set(ids) != truth.keys():
        raise ValueError("Manifest and ground truth must have the same unique deployment IDs")

    rows = []
    for index, deployment in enumerate(manifest.deployments):
        affected = compare_version(deployment, advisory)
        version_status = "affected_version" if affected else "unaffected_version"
        expected = truth[deployment.id]
        if expected.version_status != version_status or affected == (expected.contextual_exposure == "not_applicable"):
            raise ValueError(f"Version assertion or contextual ground truth failed for {deployment.id}")
        usage_id = f"fixtures/{deployment.id}.txt"
        excerpts = {
            "fixtures/advisory.json": advisory_text,
            usage_id: (folder / f"{deployment.id}.txt").read_text(encoding="utf-8"),
        }
        row = {
            "deployment": deployment.id,
            "dependency": {"ecosystem": manifest.ecosystem, "name": canonicalize_name(deployment.name),
                           "version": deployment.version, "source": f"fixtures/manifest.json#/deployments/{index}"},
            "advisory": {"id": advisory.id, "fictional": advisory.fictional,
                         "range": advisory.affected, "source": "fixtures/advisory.json"},
            "version_status": version_status,
            "affected_range_match": affected,
            "version_assertion": "passed",
            "contextual_exposure": "not_run" if affected else "not_applicable",
            "usage_source": usage_id,
            "ground_truth": expected.model_dump(),
        }
        if affected and invoke is not None:
            sample = Sample(
                assumptions=f"Python determined {deployment.name} {deployment.version} is in the fictional affected range.",
                source_code=numbered(excerpts[usage_id]),
                question=f"Assess candidate {deployment.id}. Cite the usage as {usage_id} and the "
                         "advisory as fixtures/advisory.json.",
                context=numbered(advisory_text),
            )
            result = review(invoke, sample, deployment.id, excerpts, required_artifact=usage_id)
            row["review"] = result
            row["contextual_exposure"] = ("exposure_" + result["decision"]["outcome"]
                                          if result["decision"] else result["status"])
            row["contextual_match"] = row["contextual_exposure"] == expected.contextual_exposure
        rows.append(row)
    report = {"deployments": rows}
    if invoke is not None:
        assessed = [row for row in rows if row["affected_range_match"]]
        report["contextual_agreement"] = rate(sum(row["contextual_match"] for row in assessed), len(assessed))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="store_true", help="Compare model interpretations to the local key")
    parser.add_argument("--model-id", default=chat_model_id(DEFAULT_MODEL))
    args = parser.parse_args(argv)
    invoke = chat_invoker(args.model_id, PROMPT) if args.model else None
    report = run(invoke=invoke)
    if invoke is not None:
        report["model_id"] = args.model_id
        report["provider"] = chat_provider()
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
