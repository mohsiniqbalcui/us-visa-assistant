"""Compares our excerpts with the official page they came from. Plain functions only: text in, findings out.

It answers one question: does the official page still say what our file says? Words count, punctuation and layout do not.
"""
import hashlib
import re
from datetime import date
from html.parser import HTMLParser

# These tags sit inside a word or a sentence, so they do not separate words.
INLINE = {"a", "abbr", "b", "em", "i", "span", "strong", "sub", "sup", "u", "time"}
# Shorter pieces, such as "or", are found on every page and say nothing.
MIN_WORDS = 5


class _Text(HTMLParser):
    """Collects the words of a page without scripts and styles."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        elif tag not in INLINE:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        elif tag not in INLINE:
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def page_text(html: str) -> str:
    """The readable text of a web page."""
    reader = _Text()
    reader.feed(html)
    # The number of a footnote, such as [53], is not part of the sentence.
    return re.sub(r"\[\s*\d+\s*\]", " ", "".join(reader.parts))


def plain(text: str) -> str:
    """Only lower-case words and numbers, so quotes, dashes and spaces never count as a change."""
    return " ".join(re.findall(r"[a-z0-9]+", re.sub(r"['’‘]", "", text.lower())))


def sentences(body: str) -> list[str]:
    """The sentences of one of our source files, without its headings."""
    lines = [line for line in body.splitlines() if line.strip() and not line.startswith("#")]
    return [s.strip(" -") for line in lines for s in re.split(r"(?<!U\.S\.)(?<=[.;:!?])\s+", line) if len(plain(s).split()) >= MIN_WORDS]


def mark(sentence: str) -> str:
    """A short fingerprint of a sentence."""
    return hashlib.sha256(plain(sentence).encode()).hexdigest()[:12]


def not_found(body: str, page: str) -> list[str]:
    """Our sentences that are not on the official page word for word."""
    there = f" {plain(page)} "
    return [s for s in sentences(body) if f" {plain(s)} " not in there]


def official_date(html: str) -> date | None:
    """The date USCIS shows on its pages: "Last Reviewed/Updated" or "Current as of"."""
    match = re.search(r'Last Reviewed/Updated:.{0,400}?datetime="(\d{4}-\d{2}-\d{2})', html, flags=re.S)
    if match:
        return date.fromisoformat(match.group(1))
    match = re.search(r"current as of\s+([A-Z][a-z]+) (\d{1,2}), (\d{4})", " ".join(page_text(html).split()), flags=re.I)
    if match:
        from app.domain.bulletin import MONTHS
        month = MONTHS.get(match.group(1).lower())
        return date(int(match.group(3)), month, int(match.group(2))) if month else None
    return None
