"""Eligibility Agent: applies the fixed rules and looks for answers that do not fit together. No LLM."""
from app.domain import rules


def run(state: dict) -> dict:
    # Use the highest degree found in any document.
    order = ["none", "bachelors", "masters", "doctorate"]
    degrees = [d["degree"] for d in state.get("documents", []) if d.get("degree") in order]
    found = max(degrees, key=order.index) if degrees else None
    return {"result": rules.evaluate(state["answers"], set(state["documented"])),
            "contradictions": rules.contradictions(state["answers"], state.get("endeavor", ""), found)}
