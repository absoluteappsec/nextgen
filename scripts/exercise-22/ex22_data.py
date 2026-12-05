"""Reviewable datasets and calibration references for Exercise 22."""

import sys
from pathlib import Path
from typing import Annotated

from pydantic import Field, model_validator

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
sys.path.insert(0, str(SCRIPTS / "exercise-00a"))

from evaluation import Dataset, NonBlank, Prediction, StrictModel

FIXTURES = HERE / "fixtures"
SPLITS = {
    "development": FIXTURES / "development.json",
    "held-out": FIXTURES / "held_out.json",
    "regression": SCRIPTS / "exercise-00a/dataset.json",
}
Score = Annotated[int, Field(ge=0, le=2)]


class Scores(StrictModel):
    evidence_grounding: Score
    security_reasoning: Score
    completeness: Score
    remediation_relevance: Score | None


class CalibrationItem(StrictModel):
    id: NonBlank
    case_id: NonBlank
    prediction: Prediction
    expected: Scores
    reference: NonBlank


class Calibration(StrictModel):
    version: NonBlank
    responses: list[CalibrationItem] = Field(min_length=2)

    @model_validator(mode="after")
    def unique_ids(self):
        if len({row.id for row in self.responses}) != len(self.responses):
            raise ValueError("Duplicate calibration response ID")
        return self


def load_split(name):
    data = SPLITS[name].read_bytes()
    return Dataset.model_validate_json(data), data


def load_calibration(path=FIXTURES / "calibration.json"):
    calibration = Calibration.model_validate_json(path.read_bytes())
    dataset, _ = load_split("regression")
    cases = {case.id: case for case in dataset.cases}
    if any(item.case_id not in cases for item in calibration.responses):
        raise ValueError("Calibration references an unknown case")
    return calibration, cases
