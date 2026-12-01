from types import MappingProxyType

from .query_cards import service as query_cards
from .taxon_judgment import service as taxon_judgment
from .catalog_comparison import service as catalog_comparison
from .risk_cohorts import service as risk_cohorts
from .release_dossier import service as release_dossier
from .retest_desk import service as retest_desk
from .documents import read_scenario
from .receipt import seal


STAGES = MappingProxyType(
    {
        "query_cards": query_cards,
        "taxon_judgment": taxon_judgment,
        "catalog_comparison": catalog_comparison,
        "risk_cohorts": risk_cohorts,
        "release_dossier": release_dossier,
    }
)
DESKS = MappingProxyType(
    {
        "retest_desk": retest_desk,
    }
)
CASE_FIELDS = frozenset(
    [
        "cards",
        "changed_index",
        "control",
        "frozen_day",
        "judgments",
        "max_rank",
        "max_restricted",
        "min_region_gain",
        "variant",
    ]
)


class WorkflowError(ValueError):
    def __init__(self, code: str, stage: str | None = None, fields: list | None = None):
        self.code = code
        self.stage = stage
        self.fields = fields or []
        super().__init__(code)

    def as_dict(self) -> dict:
        return {"code": self.code, "stage": self.stage, "fields": self.fields}


def known_fields() -> list[str]:
    return sorted(CASE_FIELDS)


def check_envelope(values: dict) -> None:
    issues = [
        {"field": field, "kind": "missing" if field in CASE_FIELDS else "unexpected"}
        for field in sorted(CASE_FIELDS ^ values.keys())
    ]
    if issues:
        raise WorkflowError("INVALID_DOCUMENT", fields=issues)


def run(values: dict, *, stop_at: str | None = None) -> dict:
    check_envelope(values)
    if stop_at is not None and stop_at not in STAGES:
        raise WorkflowError("UNKNOWN_STAGE", stop_at)
    current, trail = dict(values), []
    for stage in STAGES:
        step = probe(stage, current)
        trail.append(step)
        current.update(step["data"])
        if stage == stop_at:
            break
    return seal(values, trail, trail[-1]["data"], completed=stage == "release_dossier")


def probe(name: str, values: dict | None) -> dict:
    module = STAGES.get(name) or DESKS.get(name)
    if module is None:
        raise WorkflowError("UNKNOWN_STAGE", name)
    if values is None:
        if name not in STAGES:
            raise WorkflowError("DOCUMENT_REQUIRED", name)
        base = read_scenario("regular")
        for upstream in tuple(STAGES)[: tuple(STAGES).index(name)]:
            base.update(STAGES[upstream].execute(base))
        values = base
    try:
        return module.inspect(values)
    except ValueError as error:
        raise WorkflowError("STAGE_INPUT_REJECTED", name, getattr(error, "fields", [])) from error
