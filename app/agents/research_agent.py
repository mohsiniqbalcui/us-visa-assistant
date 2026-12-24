"""Research Agent: finds the official passages that matter for this person. No LLM."""
from datetime import date

# One search per part of the test. The gaps are added so the passages fit the person.
QUERIES = {
    "eb2": "advanced degree or five years of progressive experience, or three of six exceptional ability items",
    "p1": "substantial merit and national importance of the specific proposed endeavor",
    "p2": "well positioned to advance the endeavor: record of success, plan, progress, interest",
    "p3": "on balance beneficial to waive the job offer and labor certification",
}
# Ask for a recheck when a source was last read longer ago than this.
FRESH_DAYS = 45


def run(state: dict, guidance, gap_texts: dict, today: date | None = None) -> dict:
    sources, seen = [], set()
    for area, query in QUERIES.items():
        gaps = " ".join(gap_texts[g["key"]]["title"] for g in state["result"]["gaps"] if g["area"] == area)
        # Two passages for the rule itself and one for the person's gaps.
        hits = guidance.search(query, k=2, collections={"uscis", "regulations"})
        hits += guidance.search(gaps, k=1, collections={"uscis"}) if gaps else []
        for chunk, _ in hits:
            if chunk.id not in seen:
                seen.add(chunk.id)
                sources.append({**chunk.to_dict(), "area": area})
    return {"sources": sources, "stale_sources": stale([s["source"] for s in sources], today or date.today())}


def stale(headers: list[dict], today: date) -> list[str]:
    """Names of sources that nobody has rechecked for a while."""
    old = {h["short_title"] for h in headers if (today - date.fromisoformat(str(h["accessed"]))).days > FRESH_DAYS}
    return sorted(old)
