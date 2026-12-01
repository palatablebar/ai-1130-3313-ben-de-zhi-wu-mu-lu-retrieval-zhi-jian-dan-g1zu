from .contracts import RetestDesk
from ..receipt import digest


def _first_screen(variant: dict, query: str, max_rank: int) -> list:
    return list(dict.fromkeys(variant.get(query, [])))[:max_rank]


def _ticket_id(shift: str, region: str, query: str) -> str:
    return "RT-" + digest({"query": query, "region": region, "shift": shift})[:12]


def calculate(request: RetestDesk) -> dict:
    checks = request.pairwise_checks
    max_rank = request.max_rank
    if not 1 <= max_rank <= 25:
        raise ValueError("invalid audit depth")
    index = request.changed_index
    shift = request.shift
    quota = request.quota

    # 当前首屏指纹：索引更新只有改变了该查询的首屏，旧复测结论才失效
    fingerprints = {
        row["query"]: digest(_first_screen(request.variant, row["query"], max_rank))
        for row in checks
    }

    # 派单台账：本班已派工单（同班重跑直接复用）与各地区连续未派单班次数
    log = request.shift_log
    carried = sorted(
        (row for row in log if row["shift"] == shift),
        key=lambda row: (row["query"], row["region"]),
    )
    known_tickets = {row["ticket"]: (row["query"], row["region"]) for row in log}
    past_shifts = sorted({row["shift"] for row in log if row["shift"] != shift}, reverse=True)

    # 复测结论：按（查询, 地区）各自结单，取班次靠后的一条为准
    latest = {}
    for row in sorted(
        request.retest_archive,
        key=lambda row: (row["shift"], row["ticket"], row["query"], row["region"]),
    ):
        latest[(row["query"], row["region"])] = row
    closed, stale, orphan = [], [], []
    closed_keys = set()
    for key in sorted(latest):
        query, region = key
        entry = latest[key]
        owner = known_tickets.get(entry["ticket"])
        if owner != key:
            reason = "TICKET_NOT_ON_RECORD" if owner is None else "RETEST_RESULT_REUSED"
            orphan.append(
                {
                    "query": query,
                    "region": region,
                    "ticket": entry["ticket"],
                    "shift": entry["shift"],
                    "verdict": entry["verdict"],
                    "reason": reason,
                }
            )
            continue
        current = fingerprints.get(query)
        if current is None:
            continue  # 本班未评测该查询，结论留待该查询参测时核对
        if entry["screen_sha256"] != current:
            stale.append(
                {
                    "query": query,
                    "region": region,
                    "ticket": entry["ticket"],
                    "index": entry["index"],
                    "screen_sha256": entry["screen_sha256"],
                    "current_index": index,
                    "current_screen_sha256": current,
                    "reason": "INDEX_SCREEN_CHANGED",
                }
            )
            continue
        closed_keys.add(key)
        closed.append(
            {
                "query": query,
                "region": region,
                "ticket": entry["ticket"],
                "closed_by": {
                    "index": entry["index"],
                    "screen_sha256": entry["screen_sha256"],
                    "shift": entry["shift"],
                    "verdict": entry["verdict"],
                },
            }
        )

    # 候选：首个合规命中名次下滑（含跌出首屏），且本索引首屏下无有效复测结论
    candidates = []
    for row in checks:
        before, after = row["before"].get("rr"), row["after"].get("rr")
        if before is None or after is None or not after < before:
            continue
        if (row["query"], row["region"]) in closed_keys:
            continue
        urgent = after == 0
        candidates.append(
            {
                "query": row["query"],
                "region": row["region"],
                "urgent": urgent,
                "reason": "FIRST_SCREEN_LOST" if urgent else "RANK_REGRESSED",
                "screen_sha256": fingerprints[row["query"]],
            }
        )

    # 苗区饥饿度：候选地区连续未获派单的班次数（自最近一班往前计）
    starvation = {}
    for region in sorted({row["region"] for row in candidates}):
        missed = 0
        for past in past_shifts:
            if any(row["shift"] == past and row["region"] == region for row in log):
                break
            missed += 1
        starvation[region] = missed
    for row in candidates:
        row["starvation"] = starvation[row["region"]]

    # 派单排序：跌出首屏的急单优先，其次连续未派单班次多的苗区，查询标识兜底
    ranked = sorted(
        candidates, key=lambda row: (not row["urgent"], -row["starvation"], row["query"])
    )

    # 同班重跑：本班已派工单原样保留，名额只核销一次
    carried_keys = {(row["query"], row["region"]) for row in carried}
    by_key = {(row["query"], row["region"]): row for row in candidates}
    orders = []
    for row in carried:
        known = by_key.get((row["query"], row["region"]))
        orders.append(
            {
                "ticket": row["ticket"],
                "query": row["query"],
                "region": row["region"],
                "shift": shift,
                "index": index,
                "reused": True,
                "priority": "URGENT"
                if known and known["urgent"]
                else "STANDARD"
                if known
                else "CARRIED",
                "reason": known["reason"] if known else "CARRIED_FROM_SHIFT",
                "starvation": known["starvation"] if known else None,
                "screen_sha256": known["screen_sha256"] if known else None,
            }
        )
    remaining = max(0, quota - len(orders))
    issued, deferred = [], []
    for row in ranked:
        if (row["query"], row["region"]) in carried_keys:
            continue
        if len(issued) >= remaining:
            deferred.append(
                {
                    "query": row["query"],
                    "region": row["region"],
                    "priority": "URGENT" if row["urgent"] else "STANDARD",
                    "reason": row["reason"],
                    "starvation": row["starvation"],
                    "hold": "QUOTA_EXHAUSTED",
                }
            )
            continue
        issued.append(
            {
                "ticket": _ticket_id(shift, row["region"], row["query"]),
                "query": row["query"],
                "region": row["region"],
                "shift": shift,
                "index": index,
                "reused": False,
                "priority": "URGENT" if row["urgent"] else "STANDARD",
                "reason": row["reason"],
                "starvation": row["starvation"],
                "screen_sha256": row["screen_sha256"],
            }
        )

    board = {
        "shift": shift,
        "index": index,
        "quota": {
            "limit": quota,
            "reused": len(orders),
            "issued": len(issued),
            "remaining": remaining - len(issued),
        },
        "orders": orders + issued,
        "deferred": deferred,
        "starvation": starvation,
        "closed": closed,
        "stale_conclusions": stale,
        "orphan_conclusions": orphan,
        "shift_log_append": [
            {"shift": shift, "query": row["query"], "region": row["region"], "ticket": row["ticket"]}
            for row in issued
        ],
    }
    return {"retest_board": board}


def review(request: RetestDesk, output: dict) -> dict:
    board = output["retest_board"]
    quota = board["quota"]
    if not (
        quota["issued"] == len(board["shift_log_append"])
        and quota["reused"] + quota["issued"] == len(board["orders"])
        and quota["remaining"] == max(0, quota["limit"] - quota["reused"]) - quota["issued"]
        and len({(row["query"], row["region"]) for row in board["orders"]})
        == len(board["orders"])
    ):
        raise ValueError("retest_desk" + " 结果无法与业务输入对账")
    result = {
        "dispatched_this_shift": quota["issued"],
        "urgent_orders": sum(1 for row in board["orders"] if row["priority"] == "URGENT"),
        "deferred_candidates": len(board["deferred"]),
        "valid_closures": len(board["closed"]),
        "stale_closures": len(board["stale_conclusions"]),
        "rejected_conclusions": len(board["orphan_conclusions"]),
        "starved_regions": sum(1 for missed in board["starvation"].values() if missed > 0),
    }
    return result
