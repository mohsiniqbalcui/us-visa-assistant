"""Assessment and Quality-Control Agent: checks every explanation before anyone sees it. No LLM."""
import re

# Wording this app must never show. It cannot promise or predict a decision.
FORBIDDEN = [
    r"\bguarantee[ds]?\b", r"\b\d{1,3}\s?(%|percent)\s+(chance|likely|likelihood|probability|sure)",
    r"\b(chance|likelihood|probability|odds) of (approval|success|being approved)",
    r"\b(will|would|shall|is going to|are going to) (certainly |likely |probably |definitely |surely )?be (approved|denied|rejected|refused)\b",
    r"\bUSCIS (will|would) (certainly |likely |probably )?(approve|deny|reject|refuse)\b",
]
MAX_ATTEMPTS = 2


def breaks_promise_rule(text: str) -> bool:
    """True when a text promises or predicts an outcome."""
    return any(re.search(pattern, text, flags=re.I) for pattern in FORBIDDEN)


def check(text: str, citations: list[str], allowed: set[str]) -> list[str]:
    """List what is wrong with one AI text. An empty list means it may be shown."""
    problems = []
    if not text.strip():
        problems.append("the text is empty")
    if not citations:
        problems.append("no source is cited")
    unknown = [c for c in citations if c not in allowed]
    if unknown:
        problems.append(f"these sources do not exist: {', '.join(unknown)}")
    if breaks_promise_rule(text):
        problems.append("the text promises or predicts a decision")
    return problems


def run(state: dict) -> dict:
    allowed = {s["id"] for s in state["sources"]}
    passed, problems = {}, []
    for area, draft in state["drafts"].items():
        wrong = check(draft["explanation"], draft["citations"], allowed)
        if wrong:
            problems.append(f"{area}: {'; '.join(wrong)}")
        else:
            passed[area] = draft
    # Questions have no sources, but they must not make promises either.
    return {"explanations": passed, "problems": problems,
            "questions": [q for q in state["questions"] if not breaks_promise_rule(q)]}


def next_step(state: dict) -> str:
    """Send a bad draft back once. After that the rule text is shown for the failed parts."""
    return "retry" if state["problems"] and state["attempts"] < MAX_ATTEMPTS else "done"
