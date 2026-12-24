"""Writes the final applicant report as Markdown, so it can be downloaded and shared with a lawyer."""
from datetime import date

from app.domain.roadmap import MILESTONES
from app.resources import text


def step_text(step: dict, words: dict) -> tuple[str, str]:
    """The title and the action for one step of the plan."""
    if step["kind"] == "document":
        label = words["claims"][step["claim"]]["label"]
        return text("plan.document_title", claim=label), text("plan.document_action")
    gap = words["gaps"][step["key"]]
    return gap["title"], gap["action"]


def make_report(state: dict, words: dict, ai_name: str | None, today: date | None = None) -> str:
    """Build the whole report from the saved state."""
    result = state["result"]
    lines = [f"# {text('report.title')}", f"{(today or date.today()).isoformat()}", "", f"> {text('app.disclaimer')}", "",
             f"## {text('readiness.' + state['readiness'] + '.title')}", text(f"readiness.{state['readiness']}.text"), ""]
    # The four parts, with an explanation and its sources.
    sources = {s["id"]: s for s in state["sources"]}
    for area, value in result["areas"].items():
        lines += [f"### {words['areas'][area]['name']}: {text('levels.' + value['level'])}", words["areas"][area]["q"]]
        draft = state["explanations"].get(area)
        if draft:
            lines += ["", draft["explanation"], ""]
            lines += [f"- {sources[c]['source']['short_title']}, {sources[c]['section']}: {sources[c]['source']['url']}"
                      for c in dict.fromkeys(draft["citations"])]
        if value["why"] == "notDocumented":
            lines += ["", text("assessment.not_documented")]
        lines.append("")
    # Evidence table. A pipe inside a cell would break the table.
    lines += [f"## {text('assessment.evidence')}", "", "| " + " | ".join(text(f"evidence_table.{c}") for c in ("claim", "status", "files", "rule")) + " |", "|---|---|---|---|"]
    for row in state["evidence"]:
        cells = [words["claims"][row["claim"]]["label"], text(f"evidence_status.{row['status']}"), ", ".join(row["files"]), row["rule"]]
        lines.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")
    # Points for a lawyer and answers that do not fit together.
    for title, items, group in (("assessment.attorney", result["flags"], "attorney_flags"),
                                ("assessment.contradictions", state["contradictions"], "contradictions")):
        if items:
            lines += ["", f"## {text(title)}", ""] + [f"- {words[group][i]}" for i in items]
    # The dated plan.
    lines += ["", f"## {text('plan.title')}", "", text("plan.guess")]
    for month in MILESTONES:
        steps = [s for s in state["plan"] if s["month"] == month]
        if steps:
            lines += ["", f"### {text('plan.month', months=month)}", ""]
            lines += ["- **{}** {}".format(*step_text(s, words)) for s in steps]
    lines += ["", text("report.ai", model=ai_name) if ai_name else text("report.no_ai")]
    return "\n".join(lines) + "\n"
