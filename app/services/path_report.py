"""Writes the options from "Find my visa" as Markdown, so people can keep them or show them to an attorney."""
from datetime import date

from app.domain import paths
from app.resources import load, text
from app.services.checklist_service import all_visas
from app.services.path_service import facts, line_words, reasons


def make_report(situation: dict, results: list[dict], status: dict, birth: str | None, today: date | None = None) -> str:
    """The situation, every option with its reasons and steps, and the official pages."""
    today = today or date.today()
    goals = load("paths")["goals"]
    lines = [f"# {text('start.report')}", today.isoformat(), "", f"> {text('app.disclaimer')}", "", text("start.options_note"), "",
             f"## {text('start.limits_title', name=status['name'])}", ""] + [f"- {p}" for p in status["problems"]]
    left = paths.clock(situation, status["grace"], today)
    if status["inside"] and left["deadline"]:
        lines += ["", text(f"start.clock.{left['state']}", days=left["days"], date=left["deadline"].isoformat())]
        lines += [text("start.clock.by_job")] if left["by_job"] else []
    if situation["goals"]:
        lines += ["", f"## {text('start.goals')}", ""] + [f"- {goals[g]['label']}" for g in situation["goals"]]
    for band in paths.BANDS:
        for result in [r for r in results if r["band"] == band]:
            lines += ["", f"## {text(f'start.bands.{band}')}: {all_visas()[result['visa']]['name']}", ""]
            lines += [f"- {reason}" for reason in reasons(result)]
            lines += [f"- {goals[g]['label']}: {text('start.given.' + value)}" for g, value in result["gives"].items()]
            lines += [f"- {line_words(result['visa'], birth)}"] if result["green"] else []
            lines += ["", f"**{text('start.how')}**", ""]
            lines += [f"{n}. {text(f'start.steps.{step}')}" for n, step in enumerate(paths.route(result, status["inside"]), start=1)]
    lines += ["", f"## {text('start.limits_sources')}", ""]
    lines += [f"- {name}: {url}" for name, url in [*status["sources"], *facts()["switch_sources"]]]
    return "\n".join(lines) + "\n"
