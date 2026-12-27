"""Reads public pages of official sites for the rule update. It sends nothing about this app or its users."""
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

# An honest, neutral name. A site that does not want automatic readers can refuse it, and the app accepts that.
AGENT = {"User-Agent": "visa-rule-check/1.0"}
# Seconds to wait for one page, and between two pages, so the sites are not put under load.
TIMEOUT, PAUSE = 30, 1.0
MAX_BYTES = 5 * 1024 * 1024


@dataclass(frozen=True)
class Page:
    """One answer. state is "ok", "gone" (the link is broken), "refused" (no automatic readers) or "no_answer"."""
    state: str
    text: str = ""


def read(url: str) -> Page:
    """Read one page. Problems are an answer too, so one site that is down never stops the whole run."""
    time.sleep(PAUSE)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=TIMEOUT) as answer:
            return Page("ok", answer.read(MAX_BYTES).decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as error:
        return Page({404: "gone", 410: "gone", 401: "refused", 403: "refused", 429: "refused"}.get(error.code, "no_answer"))
    except (OSError, ValueError):
        return Page("no_answer")


def regulation(url: str) -> tuple[str, str] | None:
    """The section of title 8 that a Cornell link shows, as addresses of the official eCFR: the text, and its history."""
    start = "https://www.law.cornell.edu/cfr/text/8/"
    if not url.startswith(start):
        return None
    section = url.removeprefix(start)
    return (f"https://www.ecfr.gov/api/renderer/v1/content/enhanced/current/title-8?section={section}",
            f"https://www.ecfr.gov/api/versioner/v1/versions/title-8.json?section={section}")


def last_amended(answer: str) -> str:
    """The day of the last change, from the history of a section. Empty when the answer has another form."""
    try:
        return str(json.loads(answer)["meta"]["latest_amendment_date"] or "")
    except (ValueError, KeyError, TypeError):
        return ""
