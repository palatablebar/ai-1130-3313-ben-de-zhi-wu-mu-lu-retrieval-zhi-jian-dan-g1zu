from copy import deepcopy
import json

import pytest

from garden_eval.receipt import digest
from garden_eval.retest_desk import service
from garden_eval.retest_desk.contracts import StageInputError
from garden_eval.workflow import DESKS, WorkflowError, probe


def first_screen(variant, query, max_rank=3):
    return list(dict.fromkeys(variant.get(query, [])))[:max_rank]


def ticket_of(shift, region, query):
    return "RT-" + digest({"query": query, "region": region, "shift": shift})[:12]


def check(query, region, before_rr, after_rr):
    return {
        "query": query,
        "region": region,
        "before": {"rr": before_rr, "restricted": [], "returned": 2},
        "after": {"rr": after_rr, "restricted": [], "returned": 3},
    }


@pytest.fixture
def desk_case():
    return {
        "pairwise_checks": [
            check("Q1", "海岸", 0.5, 0),  # 首个合规命中跌出首屏：急单
            check("Q2", "海岸", 0.5, 0.25),  # 名次下滑：普通退步
            check("Q3", "山麓", 1.0, 0.5),  # 名次下滑：普通退步
            check("Q4", "山麓", 1.0, 1.0),  # 未退步
        ],
        "variant": {
            "Q1": ["X", "Y", "Z"],
            "Q2": ["A", "IV-local", "B"],
            "Q3": ["C", "UL-9", "D"],
            "Q4": ["UL-9"],
        },
        "max_rank": 3,
        "changed_index": "nursery-35",
        "shift": "S-104",
        "quota": 2,
        "shift_log": [
            {"shift": "S-102", "query": "Q3", "region": "山麓", "ticket": "RT-hist-q3"},
            {"shift": "S-103", "query": "Q8", "region": "山麓", "ticket": "RT-hist-q8"},
        ],
        "retest_archive": [],
    }


def board_of(values):
    return service.execute(values)["retest_board"]


def test_regressed_queries_receive_traceable_tickets(desk_case):
    board = board_of(desk_case)
    assert [row["query"] for row in board["orders"]] == ["Q1", "Q2"]
    for row in board["orders"]:
        assert row["ticket"].startswith("RT-")
        assert row["shift"] == "S-104"
        assert row["index"] == "nursery-35"
        assert row["region"] and row["screen_sha256"]
    assert board["quota"] == {"limit": 2, "reused": 0, "issued": 2, "remaining": 0}
    assert [row["query"] for row in board["deferred"]] == ["Q3"]
    assert board["deferred"][0]["hold"] == "QUOTA_EXHAUSTED"


def test_urgent_first_screen_loss_wins_the_last_slot(desk_case):
    desk_case["quota"] = 1
    board = board_of(desk_case)
    assert [row["query"] for row in board["orders"]] == ["Q1"]
    assert board["orders"][0]["priority"] == "URGENT"
    assert board["orders"][0]["reason"] == "FIRST_SCREEN_LOST"
    assert {row["query"] for row in board["deferred"]} == {"Q2", "Q3"}


def test_starved_region_is_served_ahead_of_routine_regions(desk_case):
    desk_case["pairwise_checks"] = [
        check("Q2", "海岸", 0.5, 0.25),  # 海岸连续两班未派单
        check("Q3", "山麓", 1.0, 0.5),  # 山麓上一班刚派过
    ]
    desk_case["quota"] = 1
    board = board_of(desk_case)
    assert board["starvation"] == {"海岸": 2, "山麓": 0}
    assert [row["query"] for row in board["orders"]] == ["Q2"]
    assert board["orders"][0]["starvation"] == 2


def test_deferred_region_gets_its_chance_next_shift(desk_case):
    desk_case["pairwise_checks"] = [check("Q2", "海岸", 0.5, 0.25), check("Q3", "山麓", 1.0, 0.5)]
    desk_case["quota"] = 1
    first = board_of(desk_case)
    assert [row["query"] for row in first["orders"]] == ["Q2"]
    # 下一班：山麓连续未派单，反超刚派过的海岸
    desk_case["shift"] = "S-105"
    desk_case["shift_log"] += first["shift_log_append"]
    second = board_of(desk_case)
    assert second["starvation"] == {"海岸": 0, "山麓": 1}
    assert [row["query"] for row in second["orders"] if not row["reused"]] == ["Q3"]


def test_same_shift_rerun_reuses_tickets_without_double_spending_quota(desk_case):
    first = board_of(desk_case)
    desk_case["shift_log"] += first["shift_log_append"]
    second = board_of(desk_case)
    assert second["quota"] == {"limit": 2, "reused": 2, "issued": 0, "remaining": 0}
    assert second["shift_log_append"] == []
    carried = {(row["query"], row["ticket"]) for row in second["orders"]}
    assert carried == {("Q1", ticket_of("S-104", "海岸", "Q1")), ("Q2", ticket_of("S-104", "海岸", "Q2"))}
    assert all(row["reused"] for row in second["orders"])
    # 名额有剩余时同班重跑可为新候选补单，已派工单仍只核销一次
    desk_case["quota"] = 3
    third = board_of(desk_case)
    assert third["quota"] == {"limit": 3, "reused": 2, "issued": 1, "remaining": 0}
    assert [row["query"] for row in third["orders"] if not row["reused"]] == ["Q3"]


def test_same_named_queries_in_different_regions_close_independently(desk_case):
    # 同名查询“花叶”在海岸已结单，山麓的同名查询不能互用该结论
    desk_case["pairwise_checks"] = [
        check("Q1", "海岸", 0.5, 0.25),
        check("Q2", "山麓", 0.5, 0.25),
    ]
    desk_case["shift_log"] = [
        {"shift": "S-103", "query": "Q1", "region": "海岸", "ticket": "RT-hist-q1"}
    ]
    desk_case["retest_archive"] = [
        {
            "ticket": "RT-hist-q1",
            "query": "Q1",
            "region": "海岸",
            "index": "nursery-35",
            "screen_sha256": digest(first_screen(desk_case["variant"], "Q1")),
            "shift": "S-103",
            "verdict": "PASS",
        }
    ]
    board = board_of(desk_case)
    assert [row["query"] for row in board["closed"]] == ["Q1"]
    assert [row["query"] for row in board["orders"]] == ["Q2"]
    assert board["orders"][0]["region"] == "山麓"


def test_retest_result_cannot_close_a_ticket_of_another_query(desk_case):
    desk_case["pairwise_checks"] = [check("Q2", "山麓", 0.5, 0.25)]
    desk_case["shift_log"] = [
        {"shift": "S-103", "query": "Q1", "region": "海岸", "ticket": "RT-hist-q1"}
    ]
    desk_case["retest_archive"] = [
        {
            "ticket": "RT-hist-q1",  # 工单派给了海岸 Q1，结论却记在山麓 Q2 名下
            "query": "Q2",
            "region": "山麓",
            "index": "nursery-35",
            "screen_sha256": digest(first_screen(desk_case["variant"], "Q2")),
            "shift": "S-103",
            "verdict": "PASS",
        }
    ]
    board = board_of(desk_case)
    assert board["closed"] == []
    assert board["orphan_conclusions"][0]["reason"] == "RETEST_RESULT_REUSED"
    assert [row["query"] for row in board["orders"]] == ["Q2"]


def test_index_update_changing_first_screen_invalidates_old_conclusion(desk_case):
    desk_case["pairwise_checks"] = [check("Q3", "山麓", 1.0, 0.5)]
    desk_case["shift_log"] = [
        {"shift": "S-102", "query": "Q3", "region": "山麓", "ticket": "RT-hist-q3"}
    ]
    desk_case["retest_archive"] = [
        {
            "ticket": "RT-hist-q3",
            "query": "Q3",
            "region": "山麓",
            "index": "nursery-34",
            "screen_sha256": digest(["UL-9"]),  # 旧索引下的首屏
            "shift": "S-102",
            "verdict": "FAIL",
        }
    ]
    board = board_of(desk_case)
    assert board["closed"] == []
    assert board["stale_conclusions"][0]["reason"] == "INDEX_SCREEN_CHANGED"
    assert board["stale_conclusions"][0]["current_index"] == "nursery-35"
    assert [row["query"] for row in board["orders"]] == ["Q3"]
    # 索引更新未改首屏时，旧结论仍然有效
    desk_case["retest_archive"][0]["screen_sha256"] = digest(
        first_screen(desk_case["variant"], "Q3")
    )
    settled = board_of(desk_case)
    assert settled["stale_conclusions"] == []
    assert [row["query"] for row in settled["closed"]] == ["Q3"]
    assert settled["orders"] == []


def test_closing_records_which_retest_closed_the_ticket(desk_case):
    desk_case["pairwise_checks"] = [check("Q3", "山麓", 1.0, 0.5)]
    screen = digest(first_screen(desk_case["variant"], "Q3"))
    desk_case["shift_log"] = [
        {"shift": "S-102", "query": "Q3", "region": "山麓", "ticket": "RT-hist-q3"}
    ]
    desk_case["retest_archive"] = [
        {
            "ticket": "RT-hist-q3",
            "query": "Q3",
            "region": "山麓",
            "index": "nursery-35",
            "screen_sha256": screen,
            "shift": "S-103",
            "verdict": "PASS",
        }
    ]
    board = board_of(desk_case)
    assert board["orders"] == []
    closure = board["closed"][0]
    assert closure["ticket"] == "RT-hist-q3"
    assert closure["closed_by"] == {
        "index": "nursery-35",
        "screen_sha256": screen,
        "shift": "S-103",
        "verdict": "PASS",
    }


def test_conclusion_without_a_dispatched_ticket_is_rejected(desk_case):
    desk_case["pairwise_checks"] = [check("Q3", "山麓", 1.0, 0.5)]
    desk_case["retest_archive"] = [
        {
            "ticket": "RT-ghost",
            "query": "Q3",
            "region": "山麓",
            "index": "nursery-35",
            "screen_sha256": digest(first_screen(desk_case["variant"], "Q3")),
            "shift": "S-103",
            "verdict": "PASS",
        }
    ]
    board = board_of(desk_case)
    assert board["closed"] == []
    assert board["orphan_conclusions"][0]["reason"] == "TICKET_NOT_ON_RECORD"
    assert [row["query"] for row in board["orders"]] == ["Q3"]


def test_dispatch_is_deterministic_under_key_reordering(desk_case):
    initial = deepcopy(desk_case)
    permuted = dict(reversed(list(desk_case.items())))
    first = service.inspect(desk_case)
    second = service.inspect(permuted)
    assert desk_case == initial
    assert first["output_sha256"] == second["output_sha256"]
    assert first["data"] == second["data"]
    again = board_of(deepcopy(desk_case))
    assert again == first["data"]["retest_board"]


def test_inspect_reports_observations_for_the_shift(desk_case):
    report = service.inspect(desk_case)
    assert report["stage"] == "retest_desk"
    assert report["observations"] == {
        "dispatched_this_shift": 2,
        "urgent_orders": 1,
        "deferred_candidates": 1,
        "valid_closures": 0,
        "stale_closures": 0,
        "rejected_conclusions": 0,
        "starved_regions": 1,
    }


@pytest.mark.parametrize(
    "patch, message",
    [
        ({"quota": -1}, "复测名额不能为负"),
        ({"shift": " "}, "班次标识不能为空"),
        ({"changed_index": ""}, "索引版本标识不能为空"),
    ],
)
def test_invalid_dispatch_context_is_rejected(desk_case, patch, message):
    desk_case.update(patch)
    with pytest.raises(StageInputError) as problem:
        board_of(desk_case)
    assert problem.value.fields[0]["field"] == "business_data"
    assert problem.value.fields[0]["detail"] == message


def test_duplicate_query_cards_cannot_compete_for_retest(desk_case):
    desk_case["pairwise_checks"].append(check("Q1", "山麓", 0.5, 0.25))
    with pytest.raises(StageInputError) as problem:
        board_of(desk_case)
    assert problem.value.fields[0]["detail"] == "同金标查询不能重复参与复测派单"


def test_unknown_verdict_is_rejected(desk_case):
    desk_case["retest_archive"] = [
        {
            "ticket": "RT-hist-q3",
            "query": "Q3",
            "region": "山麓",
            "index": "nursery-35",
            "screen_sha256": "0" * 64,
            "shift": "S-103",
            "verdict": "MAYBE",
        }
    ]
    with pytest.raises(StageInputError) as problem:
        board_of(desk_case)
    assert problem.value.fields[0]["detail"] == "复测结论只接受 PASS 或 FAIL"


def test_desk_requires_an_explicit_document():
    with pytest.raises(WorkflowError) as problem:
        probe("retest_desk", None)
    assert problem.value.code == "DOCUMENT_REQUIRED"
    assert "retest_desk" in DESKS


def test_desk_endpoints_expose_schema_and_inspection(client, desk_case):
    schema = client.get("/api/retest_desk/schema")
    assert schema.status_code == 200
    contract = schema.json()
    assert contract["stage"] == "retest_desk"
    assert set(contract["required"]) == set(contract["fields"])
    inspection = client.post("/api/retest_desk/inspect", json={"values": desk_case})
    assert inspection.status_code == 200
    report = inspection.json()
    assert report["stage"] == "retest_desk"
    assert report["data"]["retest_board"]["quota"]["issued"] == 2
    assert report["observations"]


def test_desk_endpoint_rejects_a_missing_document(client):
    response = client.post("/api/retest_desk/inspect", json={})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "DOCUMENT_REQUIRED"


def test_desk_endpoint_reports_invalid_business_data(client, desk_case):
    desk_case["quota"] = -1
    response = client.post("/api/retest_desk/inspect", json={"values": desk_case})
    assert response.status_code == 422
    problem = response.json()["detail"]
    assert problem["code"] == "STAGE_INPUT_REJECTED"
    assert problem["stage"] == "retest_desk"
    assert problem["fields"]


def test_pipeline_receipt_is_untouched_by_the_desk(client, case):
    response = client.post("/api/run", json=case)
    assert response.status_code == 200
    assert response.json()["stage_count"] == 5
    assert [entry["stage"] for entry in response.json()["stages"]] == [
        "query_cards",
        "taxon_judgment",
        "catalog_comparison",
        "risk_cohorts",
        "release_dossier",
    ]


def test_cli_inspects_the_desk_from_a_file(capsys):
    from garden_eval.cli import main

    status = main(["inspect", "retest_desk", "--input", "sample_data/retest_desk.json"])
    artifact = json.loads(capsys.readouterr().out)
    assert status == 0
    assert artifact["stage"] == "retest_desk"
    board = artifact["data"]["retest_board"]
    assert board["quota"] == {"limit": 2, "reused": 0, "issued": 2, "remaining": 0}
    assert [row["query"] for row in board["orders"]] == ["Q1", "Q2"]
    assert [row["query"] for row in board["deferred"]] == ["Q3"]
    assert [row["query"] for row in board["closed"]] == ["Q5"]
    assert [row["reason"] for row in board["stale_conclusions"]] == ["INDEX_SCREEN_CHANGED"]
    assert [row["reason"] for row in board["orphan_conclusions"]] == ["RETEST_RESULT_REUSED"]


def test_cli_desk_without_input_is_a_structured_error(capsys):
    from garden_eval.cli import main

    status = main(["inspect", "retest_desk"])
    streams = capsys.readouterr()
    assert status == 2
    assert streams.out == ""
    assert json.loads(streams.err)["error"]["code"] == "DOCUMENT_REQUIRED"
