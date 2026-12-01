from .contracts import TaxonJudgment
from collections import defaultdict


def calculate(request: TaxonJudgment) -> dict:
    canonical_cards = request.canonical_cards
    judgments = request.judgments
    frozen_day = request.frozen_day
    pool = defaultdict(dict)
    for row in judgments:
        as_at = row["as_at"]
        if as_at > frozen_day:
            continue
        if type(row["legal"]) is not bool:
            raise ValueError("legal label must be boolean")
        key = (row["term"], row["region"])
        prior = pool[key].get(row["item"])
        if prior and prior[0] == as_at and prior[1] != row["legal"]:
            raise ValueError("conflict at judgment time")
        if not prior or prior[0] < as_at:
            pool[key][row["item"]] = (as_at, row["legal"])
    review = {}
    for query in canonical_cards:
        index = pool[(query["term"], query["region"])]
        review[query["q"]] = {
            "positive": sorted(key for key, data in index.items() if data[1]),
            "banned": sorted(key for key, data in index.items() if not data[1]),
            "region": query["region"],
        }
    return {"plant_labels": review}


def review(request: TaxonJudgment, output: dict) -> dict:
    if not (
        all(
            set(row["positive"]).isdisjoint(row["banned"])
            for row in output["plant_labels"].values()
        )
    ):
        raise ValueError("taxon_judgment" + " 结果无法与业务输入对账")
    result = {
        "legal_reference_pairs": sum(
            len(row["positive"]) for row in output["plant_labels"].values()
        ),
        "restricted_reference_pairs": sum(
            len(row["banned"]) for row in output["plant_labels"].values()
        ),
        "withheld_future_labels": sum(
            row["as_at"] > request.frozen_day for row in request.judgments
        ),
    }
    return result
