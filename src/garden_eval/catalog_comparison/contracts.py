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


POLICY = "使用首个合规正例的倒数排名，同时记录首屏出现的禁售苗。"
STAGE = "catalog_comparison"


class CatalogComparison(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    plant_labels: dict[str, JsonValue]
    control: dict[str, JsonValue]
    variant: dict[str, JsonValue]
    max_rank: StrictInt

    @model_validator(mode="after")
    def check_business_contract(self) -> Self:
        if any(not isinstance(rank, list) for rank in self.variant.values()):
            raise ValueError("候选组必须按查询提供苗木排序")
        if any(not isinstance(rank, list) for rank in self.control.values()):
            raise ValueError("基准组必须按查询提供苗木排序")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        self.stage = STAGE
        self.fields = fields
        super().__init__(f"{STAGE} 输入无效：" + "、".join(field["field"] for field in fields))


def decode(values: Mapping) -> CatalogComparison:
    try:
        return CatalogComparison.model_validate(values)
    except ValidationError as error:
        issues = []
        for failure in error.errors(include_input=False, include_context=False, include_url=False):
            key = ".".join(str(piece) for piece in failure["loc"])
            issues.append({"field": key, "kind": failure["type"]})
        raise StageInputError(issues) from error


def inventory() -> dict:
    model = CatalogComparison.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
