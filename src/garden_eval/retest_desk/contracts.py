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


POLICY = "按班次名额给排序退步的查询派复测工单：跌出首屏的急单优先，连续未派单的苗区保底，同名异区各自结单。"
STAGE = "retest_desk"

VERDICTS = frozenset({"PASS", "FAIL"})


class PairwiseChecksRow(TypedDict):
    after: dict[str, JsonValue]
    before: dict[str, JsonValue]
    query: StrictStr
    region: StrictStr


class ShiftLogRow(TypedDict):
    query: StrictStr
    region: StrictStr
    shift: StrictStr
    ticket: StrictStr


class RetestArchiveRow(TypedDict):
    index: StrictStr
    query: StrictStr
    region: StrictStr
    screen_sha256: StrictStr
    shift: StrictStr
    ticket: StrictStr
    verdict: StrictStr


class RetestDesk(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)

    pairwise_checks: list[PairwiseChecksRow]
    variant: dict[str, list[StrictStr]]
    max_rank: StrictInt
    changed_index: StrictStr
    shift: StrictStr
    quota: StrictInt
    shift_log: list[ShiftLogRow]
    retest_archive: list[RetestArchiveRow]

    @model_validator(mode="after")
    def check_business_contract(self) -> Self:
        if self.quota < 0:
            raise ValueError("复测名额不能为负")
        if not self.shift.strip():
            raise ValueError("班次标识不能为空")
        if not self.changed_index.strip():
            raise ValueError("索引版本标识不能为空")
        if len({row["query"] for row in self.pairwise_checks}) != len(self.pairwise_checks):
            raise ValueError("同金标查询不能重复参与复测派单")
        if any(not row["region"].strip() for row in self.pairwise_checks):
            raise ValueError("复测派单需要地区归属")
        if any(
            not (row["shift"].strip() and row["ticket"].strip())
            for row in self.shift_log
        ):
            raise ValueError("派单台账记录不完整")
        if any(row["verdict"] not in VERDICTS for row in self.retest_archive):
            raise ValueError("复测结论只接受 PASS 或 FAIL")
        if any(
            not (row["shift"].strip() and row["ticket"].strip() and row["screen_sha256"].strip())
            for row in self.retest_archive
        ):
            raise ValueError("复测结论记录不完整")
        return self


class StageInputError(ValueError):
    def __init__(self, fields: list[dict[str, str]]):
        self.stage = STAGE
        self.fields = fields
        super().__init__(f"{STAGE} 输入无效：" + "、".join(field["field"] for field in fields))


def decode(values: Mapping) -> RetestDesk:
    try:
        return RetestDesk.model_validate(values)
    except ValidationError as error:
        issues = []
        for failure in error.errors(include_input=False, include_context=True, include_url=False):
            key = ".".join(str(piece) for piece in failure["loc"]) or "business_data"
            issue = {"field": key, "kind": failure["type"]}
            cause = (failure.get("ctx") or {}).get("error")
            if key == "business_data" and cause is not None:
                issue["detail"] = str(cause)
            issues.append(issue)
        raise StageInputError(issues) from error


def inventory() -> dict:
    model = RetestDesk.model_json_schema()
    return dict(
        stage=STAGE,
        policy=POLICY,
        fields=model["properties"],
        required=model["required"],
        definitions=model.get("$defs", {}),
    )
