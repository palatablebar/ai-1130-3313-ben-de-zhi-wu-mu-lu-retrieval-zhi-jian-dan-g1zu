from .contracts import QueryCards
import unicodedata as ud


def calculate(request: QueryCards) -> dict:
    cards = request.cards
    valid = {}
    for row in cards:
        qid = row["key"]
        terms = ud.normalize("NFKC", row["term"]).strip().casefold()
        region = row["region"].strip()
        if not qid or not terms or not region:
            raise ValueError("incomplete query card")
        original = {"q": qid, "term": terms, "region": region}
        if valid.setdefault(qid, original) != original:
            raise ValueError("query key collision")
    ordered = [valid[key] for key in sorted(valid)]
    lookup = {}
    for benchmark in ordered:
        name = benchmark["term"]
        known_areas = lookup.setdefault(name, {})
        known_areas.setdefault(benchmark["region"], []).append(benchmark["q"])
    regional_aliases = {name: regions for name, regions in lookup.items() if len(regions) > 1}
    return {"canonical_cards": ordered, "regional_name_collisions": regional_aliases}


def review(request: QueryCards, output: dict) -> dict:
    if not (all(bool(row["term"]) for row in output["canonical_cards"])):
        raise ValueError("query_cards" + " 结果无法与业务输入对账")
    result = {
        "eligible_plant_queries": len(output["canonical_cards"]),
        "available_growing_regions": len({row["region"] for row in output["canonical_cards"]}),
        "unique_common_names": len({row["term"] for row in output["canonical_cards"]}),
    }
    regions = {}
    for card in output["canonical_cards"]:
        regions.setdefault(card["term"], set()).add(card["region"])
    result["names_in_several_growing_regions"] = sorted(
        term for term, matches in regions.items() if len(matches) > 1
    )
    result["indexed_growing_region_count"] = len(
        {row["region"] for row in output["canonical_cards"]}
    )
    result["source_query_cards"] = len(request.cards)
    return result
