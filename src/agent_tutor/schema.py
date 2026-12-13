from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .retrieval import normalize

Text = Annotated[str, Field(min_length=1)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Evidence(StrictModel):
    source_id: Text
    quote: Text
    explanation: Text


class Mapping(StrictModel):
    behavior: Text
    concept: Text
    explanation: Text
    source_ids: list[Text] = Field(min_length=1)


class Example(StrictModel):
    label: Literal["自拟例子"]
    subject: Text
    scenario: Text
    mappings: list[Mapping] = Field(min_length=1)


class Answer(StrictModel):
    status: Literal["answered", "insufficient_evidence", "not_covered"]
    evidence: list[Evidence]
    explanation: Text
    example: Example | None
    next_step: Text

    @model_validator(mode="after")
    def check_sections(self):
        if self.status == "answered" and (not self.evidence or self.example is None):
            raise ValueError("正常讲解必须有依据和自拟例子")
        if self.status != "answered" and self.example is not None:
            raise ValueError("证据不足时不生成案例，避免冒充教材讲解")
        return self


def validate_answer(content: str, sources: list[dict]) -> Answer:
    answer = Answer.model_validate_json(content)
    allowed = {s["id"]: s for s in sources}
    for item in answer.evidence:
        if item.source_id not in allowed:
            raise ValueError("引用了本轮未提供的资料编号")
        if normalize(item.quote) not in normalize(allowed[item.source_id]["text"]):
            raise ValueError("引文不是该资料中的原文")
    if answer.example:
        cited = {e.source_id for e in answer.evidence}
        for mapping in answer.example.mappings:
            if not set(mapping.source_ids).issubset(cited):
                raise ValueError("案例对应关系引用了未列入教材依据的资料")
    return answer
