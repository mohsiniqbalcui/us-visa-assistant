"""Home: the story for new visitors. It shows the limits of US visas while people scroll, and ends with the first step."""
import math
from html import escape
from urllib.parse import quote

import streamlit as st

from app.resources import color, load, text
from app.services.cv_parser import PICTURES
from app.services.path_service import facts
from app.ui import common, documents, history, steps


def words(key: str):
    """A list or group of texts from the "front" part of strings.yaml."""
    return load("strings")["front"][key]


def show() -> None:
    hero()
    problems()
    picker()
    rights()
    how()
    start_now()


def pattern() -> str:
    """Fine interwoven lines, like the security print on a visa, as the background of the first panel."""
    lines = []
    for ring in range(16):
        # Each line is a circle that swings in and out. The next one is turned a little further.
        points = []
        for step in range(0, 361, 3):
            angle = math.radians(step)
            radius = 210 + 62 * math.sin(7 * angle + ring * math.pi / 8)
            points.append(f"{300 + radius * math.cos(angle):.0f},{300 + radius * math.sin(angle):.0f}")
        lines.append(f"<polygon points='{' '.join(points)}'/>")
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' width='600' height='600' viewBox='0 0 600 600' fill='none' "
           f"stroke='{color('site.ink_line')}' stroke-width='.7' opacity='.6'>{''.join(lines)}</svg>")
    return f"url(\"data:image/svg+xml,{quote(svg)}\")"


def hero() -> None:
    """What the app does in one sentence, the first step, and an example of what people get."""
    st.html(f"<style>.st-key-hero {{ background-image: {pattern()}; }}</style>")
    with st.container(key="hero"):
        left, right = st.columns([7, 5], gap="large", vertical_alignment="center")
        with left:
            st.html(f"<h1>{escape(text('front.title'))}</h1><p class='lead'>{escape(text('front.intro'))}</p>")
            # People who have started already go straight to their next step.
            started = st.session_state.get("member") or "done" in steps.current().values()
            if st.button(text("front.continue" if started else "front.start"), key="hero_start", type="primary"):
                steps.go_on() if started else steps.go("resume")
        e = {key: escape(value) for key, value in words("example").items()}
        right.html(f"<div class='card'><p class='tag'>{e['label']}</p><p class='have'>{e['status']}</p><p class='limit'>{e['limits']}</p>"
                   f"<p class='wish'>{e['wish']}</p>"
                   f"<div class='row'><b>{e['first']}</b><span>{e['first_text']}</span></div>"
                   f"<div class='row'><b>{e['second']}</b><span>{e['second_text']}</span></div></div>")


def problems() -> None:
    """Four limits, each with its number and what the app does about it. The waiting line comes from this month's bulletin."""
    bulletin = load("bulletin")
    values = {"date": bulletin["lines"]["eb2"]["final"]["india"], "month": bulletin["month"]}
    items = "".join(f"<li><p class='mark'>{escape(p['mark'].format(**values))}</p><h3>{escape(p['title'])}</h3>"
                    f"<p>{escape(p['text'].format(**values))}</p><p class='answer'>{escape(p['answer'])}</p></li>" for p in words("problems"))
    st.html(f"<section class='part limits'><header><h2>{escape(text('front.problems_title'))}</h2>"
            f"<p class='lead'>{escape(text('front.problems_intro'))}</p></header><ol>{items}</ol></section>")


def picker() -> None:
    """People choose their own visa and see its limits. The choice goes along to the next page."""
    statuses = facts()["statuses"]
    with st.container(key="pick"):
        st.html(f"<h2 class='section-title'>{escape(text('front.pick_title'))}</h2>")
        st.markdown(text("front.pick_intro"))
        chosen = st.pills(text("front.pick_label"), list(statuses), default="h1b", required=True, key="pick_status",
                          format_func=lambda s: statuses[s]["name"], label_visibility="collapsed")
        st.html("<ul class='pains'>" + "".join(f"<li>{escape(p)}</li>" for p in statuses[chosen]["problems"]) + "</ul>")
        label = text("front.pick_start_outside") if chosen == "outside" else text("front.pick_start", name=statuses[chosen]["name"])
        if st.button(label, key="pick_go", type="primary"):
            common.save_situation({**st.session_state.situation, "status": chosen})
            # The question on the next page has to start with this answer.
            st.session_state.pop("w_status", None)
            steps.go("visa")


def rights() -> None:
    """The same rights on three kinds of status, so a switch gets a meaning."""
    data = facts()
    columns = {text("front.gain_h1b"): data["statuses"]["h1b"]["now"], text("front.gain_o1a"): data["statuses"]["o1"]["now"],
               text("front.gain_green"): {**{goal: [value, ""] for goal, value in data["visas"]["eb2_niw"]["gives"].items()},
                                          # Not every green card works without an employer, so this cell says which ones do.
                                          "self_file": ["part", text("front.gain_self")]}}
    st.html(f"<section class='part'><h2>{escape(text('front.gain_title'))}</h2><p class='lead'>{escape(text('front.gain_intro'))}</p>"
            f"{rights_table({g: v['label'] for g, v in data['goals'].items()}, columns)}</section>")


def rights_table(goals: dict, columns: dict) -> str:
    """One row for each right and one column for each status. Only our own words go into this HTML."""
    styles = {"yes": "yes", "part": "part-word", "no": "no"}
    head = "".join(f"<th>{escape(name)}</th>" for name in columns)
    rows = ""
    for goal, label in goals.items():
        cells = "".join(f"<td data-name='{escape(name, quote=True)}'><span class='{styles[v[goal][0]]}'>{escape(text('start.given.' + v[goal][0]))}</span>"
                        f"<small>{escape(v[goal][1])}</small></td>" for name, v in columns.items())
        rows += f"<tr><th scope='row'>{escape(label)}</th>{cells}</tr>"
    return f"<div class='rights'><table><thead><tr><th></th>{head}</tr></thead><tbody>{rows}</tbody></table></div>"


def how() -> None:
    """How it works, in the order people do it."""
    items = "".join(f"<li><h3>{escape(s['title'])}</h3><p>{escape(s['text'])}</p></li>" for s in words("how"))
    st.html(f"<section class='part'><h2>{escape(text('front.how_title'))}</h2><ol class='how'>{items}</ol></section>")


def start_now() -> None:
    """The end of the story is the first step itself: the resume, and an account for those who want one."""
    session = st.session_state
    with st.container(key="now"):
        st.html(f"<h2 class='section-title'>{escape(text('front.now_title'))}</h2>")
        left, right = st.columns(2, gap="large")
        with left:
            st.markdown(f"#### {text('front.now_resume')}")
            st.write(text("front.now_resume_text"))
            if resume_form("front"):
                steps.go("resume")
        with right:
            st.markdown(f"#### {text('front.now_account')}")
            if session.get("member"):
                st.write(text("front.now_member", name=common.safe(session.member["name"])))
                if st.button(text("front.now_open"), key="now_on", icon=":material/arrow_forward:"):
                    steps.go_on()
            elif common.accounts_on():
                st.write(text("front.now_account_text"))
                history.account_forms(new_first=True)
            else:
                st.write(text("front.now_account_off"))


def resume_form(name: str) -> bool:
    """Upload one resume. It goes the same protected way as every other document. True when it was added."""
    with st.form(f"{name}_resume", clear_on_submit=True, border=False):
        file = st.file_uploader(text("start.resume_upload"), type=["pdf", "docx", "txt", *PICTURES])
        sent = st.form_submit_button(text("start.resume_add"), type="primary")
    if not (sent and file):
        return False
    with st.spinner(text("documents.opening", name=common.safe(file.name))):
        return documents.add_upload(file.name, file.getvalue(), "resume")
