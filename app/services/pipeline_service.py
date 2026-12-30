"""The rule update: reads the official pages, compares them with our files, checks the result and prepares a change for approval.

It never changes the live app. It writes the new files into a folder of the project, and the workflow in
.github/workflows/rule-updates.yml turns them into a pull request. The change goes live when a person merges it.

Run it by hand with: .venv/bin/python -m app.services.pipeline_service
Add --bulletin file.txt to use the copied text of a Visa Bulletin.
"""
import argparse
import json
import re
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import yaml

from app.config import ROOT
from app.domain import quality, source_check
from app.domain.bulletin import BulletinError, address, changes, next_month, parse
from app.rag.ingestion import read_source, source_files
from app.resources import load, text
from app.services import bulletin_service, official_pages
from app.services.checklist_service import all_visas

STEPS = ("collect", "compare", "quality", "propose")
# A new bulletin normally appears around the middle of the month before. Ask a person only when it is really needed.
BULLETIN_DUE_DAYS = 10
# Without any change, the "last checked" dates are renewed after this time, so there is not a new request every day.
RENEW_DAYS = 30
# What was accepted at the last check: the wording that differs from the official page on purpose.
ACCEPTED = "knowledge_base/accepted_wording.json"


def now() -> str:
    """The time in UTC, for the report."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Run:
    """One run of the pipeline. It collects the report that the status page shows."""

    def __init__(self, root: Path = ROOT, read: Callable = official_pages.read, today: date | None = None):
        self.root, self.read, self.today = root, read, today or date.today()
        self.report = {"started": now(), "steps": [], "sources": [], "attention": [], "changes": [], "quality": [], "files": []}
        self.pages: dict[str, official_pages.Page] = {}
        self.sources = {p.relative_to(root / "knowledge_base").as_posix(): read_source(p) for p in source_files(root / "knowledge_base")}
        self.old = yaml.safe_load((root / "app/resources/bulletin.yaml").read_text(encoding="utf-8"))
        self.new: dict | None = None
        accepted = root / ACCEPTED
        self.accepted = json.loads(accepted.read_text(encoding="utf-8")) if accepted.exists() else {}

    def attention(self, kind: str, **values) -> None:
        """Something a person has to look at. kind picks the sentence in strings.yaml."""
        self.report["attention"].append({"kind": kind, **values})

    def step(self, name: str, work: Callable[[], dict]) -> bool:
        """Run one step and note its time and its result. After a failed step the rest is skipped."""
        if any(s["state"] == "failed" for s in self.report["steps"]):
            self.report["steps"].append({"step": name, "state": "skipped", "at": now(), "seconds": 0, "numbers": {}})
            return False
        clock, at, waiting = time.monotonic(), now(), len(self.report["attention"])
        numbers = work()
        failed = numbers.pop("failed", False)
        state = "failed" if failed else "look" if len(self.report["attention"]) > waiting else "passed"
        self.report["steps"].append({"step": name, "state": state, "at": at, "seconds": round(time.monotonic() - clock, 1), "numbers": numbers})
        return not failed

    # ---------- Step 1: read the official pages ----------

    def current(self) -> dict[str, tuple[dict, str]]:
        """The sources that are compared with a page. The bulletin has its own way."""
        return {n: s for n, s in self.sources.items() if s[0]["status"] == "current" and s[0]["collection"] != "visa_bulletins"}

    def collect(self, pasted: str) -> dict:
        """Read every page once, although several files can come from the same page."""
        wanted = []
        for header, _ in self.current().values():
            for url in [header["url"], *header.get("also", [])]:
                wanted += [url, *(official_pages.regulation(url) or ())]
        for url in dict.fromkeys(wanted):
            self.pages[url] = self.read(url)
        self.bulletin(pasted)
        good = sum(p.state == "ok" for p in self.pages.values())
        # When nothing at all can be read, the problem is the connection and not the rules.
        return {"read": good, "total": len(self.pages), "failed": bool(self.pages) and good == 0}

    def bulletin(self, pasted: str) -> None:
        """The next Visa Bulletin: from the pasted text, or else from its page."""
        year, month = next_month(self.old)
        if not pasted.strip():
            page = self.read(address(year, month))
            self.report["bulletin"] = {"month": self.old["month"], "page": page.state}
            if page.state != "ok":
                # The site refuses automatic readers. That only matters shortly before our dates run out.
                if self.today >= date.fromisoformat(self.old["valid_until"]) - timedelta(days=BULLETIN_DUE_DAYS):
                    self.attention("bulletin_due", month=self.old["month"], url=address(year, month))
                return
            pasted = source_check.page_text(page.text)
        else:
            self.report["bulletin"] = {"month": self.old["month"], "page": "pasted"}
        try:
            self.new = parse(pasted)
        except BulletinError as error:
            self.attention("bulletin_unreadable", reason=str(error), url=address(year, month))
            return
        # The same month again only matters when a date in it was corrected.
        if self.new["month"] == self.old["month"] and self.new["lines"] == self.old["lines"]:
            self.new = None

    # ---------- Step 2: compare them with our files ----------

    def compare(self) -> dict:
        """Look for our sentences on the official pages, and for a newer official date."""
        for name, (header, body) in self.current().items():
            self.report["sources"].append(self.compare_one(name, header, body))
        if self.new:
            self.report["changes"] = changes(self.old, self.new)
            self.report["new_month"] = self.new["month"]
        states = [s["state"] for s in self.report["sources"]]
        return {"same": states.count("same"), "changed": states.count("changed") + states.count("newer"), "unread": states.count("unread"),
                "broken": states.count("broken"), "dates": len(self.report["changes"])}

    def compare_one(self, name: str, header: dict, body: str) -> dict:
        """One source: same, newer (new official date, same words), changed (words are gone), unread or broken."""
        row = {"file": name, "title": header["short_title"], "url": header["url"], "official": "", "lost": []}
        rule = official_pages.regulation(header["url"])
        links = [header["url"], *header.get("also", [])]
        if any(self.pages[u].state == "gone" for u in links):
            self.attention("broken_link", title=header["short_title"], url=header["url"])
            return {**row, "state": "broken"}
        # For a regulation the official eCFR text counts, and the linked copy only has to exist.
        texts = [rule[0]] if rule else links
        if any(self.pages[u].state != "ok" for u in texts):
            return {**row, "state": "unread"}
        page = " ".join(source_check.page_text(self.pages[u].text) for u in texts)
        if rule:
            row["official"] = official_pages.last_amended(self.pages[rule[1]].text)
            known = str(header["accessed"])
        else:
            found = source_check.official_date(self.pages[header["url"]].text)
            row["official"], known = found.isoformat() if found else "", str(header.get("source_current_as_of", ""))
        missing = source_check.not_found(body, page)
        row["marks"] = [source_check.mark(s) for s in missing]
        row["lost"] = [s for s in missing if source_check.mark(s) not in self.accepted.get(name, [])]
        if row["lost"]:
            self.attention("wording_changed", title=header["short_title"], url=header["url"], count=len(row["lost"]))
            return {**row, "state": "changed"}
        return {**row, "state": "newer" if row["official"] > known else "same"}

    # ---------- Step 3: check the quality ----------

    def check(self) -> dict:
        """Nothing goes on when one of these checks fails."""
        report = quality.check_bulletin(self.new, self.old if self.new["month"] != self.old["month"] else None) if self.new else []
        report += quality.check_sources({n: h for n, (h, _) in self.sources.items()}, set(all_visas()), load("pipeline")["official_hosts"], self.today)
        self.report["quality"] = report
        for line in report:
            if line["state"] == "failed":
                self.attention("quality_failed", check=line["check"], found=line["found"][:5])
        return {"checks": len(report), "stopped": sum(r["state"] == "failed" for r in report), "failed": not quality.passed(report)}

    # ---------- Step 4: prepare the change ----------

    def propose(self) -> dict:
        """The new files. Nothing is written here."""
        self.files: dict[str, str] = bulletin_service.files(self.new, self.today) if self.new else {}
        good = {s["file"]: s for s in self.report["sources"] if s["state"] in ("same", "newer")}
        oldest = min((date.fromisoformat(str(self.sources[n][0]["accessed"])) for n in good), default=self.today)
        # New dates are worth a request at once. Otherwise renew "last checked" about once a month.
        if self.new or any(s["state"] == "newer" for s in good.values()) or (self.today - oldest).days >= RENEW_DAYS:
            for name, row in good.items():
                path = f"knowledge_base/{name}"
                self.files[path] = renewed((self.root / path).read_text(encoding="utf-8"), row["official"], self.today, bool(official_pages.regulation(row["url"])))
        self.report["files"] = sorted(self.files)
        return {"files": len(self.files)}

    def write(self) -> None:
        """Put the new files into the project folder. The workflow does this in its own copy, never in the live app."""
        for name, content in self.files.items():
            (self.root / name).write_text(content, encoding="utf-8")
        if self.new:
            for path in bulletin_service.old_files(self.root / "knowledge_base", self.files):
                path.unlink()

    def run(self, pasted: str = "") -> dict:
        """All steps in order."""
        self.files = {}
        for name, work in zip(STEPS, (lambda: self.collect(pasted), self.compare, self.check, self.propose)):
            self.step(name, work)
        self.report["finished"] = now()
        return self.report


def renewed(content: str, official: str, today: date, regulation: bool) -> str:
    """The same source file with new dates at its top. The text below stays as it is."""
    head, rest = content.split("\n---\n", 1)
    head = re.sub(r'^accessed: .*$', f'accessed: "{today.isoformat()}"', head, flags=re.M)
    # The eCFR always shows today's text. USCIS pages carry their own date.
    current = today.isoformat() if regulation else official
    if current:
        head = re.sub(r'^source_current_as_of: .*$', f'source_current_as_of: "{current}"', head, flags=re.M)
    return f"{head}\n---\n{rest}"


def describe(report: dict) -> str:
    """The report as Markdown, for the pull request or the notice on GitHub."""
    names = load("pipeline")
    lines = [text("pipeline.request.intro"), ""]
    if report["changes"]:
        lines += [f"## {text('pipeline.request.dates', month=report['new_month'])}", "",
                  f"| {text('pipeline.table.line')} | {text('pipeline.table.country')} | {text('pipeline.table.before')} | {text('pipeline.table.after')} |", "|---|---|---|---|"]
        lines += [f"| {names['lines'][c['line']]}, {names['charts'][c['chart']]} | {names['countries'][c['country']]} | {c['before']} | {c['after']} |"
                  for c in report["changes"]] + [""]
    elif report.get("new_month"):
        lines += [text("pipeline.request.no_moves", month=report["new_month"]), ""]
    if report["attention"]:
        lines += [f"## {text('pipeline.attention')}", ""] + [f"- {attention_line(a)}" for a in report["attention"]] + [""]
        # Our own sentences that the official page no longer has, so a person can rewrite them.
        for row in report["sources"]:
            lines += [f"> {row['title']}: {sentence}\n" for sentence in row["lost"]]
    unusual = [q for q in report["quality"] if q["state"] == "look"]
    if unusual:
        lines += [f"## {text('pipeline.request.unusual')}", ""] + [f"- {text('pipeline.checks.' + q['check'])}: {'; '.join(map(in_words, q['found']))}" for q in unusual] + [""]
    newer = [s["title"] for s in report["sources"] if s["state"] == "newer"]
    if newer:
        lines += [text("pipeline.request.newer", names=", ".join(newer)), ""]
    if report["files"]:
        lines += [text("pipeline.request.approve")]
    return "\n".join(lines).rstrip() + "\n"


def in_words(found: str) -> str:
    """A finding of the quality check with names instead of our short keys, such as "EB-2, final action date, India"."""
    names = load("pipeline")
    match = re.match(r"(\w+) (?:(final|filing) )?(\w+)", found)
    if not match or match.group(1) not in names["lines"] or match.group(3) not in names["countries"]:
        return found
    parts = [names["lines"][match.group(1)], names["charts"].get(match.group(2)), names["countries"][match.group(3)]]
    return ", ".join(p for p in parts if p) + found[match.end():]


def attention_line(item: dict) -> str:
    """One point that needs a person, in words."""
    values = {k: v for k, v in item.items() if k != "kind"}
    if item["kind"] == "bulletin_unreadable":
        values["reason"] = text(f"pipeline.bulletin_errors.{item['reason']}")
    if item["kind"] == "quality_failed":
        values = {"check": text(f"pipeline.checks.{item['check']}"), "found": "; ".join(map(in_words, item["found"]))}
    return text(f"pipeline.needs.{item['kind']}", **values)


def short(report: dict) -> dict:
    """The part of the report that the status page needs, without our long sentences."""
    return {**report, "sources": [{k: v for k, v in s.items() if k not in ("lost", "marks")} for s in report["sources"]]}


def with_history(report: dict, earlier: dict | None, keep: int = 30) -> dict:
    """The newest report with a short line for each earlier run."""
    past = (earlier or {}).get("history", [])
    line = {"started": report["started"], "states": [s["state"] for s in report["steps"]], "files": len(report["files"]), "attention": len(report["attention"])}
    return {**short(report), "history": [line, *past][:keep]}


def accept(run: Run) -> None:
    """Remember today's wording differences as wanted, for example after a person rewrote a summary."""
    found = {s["file"]: s["marks"] for s in run.report["sources"] if s.get("marks")}
    # A page that could not be read today keeps what was accepted before.
    unread = {s["file"] for s in run.report["sources"] if "marks" not in s}
    kept = {n: m for n, m in run.accepted.items() if n in unread}
    (run.root / ACCEPTED).write_text(json.dumps(dict(sorted({**kept, **found}.items())), indent=1) + "\n", encoding="utf-8")


def main() -> None:
    """The command line. It ends with an error when a step failed, so the workflow shows a red mark."""
    parser = argparse.ArgumentParser(description=text("pipeline.command.about"))
    parser.add_argument("--bulletin", type=Path, help=text("pipeline.command.bulletin"))
    parser.add_argument("--write", action="store_true", help=text("pipeline.command.write"))
    parser.add_argument("--accept", action="store_true", help=text("pipeline.command.accept"))
    parser.add_argument("--status", type=Path, help=text("pipeline.command.status"))
    parser.add_argument("--summary", type=Path, help=text("pipeline.command.summary"))
    options = parser.parse_args()
    run = Run()
    report = run.run(options.bulletin.read_text(encoding="utf-8") if options.bulletin else "")
    if options.accept:
        accept(run)
    if options.write:
        run.write()
    if options.status:
        try:
            earlier = json.loads(options.status.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            earlier = None  # the first run, or a damaged file
        options.status.write_text(json.dumps(with_history(report, earlier), indent=1) + "\n", encoding="utf-8")
    words = describe(report)
    if options.summary:
        options.summary.write_text(words, encoding="utf-8")
    for step in report["steps"]:
        print(f"{text('pipeline.steps.' + step['step'])}: {text('pipeline.states.' + step['state'])} {step['numbers']}")
    print(words)
    if any(s["state"] == "failed" for s in report["steps"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
