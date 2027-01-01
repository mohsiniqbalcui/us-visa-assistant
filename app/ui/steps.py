"""The step bar with the check marks, and the buttons that lead from one step to the next."""
import streamlit as st

from app.domain import journey, rules
from app.resources import text
from app.ui import common

# The page of each step. The first three are parts of the page "Find my visa".
PAGES = {"account": "start", "resume": "start", "visa": "start", "questions": "profile", "proof": "documents",
         "result": "assessment", "plan": "plan"}


def all_steps() -> tuple[str, ...]:
    """The step about the account exists only when the app offers accounts."""
    return journey.STEPS if common.accounts_on() else journey.STEPS[1:]


def current() -> dict[str, str]:
    """Every step with its state, from what is saved and what happened in this visit."""
    session = st.session_state
    # One look into the database is enough for a visit. A new result sets this by itself.
    if "has_result" not in session:
        session.has_result = bool(common.repository().history())
    checks = {"account": session.get("member"), "resume": "resume" in session.situation["reached"], "visa": session.situation["status"],
              "questions": not rules.missing_answers(session.profile["answers"]), "proof": "proof" in session.situation["reached"],
              "result": session.has_result, "plan": "plan" in session.situation["reached"]}
    return journey.states({step for step, done in checks.items() if done}, set(session.situation["skipped"]), all_steps())


def note(field: str, step: str, there: bool = True) -> None:
    """Remember that a step was reached or skipped. Files themselves are never saved, only that there was one."""
    situation = st.session_state.situation
    if (step in situation[field]) != there:
        kept = [s for s in situation[field] if s != step]
        common.save_situation({**situation, field: [*kept, step] if there else kept})


def files_added() -> None:
    """Tick the steps about files. Made-up candidates from the evidence check do not count."""
    kinds = {d["kind"] for d in st.session_state.documents if not d.get("made_up")}
    for kind in ("resume", "proof"):
        if kind in kinds:
            note("reached", kind)


def file_removed() -> None:
    """Take the tick away when the last file of its kind was removed."""
    for kind in ("resume", "proof"):
        if not any(d["kind"] == kind for d in st.session_state.documents):
            note("reached", kind, False)


def go(step: str | None) -> None:
    """Open the page of one step, from its top."""
    if step is None:
        step = "plan"
    if PAGES[step] == "start":
        st.session_state.start_step = step
    st.session_state.scroll_up = st.session_state.get("scroll_up", 0) + 1
    st.switch_page(st.session_state.pages[PAGES[step]])


def go_on() -> None:
    """Open the first step that is not finished."""
    go(journey.next_step(current()))


def bar(here: str) -> None:
    """The steps at the top of a page. Each one is a button, so people can go back and change something."""
    files_added()
    to_top()
    result = current()
    # A skipped step moves the line forward, but it is never counted as done.
    done, skipped = (list(result.values()).count(state) for state in ("done", "skipped"))
    count = text("steps_bar.count_skipped" if skipped else "steps_bar.count", done=done, total=len(result), skipped=skipped)
    with st.container(key="steps", border=True):
        coming = journey.next_step(result)
        st.markdown(f"**{count}** "
                    + (text("steps_bar.all_done") if coming is None else text("steps_bar.coming", step=text(f"steps_bar.names.{coming}"))))
        st.progress((done + skipped) / len(result))
        with st.container(horizontal=True, key="steps_row"):
            for number, (step, state) in enumerate(result.items(), start=1):
                icon = {"done": ":material/check_circle:", "skipped": ":material/remove_circle:"}.get(state, f":material/counter_{number}:")
                if st.button(text(f"steps_bar.names.{step}"), icon=icon, type="tertiary", help=text(f"steps_bar.states.{state}"),
                             key=f"step_{state}_{'here' if step == here else 'away'}_{step}"):
                    go(step)
    welcome(here)


def welcome(here: str) -> None:
    """Right after the account: say that it worked, and what comes next. It stays until the person leaves this step."""
    session = st.session_state
    hello = session.get("welcome")
    if not hello:
        return
    if hello.setdefault("step", here) != here:
        del session.welcome
        return
    st.success(text(f"steps_bar.welcome_{hello['kind']}", name=common.safe(session.member["name"]), step=text(f"steps_bar.names.{here}")),
               icon=":material/waving_hand:")


def foot(here: str, ready: bool = True) -> None:
    """Back and on, at the end of a page. An optional step can be skipped, and it can still be done later."""
    steps = all_steps()
    before, after = journey.neighbour(here, steps, -1), journey.neighbour(here, steps, 1)
    state = current()[here]
    with st.container(horizontal=True, horizontal_alignment="distribute", key="foot"):
        if before and st.button(text("steps_bar.back"), icon=":material/arrow_back:", key="foot_back"):
            go(before)
        if not after:
            return
        label = text("steps_bar.on", step=text(f"steps_bar.names.{after}"))
        if here in journey.OPTIONAL and state not in ("done", "skipped"):
            if st.button(text("steps_bar.skip"), key="foot_skip"):
                note("skipped", here)
                go(after)
        elif ready and st.button(label, type="primary", icon=":material/arrow_forward:", icon_position="right", key="foot_on"):
            go(after)


def locked(title: str, why: str, label: str, step: str) -> None:
    """A page that needs an earlier step first: what is missing in one sentence, and one clear button to get there."""
    with st.container(border=True, key="locked"):
        st.subheader(title)
        st.write(why)
        if st.button(label, type="primary", icon=":material/arrow_forward:", icon_position="right", key="locked_go"):
            # The questions open at the first topic that is not complete.
            st.session_state.pop("topic", None)
            go(step)


def to_top() -> None:
    """Streamlit keeps the scroll position, so a new step would open at its end. The number makes the script run once for each step."""
    number = st.session_state.get("scroll_up", 0)
    if number:
        st.html(f"<script>/* {number} */ document.querySelector('[data-testid=\"stMain\"]').scrollTo(0, 0);</script>", unsafe_allow_javascript=True)


def checklist() -> None:
    """All steps below each other with a sentence each, for the overview."""
    result = current()
    for step, state in result.items():
        with st.container(border=True, horizontal=True, vertical_alignment="center", key=f"list_{state}_{step}"):
            mark = {"done": ":material/check_circle:", "next": ":material/arrow_circle_right:"}.get(state, ":material/radio_button_unchecked:")
            st.markdown(f"{mark} **{text(f'steps_bar.names.{step}')}**  \n{text(f'steps_bar.about.{step}')}", width="stretch")
            st.caption(text(f"steps_bar.states.{state}"), width="content")
            if st.button(text("steps_bar.open_done" if state == "done" else "steps_bar.open"), type="primary" if state == "next" else "secondary",
                         key=f"go_{step}"):
                go(step)
