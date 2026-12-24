"""Profile Improvement Agent: turns the gaps into a 3, 6, 12 and 18 month plan. No LLM."""
from app.domain import roadmap


def run(state: dict, gap_texts: dict) -> dict:
    plan = roadmap.build_plan(state["result"], gap_texts)
    return {"plan": plan, "wait_months": roadmap.months_to_wait(state["result"], plan)}
