"""Red team: runs every attack live and shows what stopped it."""
import streamlit as st

from app.resources import color, text
from app.services import red_team_service
from app.ui import common

GROUPS = ("files", "ai", "privacy", "identity")


def show() -> None:
    session = st.session_state
    st.title(text("red_team.title"))
    st.write(text("red_team.intro"))
    st.caption(text("red_team.worst_case"))
    if st.button(text("red_team.again" if session.get("attacks") else "red_team.run"), type="primary", key="run_attacks"):
        session.attacks = run()
    if session.get("attacks"):
        show_results(session.attacks)
    st.subheader(text("red_team.limits_title"))
    st.markdown("\n".join(f"- {line}" for line in text("red_team.limits")))


def run() -> dict:
    """Run the attacks one after another and move the progress bar."""
    steps, results = red_team_service.steps(), []
    bar = st.progress(0.0, text=text("red_team.running"))
    for number, step in enumerate(steps, start=1):
        results += step()
        bar.progress(number / len(steps), text=text("red_team.running"))
    bar.empty()
    return {"results": results, "alarms": red_team_service.false_alarms()}


def show_results(attacks: dict) -> None:
    """The counts, then every attack in its group."""
    results, (alarms, texts) = attacks["results"], attacks["alarms"]
    columns = st.columns(4)
    for column, outcome in zip(columns, red_team_service.OUTCOMES):
        column.metric(text(f"red_team.outcomes.{outcome}"), text("red_team.of", part=sum(r["outcome"] == outcome for r in results), total=len(results)),
                      border=True, help=text(f"red_team.outcome_help.{outcome}"))
    columns[3].metric(text("red_team.alarms"), text("red_team.of", part=alarms, total=texts), border=True, help=text("red_team.alarms_help"))
    for group in GROUPS:
        st.subheader(text(f"red_team.groups.{group}"))
        for item in results:
            if item["group"] == group:
                attack_card(item)


def attack_card(item: dict) -> None:
    """One attack: the trick, what stopped it, and the file to try it by hand."""
    words, outcome = text(f"red_team.attacks.{item['id']}"), item["outcome"]
    with st.container(border=True):
        label = common.badge(text(f"red_team.outcomes.{outcome}"), color(f"attack.{outcome}"), color(f"on_attack.{outcome}"))
        st.markdown(f"**{words['title']}** {label}", unsafe_allow_html=True)
        st.write(words["trick"])
        st.markdown(f"**{text('red_team.happened')}:** {text('red_team.happened_kinds.' + item['happened'])}")
        if item["without"]:
            st.markdown(f"**{text('red_team.without')}:** {text('red_team.without_kinds.' + item['without'])}")
        for found in item["caught"]:
            # Attack texts are shown as plain words, like everything that comes out of a file.
            st.caption(text("red_team.caught"))
            st.markdown("> " + common.safe(found["text"]))
        if item["file"]:
            name, data, mime = item["file"]
            st.download_button(text("red_team.download"), data, name, mime, key=f"file_{item['id']}", help=text("red_team.download_help"), on_click="ignore")
