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


POLICY = "按词、苗木地区和商品身份取不晚于冻结日的有效标注；等时版本矛盾报错。"
STAGE = "taxon_judgment"


class CanonicalCardsRow(TypedDict):
    q: StrictStr
    region: StrictStr
    term: StrictStr


class JudgmentsRow(TypedDict):
    as_at: StrictInt | None
    item: StrictStr
    legal: StrictBool
    region: StrictStr
    term: StrictStr


class TaxonJudgment(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    canonical_cards: list[CanonicalCardsRow]
    judgments: list[JudgmentsRow]
    frozen_day: StrictInt

    @model_validator(mode="after")
    def check_business_contract(self) -> Self:
        if self.frozen_day < 0:
            raise ValueError("目录冻结日不得为负")
        if any(not row["item"].strip() for row in self.judgments):
            raise ValueError("地区允许或禁售标注必须指向具体苗木")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        self.stage = STAGE
        self.fields = fields
        super().__init__(f"{STAGE} 输入无效：" + "、".join(field["field"] for field in fields))


def decode(values: Mapping) -> TaxonJudgment:
    try:
        return TaxonJudgment.model_validate(values)
    except ValidationError as error:
        issues = []
        for failure in error.errors(include_input=False, include_context=False, include_url=False):
            key = ".".join(str(piece) for piece in failure["loc"])
            issues.append({"field": key, "kind": failure["type"]})
        raise StageInputError(issues) from error


def inventory() -> dict:
    model = TaxonJudgment.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
