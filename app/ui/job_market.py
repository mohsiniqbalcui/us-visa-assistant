"""Job market insights: which jobs US employers were certified to fill, what they offered to pay, and where."""
from datetime import date

import streamlit as st

from app.resources import text
from app.services import job_market_service
from app.ui import common


def show() -> None:
    st.title(text("job_market.title"))
    summary = job_market_service.read_summary()
    if summary is None:
        st.info(text("job_market.none"))
        return
    st.write(text("job_market.intro", year=summary["fiscal_year"]))
    # Both modes show this, because high demand is easily mistaken for a strong petition.
    st.warning(text("job_market.limits"))
    programs = text("job_market.programs")
    program = st.segmented_control(text("job_market.program"), list(programs), default="perm", required=True, key="market_program", format_func=programs.get)
    st.caption(text(f"job_market.program_help.{program}"))
    jobs = job_market_service.occupations(summary, program)
    # One key for each program, because the two have different lists of occupations.
    code = st.selectbox(text("job_market.occupation"), list(jobs), key=f"market_job_{program}", format_func=lambda c: jobs[c]["title"])
    one_occupation(jobs[code])
    if common.professional():
        whole_program(summary["programs"][program])
        quality(summary, program)
    st.caption(text("job_market.source", date=date.fromisoformat(summary["made_at"]).strftime("%d %b %Y")))
    st.link_button(text("job_market.open_source"), summary["source"])


def dollars(value: int | None) -> str:
    """Pay in dollars, or words when there were too few cases for a typical value."""
    return text("job_market.few") if value is None else f"${value:,}"


def pay_range(line: dict) -> str:
    """The pay that the middle half of the cases offered, in thousands, so that it fits into its box."""
    if line["pay_low"] is None:
        return text("job_market.few")
    return text("job_market.range", low=f"${line['pay_low'] / 1000:.0f}k", high=f"${line['pay_high'] / 1000:.0f}k")


def one_occupation(job: dict) -> None:
    """Three numbers, then the largest employers and states."""
    # The range is the longest value, so it gets the widest column.
    values = {"cases": f"{job['cases']:,}", "pay_middle": dollars(job["pay_middle"]), "pay_range": pay_range(job)}
    for column, (name, value) in zip(st.columns([2, 2, 3]), values.items()):
        column.metric(text(f"job_market.{name}"), value, border=True, help=text(f"job_market.help.{name}"))
    for column, part in zip(st.columns(2), ("employers", "states")):
        with column.container(border=True, height="stretch"):
            st.markdown(f"**{text(f'job_market.top_{part}')}**")
            for line in job[part]:
                # Employer names come from the official file, so they are shown as plain words.
                st.markdown(f"{common.safe(line['name'])}: {line['cases']:,}")


def table(lines: list[dict], first: str) -> None:
    """All lines of one list, largest first."""
    st.dataframe([{text(f"job_market.table.{first}"): line.get("title") or line["name"], text("job_market.table.cases"): line["cases"],
                   text("job_market.table.pay"): dollars(line["pay_middle"]), text("job_market.table.range"): pay_range(line)}
                  for line in lines], hide_index=True, width="stretch")


def whole_program(program: dict) -> None:
    """The totals and the full lists, for people who want to compare."""
    st.subheader(text("job_market.all"))
    names = text("job_market.decisions")
    values = {names[k]: f"{program['decisions'].get(k, 0):,}" for k in names}
    share = job_market_service.share_certified(program["decisions"])
    if share is not None:
        values[text("job_market.share")] = f"{share:.1%}"
    for column, (name, value) in zip(st.columns(len(values)), values.items()):
        column.metric(name, value, border=True)
    st.caption(text("job_market.share_help"))
    for tab, part in zip(st.tabs([text(f"job_market.table.{p}") for p in ("occupations", "states", "employers")]), ("occupations", "states", "employers")):
        with tab:
            table(program[part], part)


def quality(summary: dict, program: str) -> None:
    """What the checks in Databricks found before the numbers came here."""
    words, results = text("job_market.checks"), text("job_market.results")
    with st.expander(text("job_market.quality")):
        st.write(text("job_market.quality_text"))
        # Only checks and results that this version has words for are shown.
        st.dataframe([{text("job_market.table.check"): words[q["check"]], text("job_market.table.value"): f"{q['value']:.1%}",
                       text("job_market.table.limit"): f"{q['limit']:.0%}", text("job_market.table.result"): results[q["result"]]}
                      for q in summary["quality"] if q["program"] == program and q["check"] in words and q["result"] in results],
                     hide_index=True, width="stretch")
        st.caption(text("job_market.files", files=", ".join(summary["files"])))
