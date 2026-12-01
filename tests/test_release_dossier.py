from copy import deepcopy

import pytest
from garden_eval.release_dossier.service import execute, inspect, schema
from garden_eval.release_dossier.contracts import StageInputError


from conftest import value_at


BASE_INPUT = {
    "region_review": {
        "山麓": {"gain": 0.0, "scored": 1, "unscored": 0, "flags": []},
        "海岸": {"gain": 0.5, "scored": 2, "unscored": 0, "flags": []},
    },
    "changed_index": "nursery-34",
    "min_region_gain": 0,
    "max_restricted": 0,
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
    ],
}


@pytest.fixture
def inputs():
    return deepcopy(BASE_INPUT)


def test_release_dossier_reference(inputs):
    payload = execute(inputs)
    assert value_at(payload, "decision") == "SIGN_PLANT_CATALOG"
    assert value_at(payload, "version") == "nursery-34"
    assert value_at(payload, "restricted") == []


def test_restricted_item_takes_precedence_over_a_region_gain(inputs):
    amendment = {
        "max_restricted": 0,
        "region_review": {"海岸": {"gain": 0.8, "flags": ["Q2 / IV-import"]}},
    }
    inputs.update(amendment)
    payload = execute(inputs)
    assert value_at(payload, "decision") == "RETURN_CATALOG_FOR_REVIEW"
    assert value_at(payload, "reasons") == ["RESTRICTED_ITEM_EXPOSED"]


def test_release_dossier_is_named_for_the_index_under_review(inputs):
    amendment = {"changed_index": "nursery-35"}
    inputs.update(amendment)
    payload = execute(inputs)
    assert value_at(payload, "version") == "nursery-35"


def test_receipt_covers_only_relevant_fields(inputs):
    first = inspect(inputs)
    unrelated = {**inputs, "unused_field_from_other_stage": [8, 3, 1]}
    second = inspect(unrelated)
    assert first == second
    assert first["data"] == execute(inputs)
    assert len(first["input_sha256"]) == 64
    assert len(first["output_sha256"]) == 64
    assert first["stage"] == "release_dossier"


def test_schema_identifies_missing_inputs(inputs):
    del inputs["region_review"]
    with pytest.raises(StageInputError) as problem:
        inspect(inputs)
    assert problem.value.fields[0]["field"] == "region_review"
    assert "region_review" in schema()["required"]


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
