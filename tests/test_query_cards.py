from copy import deepcopy

import pytest
from garden_eval.query_cards.service import execute, inspect, schema
from garden_eval.query_cards.contracts import StageInputError


from conftest import value_at


BASE_INPUT = {
    "cards": [
        {"key": "Q1", "term": "花叶", "region": "海岸"},
        {"key": "Q2", "term": "常春藤", "region": "海岸"},
        {"key": "Q3", "term": "白榆", "region": "山麓"},
    ]
}


@pytest.fixture
def inputs():
    return deepcopy(BASE_INPUT)


def test_query_cards_reference(inputs):
    payload = execute(inputs)
    assert value_at(payload, "canonical_cards.1.term") == "常春藤"


def test_same_vernacular_name_is_independent_per_region(inputs):
    amendment = {
        "cards": [
            {"key": "A", "term": "藤", "region": "海岸"},
            {"key": "B", "term": "藤", "region": "山麓"},
        ]
    }
    inputs.update(amendment)
    payload = execute(inputs)
    assert value_at(payload, "canonical_cards.1.region") == "山麓"


def test_receipt_covers_only_relevant_fields(inputs):
    first = inspect(inputs)
    unrelated = {**inputs, "unused_field_from_other_stage": [8, 3, 1]}
    second = inspect(unrelated)
    assert first == second
    assert first["data"] == execute(inputs)
    assert len(first["input_sha256"]) == 64
    assert len(first["output_sha256"]) == 64
    assert first["stage"] == "query_cards"


def test_schema_identifies_missing_inputs(inputs):
    del inputs["cards"]
    with pytest.raises(StageInputError) as problem:
        inspect(inputs)
    assert problem.value.fields[0]["field"] == "cards"
    assert "cards" in schema()["required"]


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
