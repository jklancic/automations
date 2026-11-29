"""Strict input and advisory-response contracts for the synthetic PR review."""

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator, model_validator

from demo_common.errors import DemoError

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
PropertyType = Literal["string", "integer", "number", "boolean", "object", "array"]


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class PropertySchema(StrictModel):
    type: PropertyType
    format: str | None = None
    description: str | None = None


class ApiSchema(StrictModel):
    properties: dict[Identifier, PropertySchema]
    required: list[Identifier]

    @model_validator(mode="after")
    def unique_required(self):
        if len(self.required) != len(set(self.required)) or not set(self.required).issubset(self.properties):
            raise ValueError("Required fields must be distinct declared properties")
        return self


class CheckResult(StrictModel):
    name: Literal["contract_tests", "compatibility_tests"]
    status: Literal["passed", "failed"]
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]


class PullRequest(StrictModel):
    id: Identifier
    title: ShortText
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    before_schema: ApiSchema
    after_schema: ApiSchema
    checks: list[CheckResult]

    @field_validator("checks")
    @classmethod
    def exact_check_set(cls, checks):
        names = [check.name for check in checks]
        if len(names) != len(set(names)) or set(names) != {"contract_tests", "compatibility_tests"}:
            raise ValueError("Both required check results must appear exactly once")
        return checks


class ImpactAdvice(StrictModel):
    summary: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
    affected_clients: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]] = Field(max_length=8)
    review_questions: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]] = Field(max_length=8)


def parse_json(payload: str | bytes, schema: type[BaseModel], *, code: str) -> BaseModel:
    def unique_keys(pairs):
        data = {}
        for key, value in pairs:
            if key in data:
                raise ValueError("Duplicate JSON key")
            data[key] = value
        return data

    try:
        value = json.loads(payload, object_pairs_hook=unique_keys)
        return schema.model_validate(value)
    except (ValueError, TypeError, ValidationError) as exc:
        message = "Pull-request input or required check snapshot is invalid." if code == "invalid_input" else "AI returned an invalid advisory response."
        raise DemoError(code, message) from exc
