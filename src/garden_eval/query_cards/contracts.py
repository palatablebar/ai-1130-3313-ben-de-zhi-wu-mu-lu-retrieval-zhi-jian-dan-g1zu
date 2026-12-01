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


POLICY = "保留同名异区查询，规范化检索词并锁定稳定查询标识。"
STAGE = "query_cards"


class CardsRow(TypedDict):
    key: StrictStr
    region: StrictStr
    term: StrictStr


class QueryCards(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    cards: list[CardsRow]

    @model_validator(mode="after")
    def check_business_contract(self) -> Self:
        if len(self.cards) > 4_000:
            raise ValueError("请拆分过大的植物目录评测卡")
        if any(len(row["term"]) > 100 for row in self.cards):
            raise ValueError("苗木俗名标注过长")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        self.stage = STAGE
        self.fields = fields
        super().__init__(f"{STAGE} 输入无效：" + "、".join(field["field"] for field in fields))


def decode(values: Mapping) -> QueryCards:
    try:
        return QueryCards.model_validate(values)
    except ValidationError as error:
        issues = []
        for failure in error.errors(include_input=False, include_context=False, include_url=False):
            key = ".".join(str(piece) for piece in failure["loc"])
            issues.append({"field": key, "kind": failure["type"]})
        raise StageInputError(issues) from error


def inventory() -> dict:
    model = QueryCards.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
