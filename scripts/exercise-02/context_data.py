"""Load a small, fixed artifact corpus and build benchmark views from it."""

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

EXERCISE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EXERCISE_DIR.parent / "exercise-00a"))

from evaluation import Case, Dataset, StrictModel


class ArtifactFile(StrictModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]*$")
    file: str = Field(pattern=r"^[a-z0-9_-]+\.(py|md)$")


class ContextCase(Case):
    relevant: list[str] = Field(min_length=1)
    supplemental: list[str] = Field(min_length=1)


class ContextManifest(Dataset):
    artifacts: list[ArtifactFile] = Field(min_length=1)
    cases: list[ContextCase] = Field(min_length=1)

    @model_validator(mode="after")
    def check_artifact_references(self) -> Self:
        ids = {entry.id for entry in self.artifacts}
        if len(ids) != len(self.artifacts) or len({entry.file for entry in self.artifacts}) != len(self.artifacts):
            raise ValueError("Artifact IDs and filenames must each be unique")
        for case in self.cases:
            refs = [*case.relevant, *case.supplemental]
            if len(refs) != len(set(refs)) or not set(refs) <= ids:
                raise ValueError(f"{case.id} must reference unique, known artifacts")
            if case.sample.context is not None or case.sample.question is not None:
                raise ValueError(f"{case.id} must specify only initial source and assumptions")
        return self


@dataclass(frozen=True)
class Artifact:
    id: str
    file: str
    text: str

    @property
    def search_text(self) -> str:
        return f"{self.file}\n{self.text}"


@dataclass(frozen=True)
class ContextBenchmark:
    manifest: ContextManifest
    artifacts: dict[str, Artifact]

    def identity(self, questions=None) -> bytes:
        # Hash the whole experiment, regardless of which artifacts the model sees.
        return json.dumps({
            "manifest": self.manifest.model_dump(mode="json"),
            "corpus": {name: artifact.text for name, artifact in self.artifacts.items()},
            "questions": questions,
        }, sort_keys=True).encode("utf-8")

    def sample_context(self, ids: list[str]) -> str:
        return json.dumps([
            {"id": name, "file": self.artifacts[name].file, "content": self.artifacts[name].text}
            for name in ids
        ], ensure_ascii=False, indent=2)

    def evaluation_dataset(
        self, artifact_ids_by_case: dict[str, list[str] | None], questions: dict[str, str] | None = None,
    ) -> Dataset:
        cases = []
        for case in self.manifest.cases:
            if questions is not None and case.id not in questions:
                continue
            ids = artifact_ids_by_case[case.id]
            sample = case.sample.model_copy(update={
                "context": self.sample_context(ids) if ids is not None else None,
                "question": questions[case.id] if questions is not None else None,
            })
            cases.append(Case(
                id=case.id, description=case.description, sample=sample, ground_truth=case.ground_truth,
            ))
        return Dataset(version=self.manifest.version, cases=cases)


def load_benchmark(directory: Path = EXERCISE_DIR) -> ContextBenchmark:
    manifest = ContextManifest.model_validate_json((directory / "context_dataset.json").read_bytes())
    corpus = directory / "corpus"
    if corpus.resolve() != directory.resolve() / "corpus":
        raise ValueError("The corpus must be inside the benchmark directory")
    artifacts = {}
    for entry in manifest.artifacts:
        path = corpus / entry.file
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing regular corpus file: {entry.file}")
        content = path.read_text(encoding="utf-8")
        if not content.strip():
            raise ValueError(f"Empty corpus file: {entry.file}")
        artifacts[entry.id] = Artifact(entry.id, entry.file, content)
    return ContextBenchmark(manifest, artifacts)


def artifacts_for_mode(benchmark: ContextBenchmark, mode: str) -> dict[str, list[str] | None]:
    cases = benchmark.manifest.cases
    if mode == "snippet":
        return {case.id: None for case in cases}
    if mode == "relevant":
        return {case.id: list(case.relevant) for case in cases}
    if mode == "mixed":
        return {case.id: case.relevant + case.supplemental for case in cases}
    raise ValueError(f"Unknown context mode: {mode}")
