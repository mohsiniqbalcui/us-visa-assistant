"""Runs the workflow and hands the screens one finished result."""
from collections.abc import Callable

from app.workflows.niw_graph import build_graph


def assess(profile: dict, documents: list[dict], guidance, resume, llm, words: dict,
           on_step: Callable[[str], None] = lambda step: None) -> dict:
    """Run every agent in order and report each finished step."""
    state = {"answers": profile["answers"], "occupation": profile["occupation"],
             "endeavor": profile["endeavor"], "documents": documents}
    for update in build_graph(guidance, resume, llm, words).stream(dict(state), stream_mode="updates"):
        for step, values in update.items():
            state.update(values or {})
            on_step(step)
    state["readiness"] = state["result"]["readiness"] if "result" in state else "not_assessed"
    return state
