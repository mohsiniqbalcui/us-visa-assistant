"""Usage numbers: which visas people check and which evidence is missing most often. No personal details."""
import streamlit as st

from app.resources import color, text
from app.services import usage_service
from app.services.usage_service import LEAST
from app.ui import common

EVENTS = ("visa", "gap", "missing", "result")


def show() -> None:
    st.title(text("usage.title"))
    st.write(text("usage.intro"))
    with st.expander(text("usage.private_title")):
        st.write(text("usage.private", least=LEAST))
        st.write(text("usage.made_up"))
    if not common.settings().usage_numbers:
        st.info(text("usage.off"))
        return
    counters = common.usage()
    if counters is None:
        st.error(text("history.database_down"))
        return
    start = counters.since()
    if start is None:
        st.info(text("usage.none"))
        return
    st.caption(text("usage.since", date=start.strftime("%d %b %Y")))
    periods = text("usage.periods")
    days = st.segmented_control(text("usage.period"), list(periods), default="30", required=True, key="usage_days", format_func=periods.get)
    for event in EVENTS:
        st.subheader(text(f"usage.{event}"))
        bars(event, counters.totals(event, int(days)))


def bars(event: str, totals: dict[str, int]) -> None:
    """One bar for each name, largest first. Small numbers have words instead of a bar."""
    words = usage_service.names(event)
    # A name that a newer version removed is left out.
    totals = {k: v for k, v in totals.items() if k in words}
    if not totals:
        st.write(text("usage.none"))
        return
    largest = max(totals.values())
    with st.container(border=True):
        for item, count in totals.items():
            name, bar = st.columns([2, 3], vertical_alignment="center")
            name.write(words[item])
            if count < LEAST:
                bar.caption(text("usage.few", least=LEAST))
            else:
                # Only our own numbers and colors go into this HTML.
                bar.markdown(f"<div style='display:flex;align-items:center;gap:8px'><div style='width:{80 * count / largest:.0f}%;height:14px;"
                             f"border-radius:4px;background:{color('usage.bar')}'></div><span>{count}</span></div>", unsafe_allow_html=True)
