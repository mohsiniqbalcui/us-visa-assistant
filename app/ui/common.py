"""Things every screen shares: services, session data and small display helpers."""
import os
from datetime import date

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from app.config import Settings, load_settings
from app.database.repository import Repository
from app.domain.guard import tricks
from app.llm.model_factory import make_llm
from app.llm.private import Hider, PrivateLLM, known_name
from app.rag.embeddings import make_embedder
from app.rag.retrieval import GuidanceIndex, ResumeIndex
from app.resources import color, load, text
from app.services.case_service import may_switch_off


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


def repository() -> Repository:
    """The saved database, or one in memory for this visitor only, so visitors never see each other's data."""
    if settings().save_data:
        return saved_repository()
    if "repository" not in st.session_state:
        st.session_state.repository = Repository()
    return st.session_state.repository


def place() -> str:
    """Picks the wording that tells people where their data is."""
    return "saved" if settings().save_data else "visit"


@st.cache_resource
def model():
    return make_llm(settings())


def words() -> dict:
    """The questionnaire texts."""
    return load("questionnaire")


def start_session() -> None:
    """Prepare the data for this visit. Documents and their index live only here."""
    if "profile" not in st.session_state:
        st.session_state.profile = repository().load_profile()
        st.session_state.documents = []
        st.session_state.resume = ResumeIndex(guidance().embedder)
        st.session_state.result = None
        st.session_state.consent = False
        st.session_state.case = None


def mode_switch() -> None:
    """Simple or Professional, at the top of every page. Simple is the start for new users."""
    with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center"):
        st.caption(text("mode.professional_help" if professional() else "mode.simple_help"), width="content")
        st.segmented_control(text("mode.label"), ["simple", "professional"], default="simple", required=True, key="mode",
                             format_func=lambda m: text(f"mode.{m}"), label_visibility="collapsed")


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
    """Ask in the sidebar before anything is sent to a hosted model."""
    llm = model()
    if llm is None:
        return
    with st.sidebar:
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
