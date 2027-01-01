"""Your history: how the results changed over time, and the account that keeps them between visits."""
import streamlit as st

from app.domain import rules
from app.domain.identity import MIN_PASSWORD
from app.resources import text
from app.services.member_service import MemberError
from app.ui import common, steps
from app.ui.dashboard import delete_box


def show() -> None:
    session = st.session_state
    st.title(text("history.title"))
    st.write(text("history.intro"))
    if session.get("member"):
        left, right = st.columns([4, 1], vertical_alignment="center")
        left.markdown(text("history.signed_in", name=common.safe(session.member["name"])))
        if right.button(text("history.sign_out"), key="member_out", width="stretch"):
            common.close_account()
            st.rerun()
        if st.button(text("front.continue"), type="primary", key="history_on", icon=":material/arrow_forward:"):
            steps.go_on()
    results = common.repository().history()
    if results:
        progress(results)
    else:
        st.info(text("history.none"))
        st.page_link(session.pages["assessment"])
    if common.accounts_on() and not session.get("member"):
        st.warning(text("history.not_saved"))
        # Somebody who signs in here wants to see the history, so the page stays.
        account_forms(lead_on=False)
    elif common.place() == "visit":
        st.caption(text("history.only_visit"))
    delete_box()


def progress(results: list[dict]) -> None:
    """The first and the newest result side by side, then the whole list."""
    first, latest = results[-1], results[0]
    if len(results) > 1:
        st.subheader(text("history.progress"))
        for column, area in zip(st.columns(len(rules.AREAS)), rules.AREAS):
            with column.container(border=True, height="stretch"):
                st.markdown(f"**{common.words()['areas'][area]['name']}**")
                for key, result in (("first", first), ("now", latest)):
                    st.caption(text(f"history.{key}", date=result["when"].strftime("%d %b %Y")))
                    common.show_label(result["levels"][area])
    st.subheader(text("history.all"))
    areas = common.words()["areas"]
    st.table([{text("history.when"): r["when"].strftime("%d %b %Y"), text("history.result"): text(f"readiness.{r['readiness']}.title"),
               **{areas[a]["name"]: text(f"levels.{r['levels'][a]}") for a in rules.AREAS}} for r in results])


def account_forms(new_first: bool = False, lead_on: bool = True) -> None:
    """Sign in, or make an account. What is saved stands there before anybody agrees. lead_on opens the next step after a sign-in."""
    accounts = common.members()
    if accounts is None:
        st.error(text("history.database_down"))
        return
    # New visitors see the form for a new account first.
    names = [text("history.sign_in"), text("history.join")]
    old, new = reversed(st.tabs(names[::-1])) if new_first else st.tabs(names)
    with old, st.form("member_sign_in"):
        name = st.text_input(text("history.username"), max_chars=30, key="member_name", autocomplete="username")
        password = st.text_input(text("history.password"), type="password", max_chars=200, key="member_password", autocomplete="current-password")
        st.caption(text("history.replaces"))
        if st.form_submit_button(text("history.sign_in"), type="primary"):
            finish(lambda: accounts.enter(name, password), name, new=False, lead_on=lead_on)
    with new, st.form("member_join"):
        name = st.text_input(text("history.username"), max_chars=30, key="join_name", autocomplete="username", help=text("history.username_help"))
        password = st.text_input(text("history.password_new", count=MIN_PASSWORD), type="password", max_chars=200, key="join_password", autocomplete="new-password")
        again = st.text_input(text("history.again"), type="password", max_chars=200, key="join_again", autocomplete="new-password")
        st.markdown(f"**{text('history.what_title')}**")
        st.write(text("history.what"))
        st.write(text("history.no_reset"))
        agreed = st.checkbox(text("history.agree"), key="join_agree")
        st.caption(text("history.keeps"))
        if st.form_submit_button(text("history.join"), type="primary"):
            if agreed:
                finish(lambda: accounts.join(name, password, again), name, new=True)
            else:
                st.error(text("history.must_agree"))


def finish(open_it, name: str, new: bool, lead_on: bool = True) -> None:
    """Open the account and lead to the next step, or say why that does not work."""
    try:
        number = open_it()
    except MemberError as error:
        st.error(text(f"history.errors.{error}"))
        return
    common.open_account(number, name.strip().lower(), new)
    if lead_on:
        st.session_state.welcome = {"kind": "new" if new else "back"}
        steps.go_on()
    st.rerun()
