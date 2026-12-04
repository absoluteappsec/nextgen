"""Use the existing Exercise 02 manifest and source files."""

import sys
from pathlib import Path

EXERCISE_DIR = Path(__file__).resolve().parent
sys.path[:0] = [
    str(EXERCISE_DIR.parent / "exercise-02"),
    str(EXERCISE_DIR.parent / "exercise-04"),
]

from context_data import Artifact, ContextBenchmark, ContextManifest

from source_reader import FixtureStore

CONTEXT_DIR = EXERCISE_DIR.parent / "exercise-02"


def load_fixture_store() -> tuple[ContextManifest, FixtureStore]:
    manifest = ContextManifest.model_validate_json((CONTEXT_DIR / "context_dataset.json").read_bytes())
    store = FixtureStore(
        CONTEXT_DIR / "corpus",
        "scripts/exercise-02/corpus",
        {item.id: item.file for item in manifest.artifacts},
    )
    return manifest, store


def load_course_fixtures() -> tuple[ContextBenchmark, FixtureStore]:
    manifest, store = load_fixture_store()
    artifacts = {}
    for entry in manifest.artifacts:
        # Use the bounded snapshot for all three modes and for the shared corpus fingerprint.
        _, snapshot = store.entries[entry.id]
        if snapshot.content is None:
            raise ValueError(f"Fixture {entry.id} is unavailable ({snapshot.error})")
        artifacts[entry.id] = Artifact(entry.id, entry.file, snapshot.content)
    return ContextBenchmark(manifest, artifacts), store
