"""The data that travels through the assessment workflow."""
from typing import TypedDict


class AssessmentState(TypedDict, total=False):
    # What the applicant gave us.
    answers: dict
    occupation: str
    endeavor: str
    documents: list[dict]       # name, claims, quotes, degree found
    # What the agents add, in the order they run.
    missing: list[str]
    documented: list[str]
    contradictions: list[str]
    matches: dict               # resume passages next to guidance passages
    result: dict                # levels, gaps and readiness from the rules
    evidence: list[dict]
    sources: list[dict]         # guidance passages the explanation may cite
    drafts: dict                # explanations before the quality check
    questions: list[str]
    attempts: int
    problems: list[str]         # why a draft was turned down
    explanations: dict          # explanations that passed the quality check
    stale_sources: list[str]
    plan: list[dict]
    wait_months: int
    ai_error: str
