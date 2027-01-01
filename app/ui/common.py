"""Things every screen shares: services, session data and small display helpers."""
import logging
import os
import time
from datetime import date
from string import Template

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError
from streamlit.errors import StreamlitSecretNotFoundError

from app.config import Settings, load_settings
from app.database.repository import Repository, is_postgres, make_engine
from app.domain.guard import tricks
from app.llm.model_factory import make_llm
from app.llm.private import Hider, PrivateLLM, known_name
from app.rag.embeddings import make_embedder
from app.rag.retrieval import GuidanceIndex, ResumeIndex
from app.resources import HERE as RESOURCES, color, load, text
from app.services.account_service import IDLE_SECONDS
from app.services.case_service import may_switch_off
from app.services.checklist_service import all_visas
from app.services.member_service import Members, bring_along
from app.services.usage_service import Usage

log = logging.getLogger(__name__)


@st.cache_resource
def settings() -> Settings:
    """Read .env on a computer, or the Secrets box when the app is hosted on Streamlit."""
    try:
        for name, value in st.secrets.items():
            if isinstance(value, str):
                os.environ.setdefault(name, value)
    except StreamlitSecretNotFoundError:
        pass  # normal on a computer, where .env is used
    return load_settings()


@st.cache_resource(show_spinner=text("home.loading"))
def guidance() -> GuidanceIndex:
    """Load the embedding model and the official sources once for the whole app."""
    return GuidanceIndex(make_embedder(settings().embedding_model), settings().knowledge_dir, settings().index_dir)


@st.cache_resource
def saved_repository() -> Repository:
    """The database file on this computer."""
    return Repository(settings().database_url)


@st.cache_resource(show_spinner=False)
def _usage() -> Usage:
    return Usage(make_engine(settings().database_url))


def usage() -> Usage | None:
    """The counters, or None when they are switched off or their database does not answer."""
    if not settings().usage_numbers:
        return None
    try:
        return _usage()
    except SQLAlchemyError as error:
        log.warning("The database for usage numbers does not answer (%s).", type(error).__name__)
        return None


def count(event: str, items: list[str]) -> None:
    """Count each thing once per visit, so one person who clicks often does not change the picture.

    What was counted is remembered only in this visit and never stored together.
    """
    counted = st.session_state.setdefault("counted", set())
    fresh = [i for i in dict.fromkeys(items) if (event, i) not in counted]
    if fresh and (counters := usage()):
        counted.update((event, i) for i in fresh)
        counters.add(event, fresh)


def accounts_on() -> bool:
    """Applicants can make an account when a PostgreSQL database is set up and the app does not belong to one person alone."""
    return is_postgres(settings().database_url) and not settings().save_data


@st.cache_resource(show_spinner=False)
def _members() -> Members:
    return Members(make_engine(settings().database_url))


def members() -> Members | None:
    """The accounts, or None while the database does not answer. A failure is not remembered, so the next click tries again."""
    try:
        return _members()
    except SQLAlchemyError as error:
        # Only the kind of the error goes into the log, because its text can hold the address of the database.
        log.warning("The database for accounts does not answer (%s).", type(error).__name__)
        return None


def open_account(member_id: int, username: str, new: bool) -> None:
    """Show the data of this account from now on. A new account starts with the answers of the visit."""
    session, saved = st.session_state, members().data(member_id)
    if new:
        bring_along(repository(), saved, list(all_visas()))
    session.repository, session.member = saved, {"id": member_id, "name": username}
    session.member_seen = time.monotonic()
    session.profile, session.result = saved.load_profile(), None
    session.situation = saved.load_situation()
    # The step bar looks again what this account has finished.
    for key in ("has_result", "topic", "start_step"):
        session.pop(key, None)
    forget_widgets()


def account_gone() -> bool:
    """True when the account was deleted in another window. A database that does not answer is no reason to sign out."""
    try:
        accounts = members()
        return accounts is not None and not accounts.exists(st.session_state.member["id"])
    except SQLAlchemyError:
        return False


def close_account() -> None:
    """Sign out. Everything of this visit goes too, so the next person at the computer sees nothing."""
    mode = st.session_state.get("mode")
    st.session_state.clear()
    if mode:
        st.session_state.mode = mode


def forget_widgets() -> None:
    """Drop the answers that the question widgets remember, so the pages show the saved ones."""
    for key in [k for k in st.session_state if str(k).startswith(("w_", "c_"))]:
        del st.session_state[key]


def repository() -> Repository:
    """The saved database, or one in memory for this visitor only, so visitors never see each other's data.

    After a sign-in, the visitor's own repository is the one of the account.
    """
    if settings().save_data:
        return saved_repository()
    if "repository" not in st.session_state:
        st.session_state.repository = Repository()
    return st.session_state.repository


def place() -> str:
    """Picks the wording that tells people where their data is."""
    if settings().save_data:
        return "saved"
    return "account" if st.session_state.get("member") else "visit"


@st.cache_resource
def model():
    return make_llm(settings())


def words() -> dict:
    """The questionnaire texts."""
    return load("questionnaire")


def start_session() -> None:
    """Prepare the data for this visit. Documents and their index live only here."""
    if st.session_state.get("member"):
        # A forgotten open screen signs itself out, like the reviewer page does.
        if time.monotonic() - st.session_state.member_seen > IDLE_SECONDS or account_gone():
            close_account()
        else:
            st.session_state.member_seen = time.monotonic()
    if "profile" not in st.session_state:
        st.session_state.profile = repository().load_profile()
        st.session_state.situation = repository().load_situation()
        st.session_state.documents = []
        st.session_state.resume = ResumeIndex(guidance().embedder)
        st.session_state.result = None
        st.session_state.consent = False
        st.session_state.case = None


def page_style() -> None:
    """Load our own style sheet with the colors from colors.yaml."""
    css = (RESOURCES / "style.css").read_text(encoding="utf-8")
    st.html(f"<style>{Template(css).substitute(load('colors')['site'])}</style>")


def logo() -> None:
    """The name of the app at the left of the header, with a small mark: a path that leaves a closed ring."""
    st.logo(f"<svg xmlns='http://www.w3.org/2000/svg' width='236' height='32' viewBox='0 0 236 32'>"
            f"<path d='M21 7.5A11 11 0 1 0 25 16' fill='none' stroke='{color('site.ink')}' stroke-width='3.5' stroke-linecap='round'/>"
            f"<path d='M14 16 29 4m-8 0h8v8' fill='none' stroke='{color('theme.primary')}' stroke-width='3.5' stroke-linecap='round' stroke-linejoin='round'/>"
            f"<text x='42' y='22.5' font-family='system-ui, sans-serif' font-size='19' font-weight='700' fill='{color('site.ink')}'>{text('app.name')}</text></svg>",
            size="large")


def save_situation(situation: dict) -> None:
    """Keep the current visa, its dates and the wishes, for this visit or in the account."""
    st.session_state.situation = situation
    repository().save_situation(situation)


def day(value) -> str:
    """A date in words, such as 01 Jan 2027."""
    return date.fromisoformat(str(value)).strftime("%d %b %Y")


def top_row() -> None:
    """The switch between Simple and Professional, and the agreement for the AI. Main puts it above or below the page."""
    with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", key="top_row"):
        if st.session_state.get("member"):
            st.page_link(st.session_state.pages["history"], label=safe(st.session_state.member["name"]), icon=":material/account_circle:", width="content")
        st.caption(text("mode.professional_help" if professional() else "mode.simple_help"), width="content")
        # The choice is kept under its own name, because Streamlit can forget a widget when the page changes.
        st.session_state.setdefault("mode_box", st.session_state.setdefault("mode", "simple"))
        st.segmented_control(text("mode.label"), ["simple", "professional"], required=True, key="mode_box", on_change=keep_mode,
                             format_func=lambda m: text(f"mode.{m}"), label_visibility="collapsed")
        consent_box()


def keep_mode() -> None:
    """Runs right after a click on the switch, before the page is drawn."""
    st.session_state.mode = st.session_state.mode_box


def professional() -> bool:
    """True when the person wants every detail. Warnings never depend on this."""
    return st.session_state.get("mode") == "professional"


def next_step(page: str) -> None:
    """The way to the next page, at the end of a finished step."""
    st.page_link(st.session_state.pages[page], label=text("nav.next", page=text(f"nav.{page}")), icon=":material/arrow_forward:")


def allowed_model(guarded: bool = True):
    """The model, but only if it is local or the person agreed to send text to it. Personal details are hidden from it.

    Only the evidence check passes guarded=False, and only for made-up files.
    """
    llm = model()
    if llm is None or (llm.external and not st.session_state.consent):
        return None
    return PrivateLLM(llm, candidate_names()) if guarded else llm


def guarded() -> bool:
    """True unless somebody switched the guardrails off and every open file is made up."""
    return st.session_state.get("guardrails", True) or not may_switch_off(st.session_state.documents)


def hider() -> Hider:
    """Hides the same details as the model wrapper does, for the preview on Your documents."""
    return Hider(candidate_names())


def candidate_names() -> list[str]:
    """The names at the top of the resumes of this visit. They stay readable for the AI."""
    return [name for d in st.session_state.documents if d["kind"] == "resume" and (name := known_name(d["text"]))]


def consent_box() -> None:
    """Ask before anything is sent to a hosted model. The button always says whether the AI is on."""
    llm = model()
    if llm is None:
        return
    agreed = not llm.external or st.session_state.get("consent_box", st.session_state.consent)
    with st.popover(text("consent.is_on" if agreed else "consent.is_off"), icon=":material/smart_toy:"):
        if llm.external:
            # The key differs from the stored value, because Streamlit forgets widget keys.
            st.session_state.consent = st.checkbox(text("consent.label", name="Groq"), value=st.session_state.consent, key="consent_box")
            st.caption(text("consent.help"))
        else:
            st.caption(text("consent.local"))


def safe(value: str) -> str:
    """Show text from documents and models as plain words, without links, images or formulas."""
    for mark in "\\`*_{}[]<>()#+-.!|~$:":
        value = value.replace(mark, "\\" + mark)
    return value.replace("\n", "  \n")


def badge(words: str, background: str, foreground: str) -> str:
    """A small colored label. Only our own words and colors go into this HTML."""
    return (f"<span style='background:{background};color:{foreground};"
            f"margin-right:6px;padding:2px 10px;border-radius:4px;font-weight:600;white-space:nowrap'>{words}</span>")


def label(level: str) -> str:
    """The label for one level of the EB-2 NIW check."""
    return badge(text(f"levels.{level}"), color(f"status.{level}"), color(f"on_status.{level}"))


def evidence_label(status: str) -> str:
    """The label for one claim: proven, weak, missing or not a claim."""
    return badge(text(f"evidence.status.{status}"), color(f"evidence.{status}"), color(f"on_evidence.{status}"))


def show_alerts(alerts: list[dict]) -> None:
    """What was hidden in the files or tried to give orders to the AI. The captured text is shown as plain words."""
    if not alerts:
        return
    if tricks(alerts):
        st.error(f"**{text('guard.title')}.** {text('guard.help')}", icon=":material/gpp_maybe:")
    elif all(a["kind"] == "picture" for a in alerts):
        # A scan or a photo is normal, so the note only asks to compare the words.
        st.info(f"**{text('guard.note_title')}.** {text('guard.picture_help')}", icon=":material/document_scanner:")
    else:
        st.info(f"**{text('guard.note_title')}.** {text('guard.note_help')}", icon=":material/find_in_page:")
    with st.expander(text("guard.show", count=len(alerts))):
        for item in alerts:
            st.markdown(f"**{safe(item['file'])}.** {text('guard.kinds.' + item['kind'])}")
            st.markdown("> " + safe(item["text"]))


def show_label(level: str) -> None:
    st.markdown(label(level), unsafe_allow_html=True)


def last_checked(day) -> str:
    """When a rule was last compared with its official page."""
    return text("pipeline.last_checked", date=date.fromisoformat(str(day)).strftime("%d %b %Y"))


def show_source(chunk: dict) -> None:
    """One official passage with its origin."""
    source = chunk["source"]
    with st.expander(f"{source['short_title']}, {chunk['section']}"):
        st.markdown(safe(chunk["text"]))
        st.caption(last_checked(source["accessed"]))
        st.link_button(text("ask.open_source"), source["url"])


def question_names(ids: list[str]) -> str:
    """The question texts for a list of question ids."""
    return " ".join(q["text"] for q in words()["questions"] if q["id"] in ids)
