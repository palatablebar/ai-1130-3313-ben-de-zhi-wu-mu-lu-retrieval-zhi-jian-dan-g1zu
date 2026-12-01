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


POLICY = "生成适合打印的签批证据，禁售和弱地区优先于平均排名提升。"
STAGE = "release_dossier"


class PairwiseChecksRow(TypedDict):
    after: dict[str, JsonValue]
    before: dict[str, JsonValue]
    query: StrictStr
    region: StrictStr


class ReleaseDossier(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    region_review: dict[str, JsonValue]
    changed_index: StrictStr
    min_region_gain: float
    max_restricted: StrictInt
    pairwise_checks: list[PairwiseChecksRow]

    @model_validator(mode="after")
    def check_business_contract(self) -> Self:
        if not -1 <= self.min_region_gain <= 1:
            raise ValueError("地区增益限制超出倒数排名差值范围")
        if len(self.changed_index) > 90:
            raise ValueError("植物目录版本标识过长")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        self.stage = STAGE
        self.fields = fields
        super().__init__(f"{STAGE} 输入无效：" + "、".join(field["field"] for field in fields))


def decode(values: Mapping) -> ReleaseDossier:
    try:
        return ReleaseDossier.model_validate(values)
    except ValidationError as error:
        issues = []
        for failure in error.errors(include_input=False, include_context=False, include_url=False):
            key = ".".join(str(piece) for piece in failure["loc"])
            issues.append({"field": key, "kind": failure["type"]})
        raise StageInputError(issues) from error


def inventory() -> dict:
    model = ReleaseDossier.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
