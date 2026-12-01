from copy import deepcopy

import pytest
from garden_eval.risk_cohorts.service import execute, inspect, schema
from garden_eval.risk_cohorts.contracts import StageInputError


from conftest import value_at


BASE_INPUT = {
    "pairwise_checks": [
        {
            "query": "Q1",
            "region": "海岸",
            "before": {"rr": 0.5, "restricted": [], "returned": 2},
            "after": {"rr": 1.0, "restricted": [], "returned": 1},
        },
        {
            "query": "Q2",
            "region": "海岸",
            "before": {"rr": 0.5, "restricted": ["IV-import"], "returned": 2},
            "after": {"rr": 1.0, "restricted": [], "returned": 1},
        },
        {
            "query": "Q3",
            "region": "山麓",
            "before": {"rr": 1.0, "restricted": [], "returned": 1},
            "after": {"rr": 1.0, "restricted": [], "returned": 1},
        },
    ]
}


@pytest.fixture
def inputs():
    return deepcopy(BASE_INPUT)


def test_risk_cohorts_reference(inputs):
    payload = execute(inputs)
    assert value_at(payload, "region_review.海岸.gain") == 0.5
    assert value_at(payload, "region_review.山麓.scored") == 1


def test_empty_region_metrics_do_not_signal_a_positive_gain(inputs):
    amendment = {"pairwise_checks": []}
    inputs.update(amendment)
    payload = execute(inputs)
    assert value_at(payload, "region_review") == {}


def test_receipt_covers_only_relevant_fields(inputs):
    first = inspect(inputs)
    unrelated = {**inputs, "unused_field_from_other_stage": [8, 3, 1]}
    second = inspect(unrelated)
    assert first == second
    assert first["data"] == execute(inputs)
    assert len(first["input_sha256"]) == 64
    assert len(first["output_sha256"]) == 64
    assert first["stage"] == "risk_cohorts"


def test_schema_identifies_missing_inputs(inputs):
    del inputs["pairwise_checks"]
    with pytest.raises(StageInputError) as problem:
        inspect(inputs)
    assert problem.value.fields[0]["field"] == "pairwise_checks"
    assert "pairwise_checks" in schema()["required"]


def test_stage_observations_are_present_and_stable(inputs):
    stage_record = inspect(inputs)
    assert stage_record["observations"]
    assert stage_record["observations"] == inspect(inputs)["observations"]


def test_stage_never_mutates_the_request(inputs):
    pristine = deepcopy(inputs)
    first = execute(inputs)
    second = execute(inputs)
    assert inputs == pristine
    assert first == second
    assert first is not second
