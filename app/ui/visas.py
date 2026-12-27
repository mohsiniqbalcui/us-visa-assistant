"""Visa types: compare them, read what each one asks for, and go through its checklist."""
from datetime import date

import streamlit as st

from app.agents.research_agent import stale
from app.domain import checklist
from app.rag.faiss_store import DEFAULT_VISA
from app.rag.ingestion import load_sources
from app.resources import load, text
from app.services.bulletin_service import out_of_date
from app.services.checklist_service import all_visas, make_checklist, need_line, step_line
from app.ui import common


def show() -> None:
    st.title(text("visas.title"))
    st.write(text("visas.intro"))
    visas = choose_family()
    # The wide table is one click away in Simple mode.
    if common.professional():
        compare_table(visas)
    else:
        with st.expander(text("visas.compare")):
            compare_table(visas)
    # Streamlit forgets a widget when its page closes, so the choice is kept under its own name too.
    # Other pages also start with the same visa type.
    ids, session = list(visas), st.session_state
    if session.get("pick_visa") not in ids:
        session.pick_visa = session.visa if session.get("visa") in ids else ids[0]
    chosen = st.selectbox(text("visas.pick"), ids, key="pick_visa", format_func=lambda i: visas[i]["name"])
    st.session_state.visa = chosen
    details(visas[chosen])


def choose_family() -> dict[str, dict]:
    """Let people start from their situation, because most do not know the visa names."""
    families = load("visas")["families"]
    family = st.selectbox(text("visas.situation"), [None, *families],
                          format_func=lambda f: families[f] if f else text("visas.every"))
    return {i: v for i, v in all_visas().items() if family in (None, v["family"])}


def compare_table(visas: dict[str, dict]) -> None:
    """The main differences side by side."""
    kinds = load("visas")["kinds"]
    st.table([{text("visas.table.name"): v["name"], text("visas.table.kind"): kinds[v["kind"]],
               **{text(f"visas.table.{column}"): v[column] for column in ("files", "job_offer", "labor", "stay")}}
              for v in visas.values()])


def details(visa: dict) -> None:
    """Everything about one visa type."""
    st.header(visa["name"])
    st.write(visa["about"])
    if visa.get("full_check"):
        # EB-2 NIW keeps its own detailed questions, assessment and plan.
        st.info(text("visas.full_check"))
        st.page_link(st.session_state.pages["profile"], label=text("visas.open_full_check"))
    else:
        st.info(visa["note"])
        show_checklist(visa)
    if visa.get("line"):
        waiting_line(visa["line"])
    show_sources(visa["id"])


def show_checklist(visa: dict) -> None:
    """The items of one visa type, then the result. Answers are saved as soon as they change."""
    st.subheader(text("visas.checklist"))
    st.caption(f"{text('visas.checklist_help')} {text('visas.' + common.place())}")
    saved = common.repository().load_checklist(visa["id"])
    answers = {}
    for group in visa["groups"]:
        with st.container(border=True):
            st.markdown(f"**{group['title']}**")
            st.caption(need_line(group))
            for item in checklist.group_items(group):
                key = f"c_{visa['id']}_{item['id']}"
                # Fill in the saved answer only when the page opens, so a new click always wins.
                if key not in st.session_state and saved.get(item["id"]) in checklist.ANSWERS:
                    st.session_state[key] = saved[item["id"]]
                choice = st.radio(item["text"], checklist.ANSWERS, index=None, horizontal=True, key=key,
                                  format_func=lambda a: text(f"visas.answers.{a}"))
                st.caption(text("visas.proof", proof=item["proof"]))
                if choice:
                    answers[item["id"]] = choice
    if answers != saved:
        common.repository().save_checklist(visa["id"], answers)
        # Only the visa type counts, and not the answers.
        common.count("visa", [visa["id"]])
    show_result(visa, answers)


def show_result(visa: dict, answers: dict) -> None:
    """What the answers add up to, and what to do next."""
    result = checklist.evaluate(visa, answers)
    st.subheader(text("visas.result"))
    with st.container(border=True):
        st.markdown(f"**{text('visas.states.' + result['state'] + '.title')}**")
        st.write(text(f"visas.states.{result['state']}.text"))
        for group in result["groups"]:
            key = "visas.group_instead" if group["instead"] else "visas.group_count"
            st.write(text(key, title=group["title"], met=group["met"], need=group["need"], proven=group["proven"]))
    if result["steps"]:
        st.markdown(f"**{text('visas.next')}**")
        st.markdown("\n".join(f"- {step_line(s)}" for s in result["steps"]))
    if result["state"] != "not_started":
        st.download_button(text("visas.download"), make_checklist(visa, answers, visa_sources(visa["id"])),
                           file_name=f"checklist_{visa['id']}.md", mime="text/markdown")


def waiting_line(line: str) -> None:
    """The monthly Visa Bulletin dates. They turn into a warning once the month has passed."""
    bulletin = load("bulletin")
    st.subheader(text("visas.line"))
    if out_of_date():
        st.warning(text("assessment.line_old", month=bulletin["month"]))
    else:
        st.write(text("visas.line_help", month=bulletin["month"]))
        dates = bulletin["lines"][line]
        st.table([{text("visas.line_country"): name, text("visas.line_final"): dates["final"][key],
                   text("visas.line_filing"): dates["filing"][key]} for key, name in load("pipeline")["countries"].items()])
    st.link_button(text("visas.line_open"), bulletin["url"])


def visa_sources(visa_id: str) -> list[dict]:
    """The official sources about one visa type."""
    return [s for s in load_sources(common.settings().knowledge_dir) if visa_id in s.get("visas", [DEFAULT_VISA])]


def show_sources(visa_id: str) -> None:
    """Links to the official pages, with a warning when nobody rechecked them for a while."""
    st.subheader(text("visas.sources"))
    sources = visa_sources(visa_id)
    old = stale(sources, date.today())
    if old:
        st.warning(text("assessment.stale", names=", ".join(old)))
    st.markdown("\n".join(f"- [{s['short_title']}]({s['url']}). {common.last_checked(s['accessed'])}" for s in sources))
    # The Ask page starts with this visa type.
    st.page_link(st.session_state.pages["ask"], label=text("visas.ask"))
