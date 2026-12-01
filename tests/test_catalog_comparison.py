from copy import deepcopy

import pytest
from garden_eval.catalog_comparison.service import execute, inspect, schema
from garden_eval.catalog_comparison.contracts import StageInputError


from conftest import value_at


BASE_INPUT = {
    "plant_labels": {
        "Q1": {"positive": ["GR-1"], "banned": [], "region": "海岸"},
        "Q2": {"positive": ["IV-local"], "banned": ["IV-import"], "region": "海岸"},
        "Q3": {"positive": ["UL-9"], "banned": [], "region": "山麓"},
    },
    "control": {"Q1": ["X", "GR-1"], "Q2": ["IV-import", "IV-local"], "Q3": ["UL-9"]},
    "variant": {"Q1": ["GR-1"], "Q2": ["IV-local"], "Q3": ["UL-9"]},
    "max_rank": 3,
}


@pytest.fixture
def inputs():
    return deepcopy(BASE_INPUT)


def test_catalog_comparison_reference(inputs):
    payload = execute(inputs)
    assert value_at(payload, "pairwise_checks.0.before.rr") == 0.5
    assert value_at(payload, "pairwise_checks.1.before.restricted") == ["IV-import"]


def test_no_positive_labels_remain_unscored(inputs):
    amendment = {"plant_labels": {"Q3": {"positive": [], "banned": [], "region": "山麓"}}}
    inputs.update(amendment)
    payload = execute(inputs)
    assert value_at(payload, "pairwise_checks.0.after.rr") == None


def test_receipt_covers_only_relevant_fields(inputs):
    first = inspect(inputs)
    unrelated = {**inputs, "unused_field_from_other_stage": [8, 3, 1]}
    second = inspect(unrelated)
    assert first == second
    assert first["data"] == execute(inputs)
    assert len(first["input_sha256"]) == 64
    assert len(first["output_sha256"]) == 64
    assert first["stage"] == "catalog_comparison"


def test_schema_identifies_missing_inputs(inputs):
    del inputs["plant_labels"]
    with pytest.raises(StageInputError) as problem:
        inspect(inputs)
    assert problem.value.fields[0]["field"] == "plant_labels"
    assert "plant_labels" in schema()["required"]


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
