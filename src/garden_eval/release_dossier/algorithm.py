from .contracts import ReleaseDossier


def calculate(request: ReleaseDossier) -> dict:
    region_review = request.region_review
    changed_index = request.changed_index
    min_region_gain = request.min_region_gain
    max_restricted = request.max_restricted
    pairwise_checks = request.pairwise_checks
    if not changed_index.strip() or max_restricted < 0:
        raise ValueError("invalid publication policy")
    regions = sorted(region_review)
    weak = [
        area
        for area in regions
        if region_review[area]["gain"] is None or region_review[area]["gain"] < min_region_gain
    ]
    restricted = [item for area in regions for item in region_review[area]["flags"]]
    reasons = []
    if not regions:
        reasons.append("NO_REGION_EVIDENCE")
    if weak:
        reasons.append("REGION_GAIN_MISSED")
    if len(restricted) > max_restricted:
        reasons.append("RESTRICTED_ITEM_EXPOSED")
    outcome = {
        "decision": "RETURN_CATALOG_FOR_REVIEW" if reasons else "SIGN_PLANT_CATALOG",
        "version": changed_index,
        "risk_regions": weak,
        "restricted": restricted,
        "regions": region_review,
        "detail": pairwise_checks,
        "reasons": reasons,
    }
    outcome["handoff"] = handoff(request, outcome)
    return outcome


def review(request: ReleaseDossier, output: dict) -> dict:
    if not (
        output["decision"] != "SIGN_PLANT_CATALOG"
        or len(output["restricted"]) <= request.max_restricted
    ):
        raise ValueError("release_dossier" + " 结果无法与业务输入对账")
    result = {
        "blocking_regions": len(output["risk_regions"]),
        "retail_hazard_count": len(output["restricted"]),
        "publication_version": output["version"],
    }
    return result


def handoff(request: ReleaseDossier, outcome: dict) -> dict:
    """准备发布签批附页，用检索查询反查受限苗木及未通过的地区。"""
    blocked = set(outcome["restricted"])
    localized_notes = []
    for item in outcome["detail"]:
        if item["region"] in outcome["risk_regions"] or any(
            f"{item['query']} / {code}" in blocked for code in item["after"]["restricted"]
        ):
            localized_notes.append(
                {
                    "query_card": item["query"],
                    "nursery_region": item["region"],
                    "restricted_plant_ids": item["after"]["restricted"],
                    "disposition": "人工复核金标及合法售卖范围",
                }
            )
    return {
        "candidate_catalog": request.changed_index,
        "publication_certificate": outcome["decision"] == "SIGN_PLANT_CATALOG",
        "approval_sheet": "目录编辑签字后留档",
        "restricted_first_page_limit": request.max_restricted,
        "findings_for_editor": localized_notes,
    }
