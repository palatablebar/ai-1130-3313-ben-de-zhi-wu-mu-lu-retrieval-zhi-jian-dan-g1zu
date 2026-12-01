from copy import deepcopy

import pytest
from garden_eval.taxon_judgment.service import execute, inspect, schema
from garden_eval.taxon_judgment.contracts import StageInputError


from conftest import value_at


BASE_INPUT = {
    "canonical_cards": [
        {"q": "Q1", "term": "花叶", "region": "海岸"},
        {"q": "Q2", "term": "常春藤", "region": "海岸"},
        {"q": "Q3", "term": "白榆", "region": "山麓"},
    ],
    "judgments": [
        {"term": "花叶", "region": "海岸", "item": "GR-1", "legal": True, "as_at": 2},
        {"term": "常春藤", "region": "海岸", "item": "IV-local", "legal": True, "as_at": 2},
        {"term": "常春藤", "region": "海岸", "item": "IV-import", "legal": False, "as_at": 2},
        {"term": "白榆", "region": "山麓", "item": "UL-9", "legal": True, "as_at": 5},
    ],
    "frozen_day": 8,
}


@pytest.fixture
def inputs():
    return deepcopy(BASE_INPUT)


def test_taxon_judgment_reference(inputs):
    payload = execute(inputs)
    assert value_at(payload, "plant_labels.Q2.banned") == ["IV-import"]
    assert value_at(payload, "plant_labels.Q3.positive") == ["UL-9"]


def test_future_taxonomy_update_does_not_regrade_frozen_query(inputs):
    amendment = {"frozen_day": 4}
    inputs.update(amendment)
    payload = execute(inputs)
    assert value_at(payload, "plant_labels.Q3.positive") == []


def test_receipt_covers_only_relevant_fields(inputs):
    first = inspect(inputs)
    unrelated = {**inputs, "unused_field_from_other_stage": [8, 3, 1]}
    second = inspect(unrelated)
    assert first == second
    assert first["data"] == execute(inputs)
    assert len(first["input_sha256"]) == 64
    assert len(first["output_sha256"]) == 64
    assert first["stage"] == "taxon_judgment"


def test_schema_identifies_missing_inputs(inputs):
    del inputs["canonical_cards"]
    with pytest.raises(StageInputError) as problem:
        inspect(inputs)
    assert problem.value.fields[0]["field"] == "canonical_cards"
    assert "canonical_cards" in schema()["required"]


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
