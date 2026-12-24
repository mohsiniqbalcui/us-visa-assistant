"""Typed shapes for what the LLM returns. Pydantic rejects anything that does not fit."""
from typing import Literal

from pydantic import BaseModel

ClaimId = Literal["eb2", "specific", "reach", "proof", "fit", "record", "plan", "progress", "interest", "letters", "waiver"]
AreaId = Literal["eb2", "p1", "p2", "p3"]


class Fact(BaseModel):
    """One thing a document says, with the exact words it came from."""
    claim: ClaimId
    statement: str
    quote: str


class DocumentFacts(BaseModel):
    """What the document agent reads out of one file."""
    highest_degree: Literal["doctorate", "masters", "bachelors", "none", "not_stated"]
    field_of_study: str | None
    years_experience: float | None
    facts: list[Fact]


class AreaExplanation(BaseModel):
    """Plain-language explanation of one part, with the passages it relies on."""
    area: AreaId
    explanation: str
    citations: list[str]


class Explanations(BaseModel):
    """What the NIW prong agent returns."""
    areas: list[AreaExplanation]
    questions: list[str]


class GroundedAnswer(BaseModel):
    """An answer to a question about the rules."""
    covered: bool
    answer: str
    citations: list[str]
