"""Find my visa: account, resume, and where the person stands. Then the time left, the options and how to switch."""
from datetime import date

import streamlit as st

from app.domain import journey, paths
from app.resources import color, text
from app.services import path_service
from app.services.case_service import criteria
from app.services.checklist_service import all_visas
from app.services.path_report import make_report
from app.ui import common, history, home, steps


def show() -> None:
    """One step at a time. The step bar or the buttons decide which one."""
    session = st.session_state
    # A resume from the opening page counts before the step is chosen.
    steps.files_added()
    # Without a choice, open the first of the three steps that is not finished.
    here = session.get("start_step")
    if here not in PARTS or here not in steps.all_steps():
        coming = journey.next_step(steps.current())
        here = session.start_step = coming if coming in PARTS else "visa"
    # The bar is filled at the end, so an upload gets its check mark at once.
    top = st.container()
    PARTS[here]()
    with top:
        steps.bar(here)
    steps.foot(here, ready=here != "visa" or bool(session.situation["status"]))


# ---------- The three steps ----------

def account_step() -> None:
    """An account is an offer. Nobody has to make one to see the options."""
    session = st.session_state
    st.title(text("start.account_title"))
    if session.get("member"):
        st.success(text("start.signed_in", name=common.safe(session.member["name"])))
    else:
        st.write(text("start.account_skip"))
        history.account_forms(new_first=True)


def resume_step() -> None:
    """The resume, and what the fixed rules found in it."""
    st.title(text("start.resume_title"))
    st.caption(text("start.privacy"))
    home.resume_form("start")
    found = path_service.resume_record(st.session_state.documents)
    if found is None:
        again = "resume" in st.session_state.situation["reached"]
        st.info(text("start.resume_gone")) if again else st.caption(text("start.resume_none"))
        return
    with st.container(border=True):
        names = [words["label"] for key, words in criteria().items() if key in found["claims"]]
        st.write(text("start.resume_read", points=", ".join(names)) if names else text("start.resume_nothing"))
        if found["years"]:
            st.write(text("start.resume_years", years=found["years"]))
        st.caption(text("start.resume_note"))


def situation_step() -> None:
    """The current visa, its dates, and the wishes. Nothing is kept before the person presses the button."""
    session, data = st.session_state, path_service.facts()
    now, statuses = session.situation, data["statuses"]
    st.title(text("start.now_title"))
    # Streamlit forgets the widgets when the page closes, so they start with the saved values.
    first = {"w_status": now["status"] or None, "w_expiry": read_day(now["expiry"]), "w_job_ended": bool(now["job_end"]),
             "w_job_end": read_day(now["job_end"]), "w_birth": session.profile["answers"].get("birth"), "w_wish": now["wish"],
             "w_goals": now["goals"], **{f"w_fact_{f}": f in now["facts"] for f in data["facts"]}}
    for key, value in first.items():
        session.setdefault(key, value)
    # The wishes found in the description are ticked here, because a widget can only be changed before it is drawn.
    if "found_goals" in session:
        session.w_goals = [g for g in data["goals"] if g in (session.w_goals or []) or g in session.found_goals]
        session.named_goals = session.pop("found_goals")

    status = st.pills(text("start.status"), list(statuses), key="w_status", format_func=lambda s: statuses[s]["name"])
    if status:
        st.caption(statuses[status]["who"])
    left, right = st.columns(2, gap="large")
    inside = not status or statuses[status]["inside"]
    with left:
        if inside:
            st.date_input(text("start.expiry"), key="w_expiry", format="YYYY-MM-DD", help=text("start.expiry_help"),
                          min_value=date(2000, 1, 1), max_value=date(2060, 1, 1))
    with right:
        birth = next(q for q in common.words()["questions"] if q["id"] == "birth")
        names = {o["value"]: o["label"] for o in birth["options"]}
        st.selectbox(text("start.birth"), list(names), key="w_birth", index=None, format_func=names.get, help=text("start.birth_help"))
    # Only some statuses have the 60 days, and only J-1 has the home residence rule.
    if status and statuses[status]["grace"] and st.checkbox(text("start.job_ended"), key="w_job_ended"):
        st.date_input(text("start.job_end"), key="w_job_end", format="YYYY-MM-DD", min_value=date(2000, 1, 1), max_value=date(2060, 1, 1))
    st.markdown(f"**{text('start.facts')}**")
    for fact, label in data["facts"].items():
        if fact != "two_year" or status == "j1":
            st.checkbox(label, key=f"w_fact_{fact}")
    st.text_area(text("start.wish"), key="w_wish", max_chars=1500, height=110, placeholder=text("start.wish_example"))
    st.pills(text("start.goals"), list(data["goals"]), key="w_goals", selection_mode="multi", help=text("start.goals_help"),
             format_func=lambda g: data["goals"][g]["label"])
    if session.get("named_goals"):
        st.caption(text("start.found", goals=", ".join(data["goals"][g]["label"] for g in session.named_goals)))
    if st.button(text("start.find"), type="primary", key="find"):
        save(status, data)
    if now["status"]:
        result(statuses[now["status"]])


def save(status: str | None, data: dict) -> None:
    """Keep the answers. New words in the description are read once, so a wish that somebody takes out stays out."""
    session = st.session_state
    if not status:
        st.error(text("start.choose_status"))
        return
    wish, before = session.w_wish.strip(), session.situation
    found = paths.read_wishes(wish, data["goals"]) if wish != before["wish"] else []
    picked = session.w_goals or []
    ended = data["statuses"][status]["grace"] and session.get("w_job_ended") and session.get("w_job_end")
    expiry = session.get("w_expiry") if data["statuses"][status]["inside"] else None
    common.save_situation({
        **before, "status": status, "expiry": expiry.isoformat() if expiry else "", "job_end": session.w_job_end.isoformat() if ended else "",
        "facts": [f for f in data["facts"] if session.get(f"w_fact_{f}") and (f != "two_year" or status == "j1")],
        "goals": [g for g in data["goals"] if g in picked or g in found], "wish": wish})
    # The country of birth belongs to the profile, so the EB-2 NIW check knows it too.
    if session.w_birth:
        session.profile["answers"]["birth"] = session.w_birth
        common.repository().save_profile(session.profile)
    session.found_goals = [g for g in found if g not in picked]
    st.rerun()


def result(status: dict) -> None:
    """The time left, the limits and the options, as soon as the current visa is known."""
    st.divider()
    time_left(status)
    limits(status)
    options(status)


def read_day(value: str) -> date | None:
    return date.fromisoformat(value) if value else None


# The first three steps of the guide and the function that draws each one.
PARTS = {"account": account_step, "resume": resume_step, "visa": situation_step}


# ---------- The result ----------

def time_left(status: dict) -> None:
    """The time that is left comes first, because it can matter more than the best visa."""
    if not status["inside"]:
        return
    result = paths.clock(st.session_state.situation, status["grace"], date.today())
    show_it = {"past": st.error, "urgent": st.error, "soon": st.warning, "time": st.success, "unknown": st.info}[result["state"]]
    words = text("start.clock.unknown") if result["deadline"] is None else \
        text(f"start.clock.{result['state']}", days=result["days"], date=common.day(result["deadline"]))
    show_it(words, icon=":material/schedule:")
    if result["by_job"]:
        st.caption(text("start.clock.by_job"))


def limits(status: dict) -> None:
    """What the current status means, with its official pages."""
    st.subheader(text("start.limits_title", name=status["name"]))
    st.markdown("\n".join(f"- {p}" for p in status["problems"]))
    situation = st.session_state.situation
    if situation["status"] == "h1b":
        st.info(text("start.same_h1b"), icon=":material/swap_horiz:")
    if "i140" in situation["facts"]:
        st.info(text("start.i140_tip"), icon=":material/lightbulb:")
    st.caption(f"{text('start.limits_sources')}: " + ", ".join(f"[{name}]({url})" for name, url in status["sources"]))


def options(status: dict) -> None:
    """Every visa type in its group. The first group is open, and the last one is one click away."""
    session = st.session_state
    results = path_service.suggestions(session.situation, session.documents)
    st.subheader(text("start.options_title"))
    st.caption(text("start.options_note"))
    if path_service.needs_recheck():
        st.warning(text("start.recheck"))
    if not session.situation["goals"]:
        st.info(text("start.no_goals"))
    for band in paths.BANDS:
        group = [r for r in results if r["band"] == band]
        # An empty first group is worth a sentence. Another empty group is left out.
        if not group and band != "first":
            continue
        st.markdown(common.badge(text(f"start.bands.{band}"), color(f"band.{band}"), color(f"on_band.{band}")), unsafe_allow_html=True)
        st.caption(text(f"start.band_help.{band}") if group else text("start.band_none"))
        for number, result in enumerate(group):
            with st.expander(all_visas()[result["visa"]]["name"], expanded=band == "first" and number == 0):
                option(result, status)
    st.download_button(text("start.download"), make_report(session.situation, results, status, session.profile["answers"].get("birth")),
                       file_name="my_visa_options.md", mime="text/markdown")


def option(result: dict, status: dict) -> None:
    """One visa type: why it is in this group, what it gives, the waiting line and the steps."""
    session, data, visa = st.session_state, path_service.facts(), all_visas()[result["visa"]]
    st.write(visa["about"])
    st.markdown("\n".join(f"- {line}" for line in path_service.reasons(result)))
    goals = {g: data["goals"][g]["label"] for g in result["gives"]}
    if goals:
        st.markdown(f"**{text('start.gains')}**")
        columns = {visa["name"].split(",")[0]: {g: [v, ""] for g, v in result["gives"].items()}}
        if "now" in status:
            columns = {status["name"]: status["now"], **columns}
        st.html(home.rights_table(goals, columns))
        if result["green"]:
            st.caption(text("start.after_green"))
    if result["green"]:
        st.write(path_service.line_words(result["visa"], session.profile["answers"].get("birth")))
    st.markdown(f"**{text('start.how')}**")
    st.markdown("\n".join(f"{n}. {text(f'start.steps.{step}')}" for n, step in enumerate(paths.route(result, status["inside"]), start=1)))
    st.caption(f"{text('start.limits_sources')}: " + ", ".join(f"[{name}]({url})" for name, url in data["switch_sources"]))
    # EB-2 NIW has its own detailed check. The others have a checklist.
    if visa.get("full_check"):
        st.page_link(session.pages["profile"], label=text("start.full_check"), icon=":material/arrow_forward:")
    elif st.button(text("start.checklist"), key=f"open_{result['visa']}"):
        session.visa = result["visa"]
        session.pop("pick_visa", None)
        st.switch_page(session.pages["visas"])
