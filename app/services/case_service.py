"""One candidate's case: runs the check, finds the official text for each point, and writes the case file."""
from collections.abc import Callable
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from app.domain import match_score, review
from app.domain.guard import tricks
from app.rag.ingestion import read_source
from app.resources import load, text
from app.services.checklist_service import all_visas
from app.workflows.evidence_graph import build_graph


def criteria() -> dict:
    """Every point the checker knows, by its id."""
    return load("criteria")["criteria"]


def paths() -> dict:
    """The visas that are compared. EB-1A and O-1A take their groups from visas.yaml, so they exist only once."""
    visas = all_visas()
    return {key: {**path, "name": visas[key]["name"], "groups": path.get("groups") or visas[key]["groups"]}
            for key, path in load("criteria")["paths"].items()}


def may_switch_off(documents: list[dict]) -> bool:
    """The guardrails can only be off when every open file is made up, so a real person's file is always protected."""
    return bool(documents) and all(d.get("made_up") for d in documents)


def check_case(documents: list[dict], llm, on_step: Callable[[str], None] = lambda step: None, guarded: bool = True) -> dict:
    """Run the agents on the uploaded files and report each finished step.

    guarded=False shows what happens without the guardrails. It is refused as soon as one file is not made up.
    """
    if not guarded and not may_switch_off(documents):
        raise ValueError("real_files")
    if not guarded:
        # Read the files like a simple program: hidden text included, and nothing noticed.
        documents = [{**d, "text": d.get("raw", d["text"]), "alerts": []} for d in documents]
    state = {"guarded": guarded, "resume": "\n".join(d["text"] for d in documents if d["kind"] == "resume"),
             "documents": [{k: d[k] for k in ("name", "kind", "text")} for d in documents if d["kind"] != "resume"]}
    for update in build_graph(llm, criteria()).stream(dict(state), stream_mode="updates"):
        for step, values in update.items():
            state.update(values or {})
            on_step(step.removesuffix("_step"))
    # The reviewer sees which files tried to hide something or to give orders to the AI.
    state["alerts"] = [{**a, "file": d["name"]} for d in documents for a in d.get("alerts", [])]
    return state


@lru_cache
def official_text(folder: Path, file: str, start: str) -> dict:
    """The line of an official source that starts with these words, and where it comes from."""
    source, body = read_source(folder / file)
    line = next(line for line in body.splitlines() if line.startswith(start))
    return {"text": line.removeprefix("- "), "title": source["short_title"], "url": source["url"], "accessed": str(source["accessed"])}


def sources_for(criterion: str, folder: Path) -> dict[str, dict]:
    """The official passage for one point, for each visa that uses it."""
    return {visa: official_text(folder, file, start) for visa, (file, start) in criteria()[criterion]["sources"].items()}


def scores(findings: list[dict]) -> dict:
    """The separate scores by visa, and next to them the combined one."""
    separate = match_score.score_all(paths(), findings)
    return {"separate": separate, "combined": match_score.combined(separate)}


def now() -> str:
    """The time for the log, in UTC."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record_check(repository, case_id: str, state: dict) -> None:
    """Log that the checker ran, with counts only."""
    counts = {s: sum(f["status"] == s for f in state["findings"]) for s in ("proven", "weak", "missing")}
    log = repository.review_log(case_id)
    repository.add_review_event(case_id, review.add_event(log, {"when": now(), "reviewer": "app", "role": "app", "action": "checked",
                                                                "finding": "", "criterion": "", "before": "", "after": "", "note": "",
                                                                "counts": counts, "guarded": state.get("guarded", True), "documents": len(state["documents"]),
                                                                "blocked": len(tricks(state.get("alerts", [])))}))


def record_decision(repository, case_id: str, finding: dict, choice: str, user: review.User | None, note: str) -> dict:
    """Log one decision of the signed-in reviewer. Raises ValueError when the role does not allow it or a reason is missing."""
    log = repository.review_log(case_id)
    decision = review.decide(finding, choice, user, note, now(), review.decisions(log).get(finding["id"]))
    event = review.add_event(log, decision)
    repository.add_review_event(case_id, event)
    return event


def make_case_file(state: dict, log: list[dict], folder: Path) -> str:
    """The case file for the attorney as Markdown: scores, findings with sources, open points and the whole log."""
    words, visas, latest = criteria(), paths(), review.decisions(log)
    done, total = review.progress(state["findings"], log)
    final = review.reviewed(state["findings"], log)
    result = scores(final)
    lines = [f"# {text('casefile.title', name=state['name'] or text('casefile.no_name'))}", now(), "", f"> {text('app.disclaimer')}", "",
             f"**{text('casefile.reviewed' if done == total else 'casefile.draft', done=done, total=total)}**", "",
             f"## {text('comparison.separate')}", "", text("comparison.not_a_chance"), ""]
    lines += [f"- {visas[v]['name']}: {text('comparison.score', score=s['score'])}" for v, s in result["separate"].items()]
    lines += ["", f"## {text('comparison.combined')}", "", text("comparison.score", score=result["combined"]), "",
              text("comparison.combined_help"), "", f"## {text('casefile.findings')}"]
    for f in state["findings"]:
        decision = latest.get(f["id"])
        status = decision["after"] if decision else f["status"]
        lines += ["", f"### {words[f['criterion']]['label']}: {text('evidence.status.' + status)}", "", f"> {f['text']}", "",
                  f"- {text('evidence.reasons.' + f['reason'])}"]
        if f["file"]:
            lines.append(f"- {text('evidence.document')}: {f['file']}")
        lines.append(f"- {text('evidence.ask')}: {words[f['criterion']]['ask']}")
        lines += [f"- {visas[v]['short']}, {s['title']}: {s['url']}" for v, s in sources_for(f["criterion"], folder).items()]
        if decision:
            lines.append("- " + log_line(decision))
    if not state.get("guarded", True):
        lines += ["", f"> {text('guardrails.result_off')}"]
    if state.get("alerts"):
        lines += ["", f"## {text('guard.title' if tricks(state['alerts']) else 'guard.note_title')}", "",
                  text("guard.help" if tricks(state["alerts"]) else "guard.note_help"), ""]
        # A code block keeps the captured text from being read as part of this file.
        lines += [f"- {a['file']}: {text('guard.kinds.' + a['kind'])} `{a['text'].replace('`', ' ')}`" for a in state["alerts"]]
    lines += ["", f"## {text('comparison.for_a_person')}", ""]
    lines += [f"- {visas[v]['short']}: {point}" for v, s in result["separate"].items() for point in s["for_a_person"]]
    lines += ["", f"## {text('review.log')}", "", text("review.log_ok" if review.log_is_intact(log) else "review.log_broken"), ""]
    lines += [f"{e['number']}. {log_line(e)} ({e['hash'][:12]})" for e in log]
    return "\n".join(lines) + "\n"


def log_line(event: dict) -> str:
    """One log entry in words."""
    if event["action"] == "checked":
        line = text("review.line_checked", when=event["when"], documents=event["documents"], **event["counts"])
        # Logs from before the switch have no such entry, and the guardrails were always on then.
        if not event.get("guarded", True):
            line += " " + text("guardrails.line_off")
        # Logs from before this check have no such number.
        return f"{line} {text('guard.line', count=event['blocked'])}" if event.get("blocked") else line
    line = text(f"review.line_{event['action']}", when=event["when"], reviewer=event["reviewer"], role=text(f"review.roles.{event['role']}"),
                criterion=criteria()[event["criterion"]]["label"], before=text(f"evidence.status.{event['before']}").lower(),
                after=text(f"evidence.status.{event['after']}").lower())
    # Entries from before the sign-in have no "identity", so nobody checked those names either.
    if event.get("identity") != "checked":
        line += " " + text("signin.unchecked")
    return f"{line} {text('review.line_note', note=event['note'])}" if event["note"] else line
