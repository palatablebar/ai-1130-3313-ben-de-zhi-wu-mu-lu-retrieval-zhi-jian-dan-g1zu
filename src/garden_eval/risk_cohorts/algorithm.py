from .contracts import RiskCohorts
from collections import defaultdict
from statistics import mean


def calculate(request: RiskCohorts) -> dict:
    pairwise_checks = request.pairwise_checks
    rollup = defaultdict(list)
    for row in pairwise_checks:
        rollup[row["region"]].append(row)
    summary = {}
    for region, history in sorted(rollup.items()):
        gains = []
        restricted = []
        for row in history:
            before = row["before"]["rr"]
            after = row["after"]["rr"]
            if before is not None and after is not None:
                gains.append(after - before)
            restricted.extend(f"{row['query']} / {item}" for item in row["after"]["restricted"])
        summary[region] = {
            "gain": round(mean(gains), 8) if gains else None,
            "scored": len(gains),
            "unscored": len(history) - len(gains),
            "flags": sorted(restricted),
        }
    return {"region_review": summary}


def review(request: RiskCohorts, output: dict) -> dict:
    if not (
        sum(row["scored"] + row["unscored"] for row in output["region_review"].values())
        == len(request.pairwise_checks)
    ):
        raise ValueError("risk_cohorts" + " 结果无法与业务输入对账")
    result = {
        "audit_region_count": len(output["region_review"]),
        "scored_vernacular_queries": sum(row["scored"] for row in output["region_review"].values()),
        "visible_illegal_matches": sum(
            len(row["flags"]) for row in output["region_review"].values()
        ),
    }
    return result
