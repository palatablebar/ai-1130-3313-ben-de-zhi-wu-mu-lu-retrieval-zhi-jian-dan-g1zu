from collections.abc import Mapping
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    JsonValue,
    StrictBool,
    StrictInt,
    StrictStr,
    ValidationError,
    model_validator,
)


from typing_extensions import NotRequired, TypedDict


POLICY = "在苗木地区中独立统计可评分查询与禁售命中，并保留逐条差值。"
STAGE = "risk_cohorts"


class PairwiseChecksRow(TypedDict):
    after: dict[str, JsonValue]
    before: dict[str, JsonValue]
    query: StrictStr
    region: StrictStr


class RiskCohorts(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    pairwise_checks: list[PairwiseChecksRow]

    @model_validator(mode="after")
    def check_business_contract(self) -> Self:
        if any(not row["region"].strip() for row in self.pairwise_checks):
            raise ValueError("地理评测需要地区归属")
        if len({row["query"] for row in self.pairwise_checks}) != len(self.pairwise_checks):
            raise ValueError("同金标查询不能重复参与地区指标")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        self.stage = STAGE
        self.fields = fields
        super().__init__(f"{STAGE} 输入无效：" + "、".join(field["field"] for field in fields))


def decode(values: Mapping) -> RiskCohorts:
    try:
        return RiskCohorts.model_validate(values)
    except ValidationError as error:
        issues = []
        for failure in error.errors(include_input=False, include_context=False, include_url=False):
            key = ".".join(str(piece) for piece in failure["loc"])
            issues.append({"field": key, "kind": failure["type"]})
        raise StageInputError(issues) from error


def inventory() -> dict:
    model = RiskCohorts.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
