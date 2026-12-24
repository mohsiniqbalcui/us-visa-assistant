"""Applicant Intake Agent: checks that there is enough to assess. No LLM."""
from app.domain import rules


def run(state: dict) -> dict:
    return {"missing": rules.missing_answers(state["answers"]), "attempts": 0, "problems": []}


def next_step(state: dict) -> str:
    """Stop early when answers are missing, instead of guessing them."""
    return "incomplete" if state["missing"] else "complete"
