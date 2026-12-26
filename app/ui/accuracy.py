"""Accuracy test: runs the evidence check on made-up candidates and shows what it gets right and wrong."""
import streamlit as st

from app.resources import text
from app.services import accuracy_service, case_service


@st.cache_data
def results(which: str) -> tuple[dict, list[dict]]:
    """The test takes under a second and never changes, so one run is enough."""
    return accuracy_service.run(which)


def show() -> None:
    st.title(text("accuracy.title"))
    st.write(text("accuracy.intro"))
    # The candidates that were kept aside come first, because only they test the rules fairly.
    rows = []
    for which in ("check", "tuning"):
        numbers, part = results(which)
        rows += part
        st.subheader(text(f"accuracy.{which}"))
        if which == "check":
            st.caption(text("accuracy.check_help"))
        show_numbers(numbers)
    st.warning(text("accuracy.limits"))
    st.caption(text("accuracy.no_ai"))
    st.subheader(text("accuracy.rows"))
    if st.checkbox(text("accuracy.mistakes_only"), value=True, key="mistakes_only"):
        rows = [r for r in rows if r["got"] != r["expected"]]
    st.dataframe([{text("accuracy.columns.profile"): r["profile"],
                   text("accuracy.columns.criterion"): case_service.criteria()[r["criterion"]]["label"],
                   text("accuracy.columns.expected"): text(f"accuracy.results.{r['expected']}"),
                   text("accuracy.columns.got"): text(f"accuracy.results.{r['got']}"),
                   text("accuracy.columns.claim"): r["claim"]} for r in rows], hide_index=True, width="stretch")


def show_numbers(numbers: dict) -> None:
    """The four counts of one set."""
    total = numbers["expected"]
    values = {"found": text("accuracy.of", part=numbers["found"], total=total), "right": text("accuracy.of", part=numbers["right"], total=total),
              "false_proven": numbers["false_proven"], "extra": numbers["extra"]}
    for column, (name, value) in zip(st.columns(4), values.items()):
        column.metric(text(f"accuracy.{name}"), value, border=True)
