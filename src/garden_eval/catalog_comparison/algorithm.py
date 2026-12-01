from .contracts import CatalogComparison


def calculate(request: CatalogComparison) -> dict:
    plant_labels = request.plant_labels
    control = request.control
    variant = request.variant
    max_rank = request.max_rank
    if not 1 <= max_rank <= 25:
        raise ValueError("invalid audit depth")
    rows = []
    for key, label in sorted(plant_labels.items()):
        segments = {}
        for model, results in [("before", control), ("after", variant)]:
            page = list(dict.fromkeys(results.get(key, [])))[:max_rank]
            first = next(
                (position for position, item in enumerate(page, 1) if item in label["positive"]),
                None,
            )
            segments[model] = {
                "rr": round(1 / first, 8) if first else None if not label["positive"] else 0,
                "restricted": [item for item in page if item in label["banned"]],
                "returned": len(page),
            }
        rows.append({"query": key, "region": label["region"], **segments})
    return {"pairwise_checks": rows}


def review(request: CatalogComparison, output: dict) -> dict:
    if not (all(row["after"]["returned"] <= request.max_rank for row in output["pairwise_checks"])):
        raise ValueError("catalog_comparison" + " 结果无法与业务输入对账")
    result = {
        "query_comparisons": len(output["pairwise_checks"]),
        "current_illegal_return_count": sum(
            len(row["after"]["restricted"]) for row in output["pairwise_checks"]
        ),
        "candidate_without_legal_gold": sum(
            row["after"]["rr"] is None for row in output["pairwise_checks"]
        ),
    }
    return result
