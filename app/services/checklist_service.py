"""Finds visa types and writes the checklist as Markdown, so it can be downloaded and shown to a lawyer."""
from datetime import date

from app.domain import checklist
from app.resources import load, text


def all_visas() -> dict[str, dict]:
    """Every visa type by its id, in the order of visas.yaml."""
    return {v["id"]: v for v in load("visas")["visas"]}


def step_line(step: dict) -> str:
    """One next step in words."""
    if step["kind"] == "more":
        return text("visas.step_more", count=step["count"], group=step["group"])
    return text(f"visas.step_{step['kind']}", item=step["item"]["text"], proof=step["item"]["proof"])


def make_checklist(visa: dict, answers: dict, sources: list[dict], today: date | None = None) -> str:
    """The whole checklist with the answers, the next steps and the official sources."""
    result = checklist.evaluate(visa, answers)
    lines = [f"# {text('visas.report_title', name=visa['name'])}", (today or date.today()).isoformat(), "",
             f"> {text('app.disclaimer')}", "", f"## {text('visas.states.' + result['state'] + '.title')}",
             text(f"visas.states.{result['state']}.text"), "", visa["note"]]
    for group in visa["groups"]:
        lines += ["", f"## {group['title']}", need_line(group), ""]
        for item in checklist.group_items(group):
            # A ticked box means that a document exists. Every line also says the answer in words.
            mark = "x" if answers.get(item["id"]) == "doc" else " "
            answer = text(f"visas.answers.{answers.get(item['id']) or 'none'}")
            lines.append(f"- [{mark}] {item['text']} ({answer}). {text('visas.proof', proof=item['proof'])}")
    if result["steps"]:
        lines += ["", f"## {text('visas.next')}", ""] + [f"- {step_line(s)}" for s in result["steps"]]
    lines += ["", f"## {text('visas.sources')}", ""] + [f"- {s['short_title']}: {s['url']}" for s in sources]
    return "\n".join(lines) + "\n"


def need_line(group: dict) -> str:
    """Says how many items of a group are needed."""
    line = text("visas.need_all") if group["need"] == "all" else text("visas.need_some", count=group["need"])
    return f"{line} {text('visas.need_instead')}" if group.get("instead") else line
