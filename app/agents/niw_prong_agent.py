"""NIW Prong Agent: explains the result in plain words. The levels come from the rules, never from the LLM."""
from app.agents import prompt
from app.domain.guard import for_ai
from app.domain.models import Explanations
from app.domain.rules import AREA_OF
from app.llm.base import LLMError
from app.services.cv_parser import hide_contact_details


def run(state: dict, llm, words: dict) -> dict:
    # Without a model the screens show the rule texts instead.
    if llm is None:
        return {"drafts": {}, "questions": [], "attempts": state["attempts"] + 1}
    try:
        reply = llm.structured(prompt("niw_assessment"), build_input(state, words), Explanations)
    except LLMError as error:
        return {"drafts": {}, "questions": [], "attempts": state["attempts"] + 1, "ai_error": error.kind}
    return {"drafts": {a.area: a.model_dump() for a in reply.areas}, "questions": reply.questions[:5],
            "attempts": state["attempts"] + 1, "ai_error": ""}


def build_input(state: dict, words: dict) -> str:
    """Everything the model may use, and nothing else."""
    result, lines = state["result"], []
    for area, value in result["areas"].items():
        good = [words["strengths"].get("eb2Degree" if c == "eb2" else c, c) for c in result["strengths"] if AREA_OF[c] == area]
        gaps = [words["gaps"][g["key"]]["title"] for g in result["gaps"] if g["area"] == area]
        lines.append(f"[{area}] {words['areas'][area]['name']}. Level fixed by the rules: {value['level']}.\n"
                     f"Strong points: {' '.join(good) or 'none'}\nGaps: {' '.join(gaps) or 'none'}")
    # A document marked as self-reported must not be described as proven.
    proof = "\n".join(f"- {e['claim']}: {'document given' if e['files'] else 'only the applicant says so'}"
                      + (f". Passage: {for_ai(e['passage'])[:300]}" if e["passage"] else "") for e in state["evidence"])
    sources = "\n".join(f"<source id=\"{s['id']}\" section=\"{s['section']}\">{s['text']}</source>" for s in state["sources"])
    text = (f"Occupation: {for_ai(state.get('occupation') or 'not given')}\n"
            f"<planned_work>{for_ai(state.get('endeavor') or 'not given')[:3000]}</planned_work>\n\n"
            + "\n\n".join(lines) + f"\n\nEvidence:\n{hide_contact_details(proof) or 'none'}\n\n{sources}")
    if state["problems"]:
        text += "\n\nYour last answer was turned down for these reasons. Fix them:\n- " + "\n- ".join(state["problems"])
    return text

