"""The sign-in at the top of the Reviewer page."""
import time

import streamlit as st

from app.domain.identity import RIGHTS, User
from app.resources import text
from app.services.account_service import IDLE_SECONDS, SignIn, demo_user
from app.ui import common


@st.cache_resource
def service() -> SignIn:
    """Shared by all visitors, so the count of wrong passwords holds for everybody."""
    return SignIn(common.settings().reviewers)


def current_user() -> User | None:
    """Who is signed in on this visit. Too long without a click ends the sign-in."""
    session = st.session_state
    if session.get("user") and time.monotonic() - session.user_seen > IDLE_SECONDS:
        session.user = None
        st.info(text("signin.idle"))
    if session.get("user"):
        session.user_seen = time.monotonic()
    return session.get("user")


def gate() -> User | None:
    """Show who is signed in, or the way to sign in. The page stops when this returns None."""
    user = current_user()
    if user is None:
        sign_in_form()
        return None
    left, right = st.columns([4, 1], vertical_alignment="center")
    left.markdown(text("signin.signed_in", name=common.safe(user.name), role=text(f"review.roles.{user.role}")))
    if right.button(text("signin.out"), key="sign_out", width="stretch"):
        st.session_state.user = None
        st.rerun()
    st.caption(text(f"signin.rights.{user.role}"))
    if not user.checked:
        st.warning(text("signin.demo_note"))
    return user


def start(user: User) -> None:
    """Remember the person for this visit and show the page again."""
    st.session_state.user, st.session_state.user_seen = user, time.monotonic()
    st.rerun()


def sign_in_form() -> None:
    """Name and password, or the demo accounts when nobody has set up real ones."""
    accounts = service()
    if accounts.broken:
        st.error(text("signin.broken", entry=accounts.broken))
        return
    st.subheader(text("signin.title"))
    if accounts.demo:
        st.write(text("signin.demo_intro"))
        for column, role in zip(st.columns(len(RIGHTS)), RIGHTS):
            with column.container(border=True, height="stretch"):
                st.markdown(f"**{text(f'review.roles.{role}')}**")
                st.caption(text(f"signin.rights.{role}"))
                if st.button(text("signin.demo_enter", role=text(f"review.roles.{role}")), key=f"demo_{role}", width="stretch"):
                    start(demo_user(role))
        return
    with st.form("sign_in"):
        username = st.text_input(text("signin.username"), max_chars=80, key="signin_username", autocomplete="username")
        password = st.text_input(text("signin.password"), type="password", max_chars=200, key="signin_password", autocomplete="current-password")
        sent = st.form_submit_button(text("signin.enter"), type="primary")
    if sent:
        user = accounts.enter(username, password)
        if user:
            start(user)
        st.error(text("signin.wrong"))
