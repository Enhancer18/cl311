"""CityLink 311: one website for residents and city staff (Phase 3, Parts C and D).

Run from the project folder, with the Ollama app open:
    python -m streamlit run app.py
It opens in your browser at http://localhost:8501.

Start page: "Report or track a problem" (residents) or "Staff sign in".
Resident (no login; they type their phone number first, which links their reports)
    Report a problem: the Phase 3 chatbot (chatbot.py, the same flow as `python main.py phase3`). The first
        message goes through the Phase 2 routing, then Part A collects the details with ollama.chat(). A
        progress bar shows the steps. When the draft is ready, a review card shows it: Confirm saves it with
        Part B (submit_report), Edit corrects it, Cancel discards it.
    My reports: their tickets, each with a status tracker, the city estimate and staff updates.
Staff (username and password)
    Tickets: counts, filters, the ticket list, a ticket's reports and contact details, a one-click
        "next step" button and status updates (Open -> Assigned -> In Progress -> Closed) with a note.
    Test tools: run a messages file (such as data/test_messages.json) through the Phase 2 pipeline, and
        reset the demo tickets.

Staff login: set CL311_STAFF_USER and CL311_STAFF_PASSWORD before starting. If they are not set, the demo
login is  staff / cl311demo  (see the README), so a grader can test it.
Private contact details are saved on the ticket's report for staff only: never shown on resident pages and
never sent to an LLM. Text from residents is escaped before it is put into the page's HTML.
"""
import hmac
import json
import os
import re
from html import escape

import streamlit as st

import chatbot
from llm.status import (STAGE_LABELS, STAGES, TEAM_LABELS, find_ticket, load_tickets, public_ticket,
                        stage_of, update_stage)
from llm.utils import save_data
from main import process_message

STAFF_USER = os.environ.get("CL311_STAFF_USER", "staff")
STAFF_PASSWORD = os.environ.get("CL311_STAFF_PASSWORD", "cl311demo")
TEAM_ICONS = {"public_works": "🚧", "environmental_services": "♻️", "planning_development": "🌳",
              "animal_control": "🐾", "police": "🚓", "customer_service": "☎️", None: "💬"}
CHAT_STEPS = [("issue", "Describe"), ("location", "Where"), ("contact", "Contact"),
              ("additional", "Details"), ("ready", "Review")]
EXAMPLES = [("💡 Street light out", "The street light on Pine St near 3rd Ave has been out for three nights."),
            ("🕳️ Pothole", "There is a big pothole on S 19th St near Union Ave."),
            ("🗑️ Dumped trash", "Someone dumped old mattresses in the alley behind 6th Ave and Prospect St.")]

st.set_page_config(page_title="CityLink 311", page_icon="🏙️", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown("""
<style>
#MainMenu, footer, [data-testid="stAppDeployButton"], [data-testid="stSidebarCollapsedControl"] {display:none;}
.block-container {padding-top: 1.4rem; max-width: 1180px;}
.cl-bar {background:#17324d; color:#fff; border-radius:16px; padding:16px 22px; display:flex; align-items:center;
         gap:14px; margin-bottom:6px;}
.cl-mark {background:#0f7b6c; border-radius:11px; width:44px; height:44px; display:grid; place-items:center;
          font-weight:800; font-size:15px; flex:none;}
.cl-name {font-size:21px; font-weight:800; line-height:1.15;}
.cl-sub {opacity:.78; font-size:13.5px;}
.cl-hero {text-align:center; padding:26px 10px 8px;}
.cl-hero h1 {font-size:34px; margin:0 0 6px;}
.cl-hero p {color:#5d6b78; font-size:16px; margin:0;}
.cl-choice {font-size:34px; margin-bottom:4px;}
.cl-muted {color:#5d6b78; font-size:14px;}
.cl-small {color:#6b7785; font-size:12.5px;}
.cl-badge {display:inline-block; padding:3px 11px; border-radius:999px; font-size:12.5px; font-weight:700;}
.s-open {background:#e8f0fe; color:#1a56c4;} .s-assigned {background:#fff1e0; color:#b54708;}
.s-in_progress {background:#f1e8fd; color:#6b3fb3;} .s-closed {background:#e3f4f0; color:#0f7b6c;}
.u-urgent {background:#fdecea; color:#b42318;}
.cl-track {display:flex; align-items:flex-start; margin:14px 0 6px;}
.cl-step {display:flex; flex-direction:column; align-items:center; width:92px; font-size:12px; color:#8a96a3;
          text-align:center; gap:6px; flex:none;}
.cl-dot {width:16px; height:16px; border-radius:50%; border:2px solid #d4dbe1; background:#fff;}
.cl-step.done .cl-dot {background:#0f7b6c; border-color:#0f7b6c;}
.cl-step.done {color:#33414e;}
.cl-step.now {color:#1d2a36; font-weight:700;}
.cl-step.now .cl-dot {box-shadow:0 0 0 5px #d7efe9;}
.cl-line {flex:1; height:3px; background:#d4dbe1; margin-top:7px; min-width:20px;}
.cl-line.done {background:#0f7b6c;}
.cl-track-compact {width:100%; margin:10px 0 6px;}
.cl-track-compact .cl-step {flex:1 1 0; width:auto; min-width:0; overflow-wrap:anywhere;}
.cl-track-compact .cl-line {flex:0.35 1 0; min-width:0;}
.cl-kpi {background:#fff; border:1px solid #e3e8ec; border-radius:14px; padding:14px 18px;}
.cl-kpi .n {font-size:28px; font-weight:800; line-height:1.1;}
.cl-kpi .l {color:#5d6b78; font-size:13px;}
.cl-kpi.alert .n {color:#b42318;}
.cl-ticket {font-size:40px; font-weight:800; color:#0f7b6c; letter-spacing:.5px; line-height:1.1;}
.cl-review dt {color:#5d6b78; font-size:13px; font-weight:600; margin-top:8px;}
.cl-review dd {margin:0; font-size:15.5px; white-space:pre-wrap;}
.cl-update {border-left:3px solid #0f7b6c; padding:2px 0 2px 12px; margin:8px 0;}
.cl-foot {color:#7b8794; font-size:12px; text-align:center; margin-top:34px;}
div[data-testid="stChatMessage"] {
    background:transparent; align-items:flex-start; justify-content:flex-start;
    gap:0.6rem; padding:0.25rem 0;
}
div[data-testid="stChatMessage"] > [data-testid="stChatMessageContent"] {
    flex:0 1 auto; width:fit-content; min-width:0; max-width:min(88%, 44rem);
    margin:0; overflow-wrap:anywhere;
}
[data-testid="stChatMessageContent"] > div {
    box-sizing:border-box; padding:0.75rem 0.95rem 1.5rem;
    background:#f1f5f9; color:#17324d; border:1px solid #dce5ee; border-radius:4px 16px 16px 16px;
}
[data-testid="stChatMessageContent"]::before {
    display:block; margin:0 0 0.35rem; font-size:0.8rem; font-weight:700; line-height:1.3;
}
[aria-label="Chat message from CL311 Assistant"]::before {content:"CL311 Assistant";}
[aria-label="Chat message from Me"]::before {content:"Me"; text-align:right;}
[data-testid="stChatMessageContent"] p:last-child {margin-bottom:0;}
div[data-testid="stChatMessage"]:has([aria-label="Chat message from Me"]) {flex-direction:row-reverse;}
[data-testid="stChatMessageContent"][aria-label="Chat message from Me"] > div {
    background:#e3f4f0; border-color:#c6e8df; border-radius:16px 4px 16px 16px;
}
</style>""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Small building blocks

def topbar(subtitle, switch_label=None):
    if switch_label:
        left, right = st.columns([5, 1], vertical_alignment="center")
    else:
        left, right = st.container(), None
    left.markdown(f"<div class='cl-bar'><div class='cl-mark'>311</div><div><div class='cl-name'>CityLink 311</div>"
                  f"<div class='cl-sub'>{escape(subtitle)}</div></div></div>", unsafe_allow_html=True)
    if switch_label and right.button(switch_label, width="stretch"):
        for key in ("role", "phone", "bot", "staff"):
            st.session_state.pop(key, None)
        st.rerun()


def footer():
    st.markdown("<div class='cl-foot'>CityLink 311 is a student prototype (TECHIN 509). It is not an official "
                "City of Tacoma service. If someone is in danger, call 911.</div>", unsafe_allow_html=True)


def badge(stage):
    return f"<span class='cl-badge s-{stage}'>{STAGE_LABELS[stage]}</span>"


def tracker(stages, current_index, *, compact=False):
    """A horizontal step tracker: stages is a list of labels."""
    parts = []
    for number, label in enumerate(stages):
        if number:
            parts.append(f"<div class='cl-line{' done' if number <= current_index else ''}'></div>")
        state = " done" if number <= current_index else ""
        state += " now" if number == current_index else ""
        parts.append(f"<div class='cl-step{state}'><div class='cl-dot'></div>{escape(label)}</div>")
    classes = "cl-track cl-track-compact" if compact else "cl-track"
    st.markdown(f"<div class='{classes}'>" + "".join(parts) + "</div>", unsafe_allow_html=True)


def status_tracker(stage, *, compact=False):
    tracker([STAGE_LABELS[s] for s in STAGES], STAGES.index(stage), compact=compact)


def clean_phone(text):
    digits = re.sub(r"\D", "", text or "")
    return digits if len(digits) >= 10 else None


# ---------------------------------------------------------------------------
# Start page

def start_page():
    topbar("Report a city problem in any language, and follow what happens next.")
    st.markdown("<div class='cl-hero'><h1>How can we help today?</h1>"
                "<p>Potholes, street lights, dumped trash, loose animals and more.</p></div>", unsafe_allow_html=True)
    _, a, b, _ = st.columns([1, 3, 3, 1], gap="medium")
    with a.container(border=True):
        st.markdown("<div class='cl-choice'>🏙️</div>", unsafe_allow_html=True)
        st.markdown("**I live in Tacoma**")
        st.markdown("<span class='cl-muted'>Report a problem by chatting, in any language, and track your "
                    "reports. No account needed.</span>", unsafe_allow_html=True)
        if st.button("Report or track a problem", type="primary", width="stretch"):
            st.session_state.role = "resident"
            st.rerun()
    with b.container(border=True):
        st.markdown("<div class='cl-choice'>🧰</div>", unsafe_allow_html=True)
        st.markdown("**I work for the city**")
        st.markdown("<span class='cl-muted'>See every ticket, update its status and leave notes for "
                    "residents. Staff sign-in required.</span>", unsafe_allow_html=True)
        if st.button("Staff sign in", width="stretch"):
            st.session_state.role = "staff"
            st.rerun()
    footer()


# ---------------------------------------------------------------------------
# Resident

def start_report():
    st.session_state.bot = chatbot.new_state(st.session_state.phone)
    st.session_state.chat = []          # what the resident sees: {"role", "content"}
    st.session_state.editing = False
    st.session_state.done = None        # {"reply", "ticket_id"} after sending


def send(text):
    st.session_state.chat.append({"role": "user", "content": text})
    with st.spinner("CityLink is typing..."):
        result = chatbot.chat(st.session_state.bot, text)
    for message in result["messages"]:
        prefix = "🚨 " if message["kind"] == "emergency" else ""
        st.session_state.chat.append({"role": "assistant", "content": prefix + message["text"]})


def phone_page():
    _, middle, _ = st.columns([1, 2, 1])
    with middle.container(border=True):
        st.markdown("### Welcome 👋")
        st.markdown("<span class='cl-muted'>Type your phone number to start. It links your reports so you can "
                    "follow them. Only city staff can see it, and you don't need a password.</span>",
                    unsafe_allow_html=True)
        with st.form("phone_form"):
            typed = st.text_input("Phone number", placeholder="253-555-0101")
            if st.form_submit_button("Continue", type="primary", width="stretch"):
                phone = clean_phone(typed)
                if phone:
                    st.session_state.phone = phone
                    start_report()
                    st.rerun()
                st.error("Please enter a phone number with at least 10 digits.")


def review_card():
    draft = chatbot.public_draft(st.session_state.bot["draft"])
    with st.container(border=True):
        st.markdown("#### 📝 Check your report")
        st.caption("Nothing has been sent to the city yet.")
        if st.session_state.editing:
            with st.form("edit_draft"):
                text = st.text_area("Problem", draft["text"])
                location = st.text_input("Where", draft.get("location") or "")
                when = st.text_input("When", draft.get("when") or "")
                if st.form_submit_button("Save changes", type="primary"):
                    chatbot.edit_draft(st.session_state.bot, text, location, when)
                    st.session_state.editing = False
                    st.rerun()
            return
        rows = [("Problem", draft["text"]), ("Where", draft.get("location") or "Not given yet"),
                ("When", draft.get("when") or "—")]
        if draft.get("crew_needs"):
            rows.append(("What the crew will do", draft["crew_needs"]))
        rows.append(("Contact for staff", "Provided (only staff can see it)" if draft["has_contact"] else "Not given"))
        st.markdown("<dl class='cl-review'>" + "".join(
            f"<dt>{escape(k)}</dt><dd>{escape(str(v))}</dd>" for k, v in rows) + "</dl>", unsafe_allow_html=True)
        if not draft.get("location"):
            st.warning("Please add where the problem is (Edit) before sending.")
        col1, col2, col3 = st.columns([2, 1, 1])
        if col1.button("✅ Confirm and send", type="primary", width="stretch", disabled=not draft.get("location")):
            with st.spinner("Sending your report to the city..."):
                reply, ticket_id = chatbot.confirm(st.session_state.bot)
            st.session_state.done = {"reply": reply, "ticket_id": ticket_id}
            st.rerun()
        if col2.button("✏️ Edit", width="stretch"):
            st.session_state.editing = True
            st.rerun()
        if col3.button("✖ Cancel", width="stretch"):
            chatbot.cancel(st.session_state.bot)
            start_report()
            st.toast("Your draft was discarded. Nothing was sent.")
            st.rerun()


def success_card():
    done = st.session_state.done
    _, middle, _ = st.columns([1, 3, 1])
    with middle.container(border=True):
        st.markdown("### ✅ Report sent")
        st.markdown("<span class='cl-muted'>Your ticket number is</span>", unsafe_allow_html=True)
        st.markdown(f"<div class='cl-ticket'>{escape(str(done['ticket_id']))}</div>", unsafe_allow_html=True)
        st.write(done["reply"])
        st.markdown("<span class='cl-small'>Follow it any time under <b>My reports</b>. Staff updates appear "
                    "there.</span>", unsafe_allow_html=True)
        if st.button("Report another problem", type="primary"):
            start_report()
            st.rerun()


def report_tab():
    if "bot" not in st.session_state:
        start_report()
    if st.session_state.done:
        success_card()
        return

    chat_col, side_col = st.columns([7, 3], gap="large")
    stage = st.session_state.bot["conv"]["stage"]
    with chat_col:
        tracker([label for _, label in CHAT_STEPS], [key for key, _ in CHAT_STEPS].index(stage))
        with st.chat_message("CL311 Assistant", avatar="🏙️"):
            st.write("Hi! What problem would you like to report? Tell me what's wrong and where, in any language.")
        for line in st.session_state.chat:
            is_assistant = line["role"] == "assistant"
            name = "CL311 Assistant" if is_assistant else "Me"
            avatar = "🏙️" if is_assistant else "🙂"
            with st.chat_message(name, avatar=avatar):
                st.write(line["content"])
        if st.session_state.bot["draft"] is not None:
            review_card()
        else:
            typing = st.empty()
            example = None
            if not st.session_state.chat:
                st.markdown("<span class='cl-small'>Try an example:</span>", unsafe_allow_html=True)
                cols = st.columns(len(EXAMPLES))
                for col, (label, text) in zip(cols, EXAMPLES):
                    if col.button(label, width="stretch"):
                        example = text
            typed = st.chat_input("Describe the problem...")
            message = example or typed
            if message:
                with typing.container():
                    send(message)
                st.rerun()
    with side_col:
        with st.container(border=True):
            st.markdown("**How it works**")
            st.markdown("1. Tell us what's wrong.\n2. We ask where it is and anything missing.\n"
                        "3. You check the report, then **confirm**.\n4. Track it under **My reports**.")
        with st.container(border=True):
            st.markdown("**Good to know**")
            st.markdown("<span class='cl-small'>Contact details are optional and only staff can see them. "
                        "Nothing is sent until you confirm. For emergencies call 911.</span>",
                        unsafe_allow_html=True)


def my_reports_tab():
    rows = chatbot.my_tickets(st.session_state.phone)
    if not rows:
        st.info("You have no reports yet. Use **Report a problem** to send one.")
        return
    for info in reversed(rows):
        with st.container(border=True):
            head, right = st.columns([4, 1])
            head.markdown(f"#### {escape(info['id'])} &nbsp; {badge(info['stage'])}", unsafe_allow_html=True)
            right.markdown(f"<div class='cl-small' style='text-align:right'>{escape(info['team'])}</div>",
                           unsafe_allow_html=True)
            status_tracker(info["stage"])
            st.markdown(f"<span class='cl-small'>📍 {escape(info['location'] or 'Location not given')} · "
                        f"Opened {escape(info['opened'] or '—')} · {info['report_count']} resident report(s)</span>",
                        unsafe_allow_html=True)
            if info["estimate"]:
                st.markdown(f"**City estimate:** {escape(info['estimate'])}")
            if info["history"]:
                st.markdown("**Updates from city staff**")
                for update in reversed(info["history"]):
                    note = f" — {escape(update['note'])}" if update["note"] else ""
                    st.markdown(f"<div class='cl-update'><b>{escape(update['stage'])}</b>{note}<br>"
                                f"<span class='cl-small'>{escape(update['time'] or '')}</span></div>",
                                unsafe_allow_html=True)
            else:
                st.caption("No updates from staff yet.")


def resident_view():
    topbar("Report a city problem in any language, and follow what happens next.", "← Start page")
    if not st.session_state.get("phone"):
        phone_page()
        footer()
        return
    left, right = st.columns([5, 1], vertical_alignment="center")
    left.markdown(f"<span class='cl-small'>Signed in with the phone number ending in "
                  f"<b>{escape(st.session_state.phone[-4:])}</b></span>", unsafe_allow_html=True)
    if right.button("Change number", width="stretch"):
        for key in ("phone", "bot"):
            st.session_state.pop(key, None)
        st.rerun()
    count = len(chatbot.my_tickets(st.session_state.phone))
    tab1, tab2 = st.tabs(["💬 Report a problem", f"📋 My reports ({count})"])
    with tab1:
        report_tab()
    with tab2:
        my_reports_tab()
    footer()


# ---------------------------------------------------------------------------
# Staff

def staff_login():
    _, middle, _ = st.columns([1, 2, 1])
    with middle.container(border=True):
        st.markdown("### 🔒 Staff sign in")
        with st.form("login"):
            user = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in", type="primary", width="stretch"):
                ok = (hmac.compare_digest(user.strip(), STAFF_USER) and
                      hmac.compare_digest(password, STAFF_PASSWORD))
                if ok:
                    st.session_state.staff = True
                    st.rerun()
                st.error("Wrong username or password.")


def kpis(tickets):
    city = [t for t in tickets if t.get("team")]
    values = [("Open", sum(stage_of(t) == "open" for t in city), ""),
              ("Assigned", sum(stage_of(t) == "assigned" for t in city), ""),
              ("In progress", sum(stage_of(t) == "in_progress" for t in city), ""),
              ("Urgent, not closed", sum(stage_of(t) != "closed" and t.get("urgency") in ("emergency", "high")
                                         for t in city), " alert")]
    for col, (label, number, extra) in zip(st.columns(4), values):
        col.markdown(f"<div class='cl-kpi{extra}'><div class='n'>{number}</div><div class='l'>{label}</div></div>",
                     unsafe_allow_html=True)


def ticket_detail(ticket):
    left, right = st.columns([3, 2], gap="large")
    stage = stage_of(ticket)
    with left:
        icon = TEAM_ICONS.get(ticket.get("team"), "💬")
        st.markdown(f"### {icon} {escape(ticket['id'])} &nbsp; {badge(stage)}", unsafe_allow_html=True)
        urgent = ticket.get("urgency") in ("emergency", "high")
        st.markdown(f"<span class='cl-muted'>{escape(TEAM_LABELS.get(ticket.get('team'), str(ticket.get('team'))))}"
                    f"</span> &nbsp; " + (f"<span class='cl-badge u-urgent'>{escape(ticket['urgency'])}</span>"
                                          if urgent else ""), unsafe_allow_html=True)
        facts = [("📍 Where", ticket.get("location") or "—"), ("🕒 When", ticket.get("when") or "—"),
                 ("🛠️ Crew needs to", ticket.get("crew_needs") or "—")]
        st.markdown("<dl class='cl-review'>" + "".join(f"<dt>{k}</dt><dd>{escape(str(v))}</dd>" for k, v in facts)
                    + "</dl>", unsafe_allow_html=True)
        if ticket.get("policy_line"):
            st.caption("Policy: " + ticket["policy_line"])
        st.markdown(f"**Resident reports ({len(ticket.get('reports', []))})**")
        for number, report in enumerate(ticket.get("reports", []), start=1):
            with st.expander(f"Report {number} · {report.get('time')} · from {report.get('sender') or 'unknown'}"):
                st.markdown("**Message**")
                st.text(report.get("message") or "")
                st.markdown("**Reply sent**")
                st.text(report.get("reply") or "")
                contact = report.get("contact")
                if contact:
                    st.info("Contact (staff only): " + ", ".join(f"{k}: {v}" for k, v in contact.items() if v))
    with right:
        with st.container(border=True):
            st.markdown("**Status**")
            status_tracker(stage, compact=True)
            if stage != "closed":
                nxt = STAGES[STAGES.index(stage) + 1]
                if st.button(f"Move to {STAGE_LABELS[nxt]} →", type="primary", width="stretch"):
                    update_stage(ticket["id"], nxt, "")
                    st.toast(f"{ticket['id']} is now {STAGE_LABELS[nxt]}.")
                    st.rerun()
            with st.form(f"update_{ticket['id']}", clear_on_submit=True):
                new_stage = st.selectbox("New status", STAGES, index=STAGES.index(stage),
                                         format_func=lambda s: STAGE_LABELS[s])
                note = st.text_area("Progress note (the resident will see this)",
                                    placeholder="e.g. Crew scheduled for Thursday morning")
                if st.form_submit_button("Save update", width="stretch"):
                    update_stage(ticket["id"], new_stage, note)
                    st.toast(f"{ticket['id']} is now {STAGE_LABELS[new_stage]}.")
                    st.rerun()
        st.markdown("**History**")
        history = ticket.get("status_history", [])
        if not history:
            st.caption("No updates yet.")
        for update in reversed(history):
            note = f" — {escape(update['note'])}" if update.get("note") else ""
            st.markdown(f"<div class='cl-update'><b>{escape(STAGE_LABELS.get(update['stage'], update['stage']))}"
                        f"</b>{note}<br><span class='cl-small'>{escape(update.get('time') or '')}</span></div>",
                        unsafe_allow_html=True)


def tickets_tab():
    tickets = load_tickets()
    kpis(tickets)
    st.write("")
    if not tickets:
        st.info("No tickets yet. Residents' reports appear here, or use **Test tools** to load the test messages.")
        return
    teams = sorted({TEAM_LABELS.get(t.get("team"), str(t.get("team"))) for t in tickets})
    f1, f2, f3 = st.columns([2, 2, 1], vertical_alignment="bottom")
    team_filter = f1.multiselect("Team", teams, placeholder="All teams")
    stage_filter = f2.multiselect("Status", [STAGE_LABELS[s] for s in STAGES],
                                  default=["Open", "Assigned", "In Progress"])
    city_only = f3.toggle("City problems only", value=True)
    shown = [t for t in reversed(tickets)
             if (not team_filter or TEAM_LABELS.get(t.get("team"), str(t.get("team"))) in team_filter)
             and (not stage_filter or STAGE_LABELS[stage_of(t)] in stage_filter)
             and (not city_only or t.get("team"))]
    dots = {"open": "🔵", "assigned": "🟠", "in_progress": "🟣", "closed": "🟢"}
    st.dataframe([{"Ticket": t["id"], "Status": f"{dots[stage_of(t)]} {STAGE_LABELS[stage_of(t)]}",
                   "Team": f"{TEAM_ICONS.get(t.get('team'), '💬')} {TEAM_LABELS.get(t.get('team'), t.get('team'))}",
                   "Urgency": ("🔴 " if t.get("urgency") in ("emergency", "high") else "") + (t.get("urgency") or "—"),
                   "Where": t.get("location") or "—", "Reports": t.get("report_count", 0),
                   "Updated": t.get("updated_at") or public_ticket(t)["opened"]} for t in shown],
                 hide_index=True, width="stretch")
    if not shown:
        st.caption("No tickets match these filters.")
        return
    choice = st.selectbox("Open a ticket", [t["id"] for t in shown])
    with st.container(border=True):
        ticket_detail(find_ticket(tickets, choice))


def test_tools_tab():
    st.markdown("#### Run a messages file")
    st.markdown("<span class='cl-muted'>Sends every message through the Phase 2 pipeline, the same as "
                "<code>python main.py phase2 &lt;file&gt;</code>. Each message becomes or joins a ticket.</span>",
                unsafe_allow_html=True)
    files = sorted(name for name in os.listdir("data") if name.endswith(".json") and "message" in name)
    source = st.radio("Messages file", ["From the data folder", "Upload a file"], horizontal=True)
    messages = None
    if source == "From the data folder":
        if files:
            default_file = files.index("test_messages.json") if "test_messages.json" in files else 0
            name = st.selectbox("File", files, index=default_file)
            with open(os.path.join("data", name), encoding="utf-8") as file:
                messages = json.load(file)
        else:
            st.caption("No messages files in the data folder.")
    else:
        upload = st.file_uploader("JSON list of messages (time, sender, location, message)", type="json")
        if upload:
            messages = json.load(upload)
    if messages is not None:
        st.caption(f"{len(messages)} messages.")
        if st.button("Run messages", type="primary"):
            bar = st.progress(0.0)
            for number, message in enumerate(messages, start=1):
                reply = process_message(message)
                with st.container(border=True):
                    st.markdown(f"**{number}.** {escape(message.get('message') or '')}", unsafe_allow_html=True)
                    st.caption("↳ " + reply)
                bar.progress(number / len(messages))
            st.success("Done. Open the Tickets tab to see the results.")
    st.divider()
    st.markdown("#### Reset demo data")
    sure = st.checkbox("I understand this deletes every ticket in data/tickets.json")
    if st.button("Delete all tickets", disabled=not sure):
        save_data("tickets.json", [])
        st.toast("All tickets deleted.")
        st.rerun()


def staff_view():
    topbar("Staff workspace", "Sign out" if st.session_state.get("staff") else "← Start page")
    if not st.session_state.get("staff"):
        staff_login()
        footer()
        return
    tab1, tab2 = st.tabs(["🗂️ Tickets", "🧪 Test tools"])
    with tab1:
        tickets_tab()
    with tab2:
        test_tools_tab()
    footer()


# ---------------------------------------------------------------------------

role = st.session_state.get("role")
if role == "resident":
    resident_view()
elif role == "staff":
    staff_view()
else:
    start_page()
