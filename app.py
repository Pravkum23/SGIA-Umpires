import hashlib
import hmac
import json
import os
from pathlib import Path
from datetime import datetime, timedelta
from html import escape
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from sqlalchemy import text

from src.allocation import allocation_message, propose
from src.allocation_scope import current_allocation_summary, published_allocation_cycles
from src.allocation_paste import preview_allocations
from src.board import BOARD_COLUMNS, allocation_board, allocation_board_csv, allocation_board_png, allocation_review, confirm_all_proposed, confirmed_allocation_board, save_allocation_board, save_allocation_review
from src.db import get_engine, initialize, rows, save_vote
from src.fixtures import (
    PREVIEW_COLUMNS,
    add_fixture,
    current_fixtures_csv,
    current_fixtures_xlsx,
    edit_fixture,
    fixture_template_csv,
    fixture_template_xlsx,
    import_bulk_fixtures,
    preview_bulk_fixtures,
    preview_fixture_file,
)
from src.lifecycle import assignment_history, authenticate_person, confirm_assignment, forget_person, person_for_token, pin_status, published_duties, replace_assignment, set_person_pin, suggest_replacement, withdraw_assignment
from src.live_poll import SGIA_TIMEZONE, live_poll_monitor
from src.poll_audit import activity_history, coarse_client, record_poll_view, response_audit, response_audit_csv, set_fixture_poll_state, transition_poll_state, update_open_slots
from src.routing import is_admin_request
from src.availability_schedule import open_due_availability
from src.match_closeout import close_past_matches
from src.weekly import WEEK_FILTER, close_week, enable_week, reopen_selected, singapore_now, week_bounds
from src.workload import fixture_history, season_workload, set_match_status
from src.tournaments import create_tournament

st.set_page_config(page_title="SGIA Umpires", page_icon="🏏", layout="wide")
ADMIN_MODE = is_admin_request(st.query_params)

PUBLIC_CSS = """<style>
:root{--chat:#0b141a;--bubble:#17473b;--bubble-dark:#143c33;--green:#00a884;--line:#356159;--text:#f0f2f5;--muted:#b4c4c0}
[data-testid="stHeader"],#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stSidebar"]{display:none!important}
html,body,[data-testid="stAppViewContainer"],.stApp{background:radial-gradient(circle at 50% -10%,#173a32 0,#0b141a 38%,#081014 100%)!important;color:var(--text)}
.block-container{max-width:500px!important;width:100%!important;padding:18px 15px 36px!important;margin:0 auto!important}
[data-testid="stVerticalBlock"]{gap:0!important}.stElementContainer:has([data-testid="stImage"]){width:100%!important}[data-testid="stFullScreenFrame"]:has([data-testid="stImage"]){display:flex!important;justify-content:center!important}[data-testid="stImage"]{display:flex!important;justify-content:center!important;margin:0 auto 5px}[data-testid="stImage"] img{width:90px!important;height:90px!important;object-fit:contain;border-radius:50%;background:white;box-shadow:0 5px 18px #0007}
.brand-copy{text-align:center;margin-bottom:15px}.brand-title{font-size:1.45rem;font-weight:800;line-height:1.2;color:var(--text)}.brand-sub{font-size:.72rem;color:var(--muted);letter-spacing:.1em;margin-top:3px}
.poll-head{background:var(--bubble);padding:17px 17px 11px;border-radius:15px 15px 0 0;box-shadow:0 7px 22px #0004}
.poll-question{font-size:1.02rem;font-weight:650;line-height:1.35}.poll-instruction,.secondary{color:var(--muted);font-size:.78rem}.poll-name-label{background:var(--bubble);padding:7px 17px 8px;color:var(--text);font-size:.78rem;font-weight:650;line-height:1.3}
div[data-testid="stSelectbox"]{background:var(--bubble);padding:0 14px 12px;margin:0}div[data-testid="stSelectbox"]>div>div{background:#0f3029;border-color:#4c716a;border-radius:9px;color:var(--text)}
.poll-message{background:var(--bubble);color:var(--muted);padding:18px 17px 22px;text-align:center;font-size:.88rem;border-top:1px solid var(--line)}
div[data-testid="stCheckbox"]{background:var(--bubble);padding:8px 14px 6px;border-radius:0;margin:0;border-top:1px solid rgba(77,113,105,.48)}
div[data-testid="stCheckbox"] label p{color:var(--text);font-weight:600;font-size:.93rem}div[data-testid="stCheckbox"] label>div:first-child{border-radius:50%!important}
.poll-row-meta{display:flex;align-items:center;gap:7px;background:var(--bubble);padding:0 14px 8px 44px;color:var(--muted);font-size:.7rem;min-width:0}
.poll-row-meta .secondary{max-width:44%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.vote-bar{height:4px;background:#40645d;border-radius:5px;flex:1;overflow:hidden}.vote-fill{height:100%;background:#21c99b}
.avatars{font-size:.65rem;color:#d8fff4;white-space:nowrap}.vote-count{min-width:16px;text-align:right;color:var(--text)}
.view-votes{background:var(--bubble-dark);border-top:1px solid var(--line);border-radius:0 0 15px 15px;text-align:center;color:#74d7c0;padding:11px;margin-bottom:13px;font-size:.86rem;box-shadow:0 7px 22px #0004}
.stButton>button{border-radius:24px;background:var(--green);color:white;border:0;font-weight:800;letter-spacing:.035em;min-height:47px;box-shadow:0 5px 15px #0005}.stButton>button:hover{background:#06bd94;color:white}
.submitted{background:#103c32;border:1px solid #278f77;border-radius:12px;padding:13px 15px;margin:4px 0 12px;color:#eafff9;font-size:.88rem}.submitted strong{display:block;color:#63e6be;font-size:.96rem;margin-bottom:2px}
.identity{display:flex;justify-content:space-between;align-items:center;background:var(--bubble);padding:4px 16px 12px;color:var(--text)}.identity strong{font-size:1rem}.duty{background:#153b33;border:1px solid #356159;border-radius:12px;padding:13px 14px;margin:10px 0;color:var(--text)}.duty-status{color:#9de5d2;font-size:.75rem;text-transform:uppercase;letter-spacing:.04em}
div[data-testid="stExpander"]{background:#122b26;border:1px solid #31534c;border-radius:10px;color:var(--text)}
@media(max-width:430px){.block-container{padding:12px 10px 28px!important}[data-testid="stImage"] img{width:78px!important;height:78px!important}.brand-title{font-size:1.28rem}.poll-head{padding:15px 14px 10px}.poll-name-label{padding-left:14px}.poll-row-meta{padding-left:41px;padding-right:11px}}
</style>"""

ADMIN_CSS = """<style>
.block-container{max-width:1180px;padding-top:1.2rem}.admin-brand{display:flex;align-items:center;gap:12px;margin-bottom:15px}.admin-brand img{width:58px;height:58px;object-fit:contain}.brand-title{font-size:1.4rem;font-weight:800}.brand-sub{font-size:.72rem;color:#667085;letter-spacing:.08em}.match-badge{display:inline-block;border-radius:14px;padding:4px 9px;font-size:.7rem;font-weight:800;letter-spacing:.04em}.status-scheduled{background:#e9eef5;color:#344054}.status-completed{background:#d1fadf;color:#05603a}.status-cancelled{background:#fee4e2;color:#b42318}.live-title{font-size:1.15rem;font-weight:850;letter-spacing:.04em;margin-top:4px}.live-sub{font-size:.72rem;color:#667085}.live-alert{background:#fff7ed;border:1px solid #fed7aa;border-radius:12px;padding:11px 12px;margin:8px 0 12px}.live-ok{background:#ecfdf3;border-color:#abefc6;color:#067647}.coverage-covered{color:#067647;font-weight:800}.coverage-warning{color:#b54708;font-weight:800}.match-live{border-left:4px solid #98a2b3;padding-left:10px;margin:7px 0}.match-live strong{font-size:1rem}.match-people{font-size:.78rem;color:#475467;margin-top:5px}.st-key-mobile_allocation_review{display:none}.st-key-admin_navigation [role="radiogroup"]{display:flex;flex-wrap:nowrap;overflow-x:auto;gap:.15rem;border-bottom:1px solid #344054;padding-bottom:.15rem}.st-key-admin_navigation [role="radiogroup"] label{min-width:max-content;padding:.3rem .55rem}
@media(max-width:700px){.block-container{padding:.7rem .65rem 2rem!important}.stButton>button,.stDownloadButton>button{width:100%!important;min-height:46px!important}.quick-card{border:1px solid #d0d5dd;border-radius:13px;padding:12px;margin:7px 0;background:#f8fafc}.quick-number{font-size:1.55rem;font-weight:800}.quick-label{font-size:.72rem;color:#667085;text-transform:uppercase}.stTabs [data-baseweb="tab-list"]{overflow-x:auto}.stTabs [data-baseweb="tab"]{min-width:max-content}.st-key-desktop_allocation_review{display:none!important}.st-key-mobile_allocation_review{display:block!important}}
</style>"""

st.markdown(ADMIN_CSS if ADMIN_MODE else PUBLIC_CSS, unsafe_allow_html=True)

if ADMIN_MODE:
    st.markdown("""<style>
    .block-container{max-width:1280px;padding-bottom:3rem}
    .brand-title{letter-spacing:-.025em}.brand-sub{letter-spacing:.12em}
    .quick-card{border:1px solid #64748b40;border-radius:14px;padding:16px;margin:6px 0;background:var(--secondary-background-color)}
    .quick-number{font-size:1.8rem;font-weight:750;line-height:1.2}
    .quick-label{font-size:.78rem;opacity:.75;margin-top:5px}
    .stButton>button,.stDownloadButton>button{border-radius:10px;min-height:42px}
    .st-key-admin_navigation{padding:8px 0 14px}
    .st-key-admin_navigation [role="radiogroup"] label{border-radius:8px;padding:8px 12px;border:1px solid #64748b30}
    .st-key-admin_navigation [role="radiogroup"] label:has(input:checked){border-color:#F4C542;background:#173F78;color:white}
    .st-key-admin_navigation{border-bottom:2px solid #F4C542;margin-bottom:16px}
    .st-key-admin_live_panel{border:1px solid #64748b40;border-radius:16px;padding:16px;margin-bottom:12px;background:var(--secondary-background-color)}
    @media(max-width:700px){.st-key-admin_live_panel{padding:12px}.quick-number{font-size:1.4rem}}
    </style>""", unsafe_allow_html=True)


@st.cache_resource
def engine(schema_version):
    """Initialize once per database schema version, including after a live code update."""
    value = get_engine()
    initialize(value)
    return value


def brand(admin=False):
    logo = Path("assets/sgia-logo.png")
    if not logo.exists():
        raise FileNotFoundError("Required SGIA logo is missing: assets/sgia-logo.png")
    if admin:
        left, right = st.columns([1, 12])
        left.image(str(logo), width=58)
        right.markdown('<div class="brand-title">SGIA Umpires</div><div class="brand-sub">ADMIN CONSOLE</div>', unsafe_allow_html=True)
        return
    st.image(str(logo), width=90)
    st.markdown('<div class="brand-copy"><div class="brand-title">SGIA Umpires</div><div class="brand-sub">SINGAPORE INDIAN ASSOCIATION</div></div>', unsafe_allow_html=True)


def date_label(value):
    dt = pd.Timestamp(value)
    return f"{dt.strftime('%A')} - {dt.strftime('%I:%M %p').lstrip('0')}"


def allocation_cycle_caption(summary):
    start = pd.Timestamp(summary["starts_at"])
    end = pd.Timestamp(summary["ends_at"])
    date_range = start.strftime("%d %b") if start.date() == end.date() else f"{start.strftime('%d %b')} \u2013 {end.strftime('%d %b')}"
    return f"Current allocation: {date_range} | {summary['match_count']} matches"


def device_bridge(token_to_store=None, forget=False):
    token_json = json.dumps(token_to_store)
    forget_json = "true" if forget else "false"
    components.html(f"""
        <script>
        const key = "sgia_device_token";
        const supplied = {token_json};
        const forget = {forget_json};
        const parentUrl = new URL(window.parent.location.href);
        if (forget) {{
            localStorage.removeItem(key);
            parentUrl.searchParams.delete("device");
            window.parent.location.replace(parentUrl.toString());
        }} else if (supplied) {{
            localStorage.setItem(key, supplied);
        }} else if (!parentUrl.searchParams.get("device")) {{
            const remembered = localStorage.getItem(key);
            if (remembered) {{
                parentUrl.searchParams.set("device", remembered);
                window.parent.location.replace(parentUrl.toString());
            }}
        }}
        </script>
    """, height=0)


def render_public(db):
    raw_token = st.query_params.get("device")
    token = raw_token[0] if isinstance(raw_token, list) and raw_token else raw_token
    remembered = person_for_token(db, token)
    device_bridge()
    brand()
    people = rows(db, "SELECT id,name FROM people WHERE active=true ORDER BY name")
    st.markdown('<div class="poll-head"><div class="poll-question">Provide your availability for this weekend</div><div class="poll-instruction">Select one or more</div></div><div class="poll-name-label">Your Name</div>', unsafe_allow_html=True)
    person = remembered
    if remembered:
        device_bridge(token_to_store=token)
        st.markdown(f'<div class="identity"><strong>Hi {remembered["name"]}</strong><span>Your saved profile</span></div>', unsafe_allow_html=True)
        if st.button(f"Not {remembered['name']}? Change person", use_container_width=True):
            forget_person(db, token)
            device_bridge(forget=True)
            st.stop()
    else:
        person_name = st.selectbox("Your Name", [p["name"] for p in people], index=None, placeholder="Select your name", label_visibility="collapsed")
        if person_name:
            selected_person = next(p for p in people if p["name"] == person_name)
            pin = st.text_input("Your 4-digit PIN", type="password", max_chars=4, placeholder="Enter PIN")
            if not pin_status(db, selected_person["id"]):
                st.warning("Your PIN has not been set. Please contact the SGIA administrator.")
            elif st.button("CONTINUE", use_container_width=True, type="primary"):
                new_token, result = authenticate_person(db, selected_person["id"], pin)
                if new_token:
                    st.query_params["device"] = new_token
                    st.rerun()
                elif result == "LOCKED":
                    st.error("Too many failed attempts. Please try again in 15 minutes.")
                else:
                    st.error("Incorrect PIN.")
    if not person:
        st.markdown('<div class="poll-message">Select your name to view the available slots.</div><div class="view-votes">View votes</div>', unsafe_allow_html=True)
        return
    person_id = person["id"]
    open_slots = rows(db, """
        SELECT f.*,COUNT(a.person_id) votes FROM fixtures f
        LEFT JOIN availability a ON a.fixture_id=f.id
        WHERE f.poll_state='OPEN' AND f.match_status='SCHEDULED' AND f.starts_at>:now GROUP BY f.id ORDER BY f.starts_at
    """, {"now": singapore_now()})
    frozen_slots = rows(db, """
        SELECT f.*,COUNT(a.person_id) votes FROM fixtures f
        LEFT JOIN availability a ON a.fixture_id=f.id
        WHERE f.poll_state='FROZEN' AND f.match_status='SCHEDULED' AND f.starts_at>:now GROUP BY f.id ORDER BY f.starts_at
    """, {"now": singapore_now()})
    slots = open_slots or frozen_slots
    poll_state = "OPEN" if open_slots else ("FROZEN" if frozen_slots else None)
    try:
        user_agent = st.context.headers.get("User-Agent", "")
    except Exception:
        user_agent = ""
    device_type, browser_name = coarse_client(user_agent)
    if poll_state:
        record_poll_view(db, person_id, poll_state, device_type, browser_name)
    selected = {r["fixture_id"] for r in rows(db, "SELECT fixture_id FROM availability WHERE person_id=:person", {"person": person_id})}
    if not slots:
        st.markdown('<div class="poll-message">No availability poll is open right now.</div><div class="view-votes">View votes</div>', unsafe_allow_html=True)
    else:
        maximum = max([slot["votes"] for slot in slots] + [1])
        choices, voter_details = [], []
        for slot in slots:
            checked = st.checkbox(date_label(slot["starts_at"]), value=slot["id"] in selected, key=f"slot_{person_id}_{slot['id']}", disabled=poll_state != "OPEN")
            if checked:
                choices.append(slot["id"])
            voters = rows(db, "SELECT p.name FROM availability a JOIN people p ON p.id=a.person_id WHERE a.fixture_id=:fixture ORDER BY p.name", {"fixture": slot["id"]})
            initials = " ".join("".join(part[0] for part in v["name"].split()[:2]).upper() for v in voters[:4])
            width = int(slot["votes"] * 100 / maximum)
            st.markdown(f'<div class="poll-row-meta"><span class="secondary">{slot["home_team"]} vs {slot["away_team"]}</span><div class="vote-bar"><div class="vote-fill" style="width:{width}%"></div></div><span class="avatars">{initials}</span><b class="vote-count">{slot["votes"]}</b></div>', unsafe_allow_html=True)
            voter_details.append((slot, voters))
        st.markdown('<div class="view-votes">View votes</div>', unsafe_allow_html=True)
        if poll_state == "FROZEN":
            st.info("Availability is frozen. Your selections are read-only while allocations are prepared.")
        else:
            if st.session_state.pop("availability_saved", False):
                st.markdown('<div class="submitted"><strong>✓ Availability submitted</strong>You can return and update your choices until the poll closes.</div>', unsafe_allow_html=True)
            label = "UPDATE MY AVAILABILITY" if selected & {slot["id"] for slot in slots} else "SAVE MY AVAILABILITY"
            if st.button(label, use_container_width=True, type="primary"):
                save_vote(db, person_id, choices, device_type, browser_name)
                st.session_state.availability_saved = True
                st.rerun()
        with st.expander("View votes"):
            for slot, voters in voter_details:
                st.write(f"**{date_label(slot['starts_at'])}** — " + (", ".join(v["name"] for v in voters) or "No votes yet"))

    duties = published_duties(db, person_id)
    if duties:
        st.subheader("My Duties")
        for duty in duties:
            role_label = {"umpire_1": "Umpire 1", "umpire_2": "Umpire 2", "scorer": "Scorer"}.get(duty["role"], duty["role"])
            st.markdown(f'<div class="duty"><strong>{date_label(duty["starts_at"])}</strong><br>{duty["home_team"]} vs {duty["away_team"]}<br>Role: {role_label}<br><span class="duty-status">{duty["status"].replace("_", " ")}</span></div>', unsafe_allow_html=True)
            if duty["status"] == "ASSIGNED" and st.button("I CAN'T ATTEND", key=f"withdraw_{duty['fixture_id']}_{duty['role']}", use_container_width=True):
                withdraw_assignment(db, duty["fixture_id"], duty["role"], person_id)
                st.rerun()


def admin_authenticated():
    configured = os.getenv("SGIA_ADMIN_PIN")
    if not configured:
        try:
            configured = st.secrets.get("SGIA_ADMIN_PIN")
        except Exception:
            configured = None
    if "admin_ok" not in st.session_state:
        st.session_state.admin_ok = False
    if st.session_state.admin_ok:
        return True
    if not configured:
        st.warning("Admin is disabled until SGIA_ADMIN_PIN is configured.")
    pin = st.text_input("Admin PIN", type="password", disabled=not configured)
    if st.button("Sign in", disabled=not configured):
        st.session_state.admin_ok = hmac.compare_digest(hashlib.sha256(pin.encode()).digest(), hashlib.sha256(str(configured).encode()).digest())
        if st.session_state.admin_ok:
            st.rerun()
        st.error("Incorrect PIN")
    return False


@st.fragment(run_every="15s")
def render_admin_live_panel(db, tournament):
    """Refresh only read-only operational data; never rerun an active editor."""
    with st.container(key="admin_live_panel"):
        title_col, refresh_col = st.columns([3, 1])
        title_col.markdown("### Operations overview")
        refresh_col.button("Refresh status", key="admin_refresh_status", use_container_width=True)
        try:
            live = live_poll_monitor(db, tournament=tournament)
            replacements = rows(db, "SELECT COUNT(*) n FROM assignments a JOIN fixtures f ON f.id=a.fixture_id WHERE f.tournament=:tournament AND a.status='REPLACEMENT_REQUIRED'", {"tournament": tournament})[0]["n"]
        except Exception:
            st.warning("Live status is temporarily unavailable. Your editing screens remain available; retry Refresh status.")
            return
        cards = st.columns(4)
        for column, (label, value) in zip(cards, (
            ("Open matches", live["open_matches"]),
            ("Responses", f'{live["responded"]} / {live["active_volunteers"]}'),
            ("Awaiting response", len(live["yet_to_respond"])),
            ("Replacements needed", replacements),
        )):
            column.metric(label, value)
        stamp = datetime.now(ZoneInfo(SGIA_TIMEZONE)).strftime("%d %b · %I:%M:%S %p SGT")
        st.caption(f"Live status · refreshes every 15 seconds · Last successful update: {stamp}")
        if replacements:
            st.warning(f"{replacements} duty assignment(s) need a replacement. Open Allocation Board to resolve them.")
        if live["needs_review"]:
            st.info(f'{len(live["needs_review"])} volunteer(s) need to review changed poll slots.')
        if not live["open_matches"]:
            st.caption("No poll is currently open. Use Open Poll to prepare the next availability cycle.")
        else:
            with st.expander("Live match coverage"):
                records = [{
                    "Day": day["label"], "Time": match["time"],
                    "Match": f'{match["home_team"]} vs {match["away_team"]}',
                    "Available": match["available_count"], "Coverage": match["coverage"],
                } for day in live["days"] for match in day["matches"]]
                st.dataframe(pd.DataFrame(records), hide_index=True, use_container_width=True)
                if live["yet_to_respond"]:
                    st.caption("Awaiting response: " + ", ".join(live["yet_to_respond"]))


def render_week(db, tournament):
    if tournament == "SHL5":
        st.caption("Automatic availability · Friday 9 PM for next Tuesday–Friday · Monday 6 PM for Saturday–Sunday · Singapore time")
    now = singapore_now()
    current_week, _ = week_bounds(now.date())
    day = st.date_input("Week containing", now.date(), key=f"weekly_date_{tournament}_{current_week:%Y%m%d}")
    start, end = week_bounds(day)
    st.subheader(f"{start:%d %b} – {end - timedelta(days=1):%d %b %Y}")
    if notice := st.session_state.pop("schedule_notice", None):
        st.success(notice)
    scope = {"tournament": tournament, "start": start, "end": end, "now": now}
    upcoming = rows(db, f"""
        SELECT id,starts_at,home_team,away_team,poll_state FROM fixtures
        WHERE {WEEK_FILTER} AND starts_at>:now ORDER BY starts_at,id
    """, scope)
    if not upcoming:
        st.info("No upcoming matches for this week.")
        return
    saved = rows(db, f"""
        SELECT a.fixture_id,a.role,p.name,a.confirmed,a.status
        FROM assignments a JOIN people p ON p.id=a.person_id
        WHERE a.fixture_id IN (SELECT id FROM fixtures WHERE {WEEK_FILTER} AND starts_at>:now)
    """, scope)
    by_match = {}
    for duty in saved:
        by_match.setdefault(duty["fixture_id"], {})[duty["role"]] = duty
    for match in upcoming:
        duties = by_match.get(match["id"], {})
        label = {"OPEN": "Collecting availability", "FROZEN": "Ready to allocate",
                 "PUBLISHED": "Published"}.get(match["poll_state"], "Ready to enable")
        if match["poll_state"] != "PUBLISHED" and duties:
            label = "Saved · ready to publish" if all(
                role in duties and duties[role]["confirmed"] and duties[role]["status"] == "ASSIGNED"
                for role in ("umpire_1", "umpire_2", "scorer")
            ) else "Allocation in progress"
        st.write(f"**{pd.Timestamp(match['starts_at']):%a %d %b · %I:%M %p}** · {match['home_team']} vs {match['away_team']} · {label}")
        if duties:
            st.caption(" · ".join(
                f"{title}: {duties[role]['name']}" + (" (replacement needed)" if duties[role]["status"] == "REPLACEMENT_REQUIRED" else "")
                for role, title in (("umpire_1", "Umpire 1"), ("umpire_2", "Umpire 2"), ("scorer", "Scorer"))
                if role in duties
            ))
    selection_key = f"weekly_selection_{tournament}_{start:%Y%m%d}"
    preset = st.radio("Choose matches", ["Entire week", "Tuesday–Friday", "Saturday–Sunday", "Pick matches"], horizontal=True, key=selection_key)
    candidates = upcoming
    if preset == "Tuesday–Friday":
        candidates = [f for f in upcoming if pd.Timestamp(f["starts_at"]).weekday() in (1, 2, 3, 4)]
    elif preset == "Saturday–Sunday":
        candidates = [f for f in upcoming if pd.Timestamp(f["starts_at"]).weekday() in (5, 6)]
    lookup = {f["id"]: f for f in upcoming}
    selected_ids = st.multiselect("Selected matches", list(lookup),
        default=[f["id"] for f in candidates] if preset != "Pick matches" else [],
        format_func=lambda fid: f"{pd.Timestamp(lookup[fid]['starts_at']):%a %d %b · %I:%M %p} · {lookup[fid]['home_team']} vs {lookup[fid]['away_team']}",
        key=f"{selection_key}_{preset}")
    selected_matches = [lookup[fid] for fid in selected_ids]
    if st.button("Enable selected matches", type="primary",
                 disabled=not any(f["poll_state"] in ("CLOSED", "FROZEN") for f in selected_matches)):
        enable_week(db, tournament, start, end, selected_ids)
        st.rerun()
    if selected_matches and all(f["poll_state"] == "OPEN" for f in selected_matches):
        st.caption("All selected matches are already collecting availability.")
    if st.button("Unpublish selected matches",
                 disabled=not any(f["poll_state"] == "PUBLISHED" for f in selected_matches)):
        reopen_selected(db, tournament, start, end, selected_ids)
        st.rerun()
    st.caption("Unpublish removes selected duties from the umpire app. Saved allocations and availability remain available for editing and publishing later.")
    enabled = [f for f in selected_matches if f["poll_state"] in ("OPEN", "FROZEN")]
    if not enabled:
        return
    st.subheader("Allocate officials")
    if st.button("Suggest officials from availability"):
        propose(db, week=(tournament, start, end), fixture_ids=selected_ids)
        st.rerun()
    people = rows(db, "SELECT name,can_umpire,can_score FROM people WHERE active=true ORDER BY name")
    for match in enabled:
        fid = match["id"]
        with st.expander(f"{pd.Timestamp(match['starts_at']):%a %d %b · %I:%M %p} · {match['home_team']} vs {match['away_team']}"):
            available = {r["name"] for r in rows(db, "SELECT p.name FROM availability a JOIN people p ON p.id=a.person_id WHERE a.fixture_id=:id", {"id": fid})}
            st.caption("Available: " + (", ".join(sorted(available)) or "No responses yet"))
            assigned = {r["role"]: r["name"] for r in rows(db, "SELECT a.role,p.name FROM assignments a JOIN people p ON p.id=a.person_id WHERE a.fixture_id=:id", {"id": fid})}
            record = {"fixture_id": fid}
            with st.form(f"week_assign_{fid}"):
                for role, label in (("umpire_1", "Umpire 1"), ("umpire_2", "Umpire 2"), ("scorer", "Scorer")):
                    capability = "can_score" if role == "scorer" else "can_umpire"
                    names = [""] + sorted([p["name"] for p in people if p[capability]], key=lambda n: (n not in available, n))
                    current = assigned.get(role)
                    record[label] = st.selectbox(label, names, index=names.index(current) if current in names else 0,
                        format_func=lambda n: (n + (" · available" if n in available else "")) if n else "Choose official")
                if st.form_submit_button("Save allocation"):
                    choices = [record[key] for key in ("Umpire 1", "Umpire 2", "Scorer")]
                    if all(choices) and len(set(choices)) == 3:
                        save_allocation_board(db, [record])
                        st.session_state["schedule_notice"] = "Allocation saved. Use Publish selected matches to share it with officials."
                        st.rerun()
                    else:
                        st.warning("Choose three different officials.")
    if st.button("Publish selected matches and close availability"):
        try:
            close_week(db, tournament, start, end, selected_ids)
            st.rerun()
        except ValueError as error:
            st.warning(str(error))


def render_admin(db):
    brand(admin=True)
    if not admin_authenticated():
        return
    tournament_names = [item["name"] for item in rows(db, "SELECT name FROM tournaments ORDER BY name")]
    if "new_admin_tournament" in st.session_state:
        st.session_state.admin_tournament = st.session_state.pop("new_admin_tournament")
    tournament = st.selectbox("Tournament", tournament_names, key="admin_tournament")
    if st.session_state.get("_previous_tournament") != tournament:
        for key in list(st.session_state):
            if key.startswith(("allocation_", "review_", "published_", "quick_", "mobile_", "open_", "poll_", "weekly_selection")):
                del st.session_state[key]
        st.session_state["_previous_tournament"] = tournament
    with st.expander("Create tournament"):
        with st.form("create_tournament_form"):
            tournament_name = st.text_input("New tournament name", placeholder="SHL5")
            if st.form_submit_button("Create tournament"):
                try:
                    st.session_state.new_admin_tournament = create_tournament(db, tournament_name)
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
    # Streamlit tabs eagerly execute every panel on every widget interaction.
    # Conditional navigation keeps Supabase work limited to the visible page.
    admin_sections = ["Schedule", "Fixtures", "Season Workload", "More tools"]
    admin_section = st.radio(
        "Admin section",
        admin_sections,
        horizontal=True,
        label_visibility="collapsed",
        key="admin_navigation",
    )
    if admin_section == "Schedule":
        render_week(db, tournament)
        return
    if admin_section == "More tools":
        admin_section = st.selectbox("Tool", ["Allocations", "Allocation Board", "People", "Season Workload", "History", "Output", "Quick Admin", "Open Poll"])
        render_admin_live_panel(db, tournament)
    if admin_section == "Quick Admin":
        st.subheader("Quick Admin")
        live = live_poll_monitor(db, tournament=tournament)
        refresh_col, refreshed_col = st.columns([1, 1])
        if refresh_col.button("REFRESH LIVE POLL", use_container_width=True):
            st.rerun()
        refreshed_col.caption("Last refreshed: " + datetime.now(ZoneInfo(SGIA_TIMEZONE)).strftime("%I:%M %p SGT").lstrip("0"))
        st.markdown('<div class="live-title">LIVE POLL</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="live-sub"><strong>{live["responded"]} / {live["active_volunteers"]} Responded</strong> · {len(live["yet_to_respond"])} Yet to Respond · {len(live["needs_review"])} Needs Review · {live["open_matches"]} Open Matches</div>', unsafe_allow_html=True)
        live_cards = st.columns(2)
        live_metrics = (
            (live["active_volunteers"], "Active Volunteers"),
            (live["responded"], "Responded"),
            (len(live["yet_to_respond"]), "Yet to Respond"),
            (len(live["needs_review"]), "Needs Review"),
            (live["open_matches"], "Open Matches"),
        )
        for index, (value, label) in enumerate(live_metrics):
            live_cards[index % 2].markdown(f'<div class="quick-card"><div class="quick-number">{value}</div><div class="quick-label">{label}</div></div>', unsafe_allow_html=True)
        st.markdown("#### Yet to Respond")
        if live["yet_to_respond"]:
            st.markdown('<div class="live-alert">' + " · ".join(escape(name) for name in live["yet_to_respond"]) + '</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="live-alert live-ok">✓ Everyone has responded</div>', unsafe_allow_html=True)
        for title, names in (
            ("Viewed — Not Submitted", live["viewed_not_submitted"]),
            ("Responded — No Availability", live["responded_zero"]),
            ("Needs Review", live["needs_review"]),
        ):
            if names:
                st.markdown(f"#### {title}")
                st.markdown('<div class="live-alert">' + " · ".join(escape(name) for name in names) + '</div>', unsafe_allow_html=True)
        st.markdown('<div class="live-title">RESPONSE AUDIT</div>', unsafe_allow_html=True)
        audit_cycles = rows(db, "SELECT id,status,revision,created_at FROM poll_cycles ORDER BY id DESC")
        if not audit_cycles:
            st.info("Open a poll to begin collecting response evidence.")
        else:
            cycle_labels = [f"Cycle {cycle['id']} · {cycle['status']} · Revision {cycle['revision']}" for cycle in audit_cycles]
            default_cycle = next((index for index, cycle in enumerate(audit_cycles) if cycle["id"] == live.get("poll_cycle_id")), 0)
            selected_cycle_label = st.selectbox("Poll cycle", cycle_labels, index=default_cycle, key="response_audit_cycle")
            selected_cycle = audit_cycles[cycle_labels.index(selected_cycle_label)]
            audit = response_audit(db, selected_cycle["id"])
            audit_names = [person["Person"] for person in audit["people"]]
            audit_name = st.selectbox("Volunteer", audit_names, key="response_audit_person")
            audited = next(person for person in audit["people"] if person["Person"] == audit_name)
            warning = " · ⚠ NEEDS REVIEW — Poll changed after last submission" if audited["Needs Review"] else ""
            st.markdown(f"### {escape(audited['Person'])}")
            st.markdown(f"**{escape(audited['Status'])}**{warning}")
            details = [
                ("First viewed", audited["First Viewed SGT"] or "No recorded view"),
                ("First submitted", audited["First Submitted SGT"] or "Not submitted"),
                ("Last updated", audited["Last Updated SGT"] or "Not submitted"),
                ("Submissions", str(audited["Submission Count"])),
                ("Current selection", f"{audited['Selected Count']} matches"),
                ("Device", audited["Device"]), ("Browser", audited["Browser"]),
            ]
            for label, value in details:
                st.markdown(f"**{label}:** {escape(value)}")
            if audited["Evidence Source"] == "LEGACY_BACKFILL":
                st.info("Legacy response imported — exact original view history is unavailable.")
            st.markdown("#### Current Selections")
            if audited["Current Selections"]:
                for selection in audited["Current Selections"]:
                    st.markdown(f"**{escape(selection['when'])}**  \n{escape(selection['match'])}")
            elif audited["Submission Count"]:
                st.caption("Zero fixtures were saved in the latest response.")
            else:
                st.caption("No submission has been recorded.")
            st.markdown("#### Activity History")
            history = activity_history(db, audit["cycle"]["id"], audited["person_id"])
            if not history:
                st.caption("No activity evidence recorded.")
            for event in history:
                wording = {"VIEWED": "Poll successfully viewed", "SUBMITTED": "Submission recorded", "UPDATED": "Update recorded", "LEGACY_IMPORTED": "Legacy response imported"}.get(event["event_type"], event["event_type"].title())
                if event["event_type"] in ("SUBMITTED", "UPDATED", "LEGACY_IMPORTED"):
                    with st.expander(f"{event['timestamp']} — {wording} · {event['selected_count']} fixtures saved"):
                        if event["selections"]:
                            for selection in event["selections"]:
                                st.write(f"{selection['when']} — {selection['match']}")
                        else:
                            st.write("Zero fixtures were saved.")
                else:
                    st.write(f"{event['timestamp']} — {wording}")
            st.download_button("DOWNLOAD RESPONSE AUDIT CSV", response_audit_csv(audit), "sgia-response-audit.csv", "text/csv", use_container_width=True)
        if not live["days"]:
            st.info("No availability poll is currently open.")
        for day in live["days"]:
            with st.expander(f'{day["label"].upper()} · {len(day["matches"])} Matches · {day["unique_available"]} Unique Available', expanded=True):
                for match in day["matches"]:
                    covered = match["coverage"] == "COVERED"
                    coverage_class = "coverage-covered" if covered else "coverage-warning"
                    coverage_icon = "✓" if covered else "⚠"
                    names = " · ".join(escape(person["name"]) for person in match["available"]) or "No volunteers available"
                    st.markdown(
                        f'<div class="match-live"><strong>{match["time"]}</strong><br>{escape(match["home_team"])} vs {escape(match["away_team"])}<br>'
                        f'<b>{match["available_count"]} AVAILABLE</b><br><span class="{coverage_class}">{coverage_icon} {match["coverage"]}</span><br>'
                        f'<span class="live-sub">{match["umpire_count"]} umpire capable · {match["scorer_count"]} scorer capable</span>'
                        f'<div class="match-people">{names}</div></div>',
                        unsafe_allow_html=True,
                    )
        quick_counts = rows(db, """
            SELECT
              (SELECT COUNT(*) FROM fixtures WHERE tournament=:tournament AND starts_at>=CURRENT_TIMESTAMP) upcoming,
              (SELECT COUNT(*) FROM fixtures WHERE tournament=:tournament AND poll_state='OPEN') open_count,
              (SELECT COUNT(DISTINCT person_id) FROM availability a JOIN fixtures f ON f.id=a.fixture_id WHERE f.tournament=:tournament AND f.poll_state IN ('OPEN','FROZEN')) responses,
              (SELECT COUNT(*) FROM assignments a JOIN fixtures f ON f.id=a.fixture_id WHERE f.tournament=:tournament AND a.status='REPLACEMENT_REQUIRED') required
        """, {"tournament": tournament})[0]
        cards = st.columns(2)
        for index, (value, label) in enumerate(((quick_counts["upcoming"],"Upcoming Matches"),(quick_counts["open_count"],"Open Poll"),(quick_counts["responses"],"With Availability"),(quick_counts["required"],"Replacement Required"))):
            cards[index % 2].markdown(f'<div class="quick-card"><div class="quick-number">{value}</div><div class="quick-label">{label}</div></div>', unsafe_allow_html=True)
        st.markdown("#### Season workload")
        for person in season_workload(db, tournament=tournament)[:5]:
            st.markdown(
                f'<div class="quick-card"><strong>{person["name"]}</strong><br>'
                f'<span class="quick-label">Completed {person["games_completed"]} · Umpire {person["umpire_completed"]} · '
                f'Scorer {person["scorer_completed"]} · Upcoming {person["upcoming_duties"]} · Total {person["total_assigned"]}</span></div>',
                unsafe_allow_html=True,
            )
        st.markdown("#### Quick actions")
        qa1, qa2 = st.columns(2)
        if qa1.button("FREEZE POLL", key="quick_freeze"):
            transition_poll_state(db, "OPEN", "FROZEN", tournament=tournament)
            st.rerun()
        if qa2.button("GENERATE ALLOCATION", key="quick_generate"):
            propose(db, regenerate_unconfirmed=True, tournament=tournament); st.rerun()
        st.markdown("#### + Add match")
        q_date = st.text_input("Date", placeholder="22-Aug-2026", key="quick_date")
        q_time = st.text_input("Time", placeholder="7:00 PM", key="quick_time")
        q_team1 = st.text_input("TEAM 1", key="quick_team1")
        q_team2 = st.text_input("TEAM 2", key="quick_team2")
        q_add, q_open = st.columns(2)
        def quick_add(open_poll=False):
            if add_fixture(db,q_date,q_time,q_team1,q_team2,tournament=tournament):
                if open_poll:
                    fixture_id = rows(db, "SELECT id FROM fixtures WHERE home_team=:home AND away_team=:away ORDER BY id DESC LIMIT 1", {"home":q_team1.strip(),"away":q_team2.strip()})[0]["id"]
                    set_fixture_poll_state(db, fixture_id, "OPEN")
                st.success("Match added" + (" and poll opened." if open_poll else ".")); st.rerun()
            else: st.warning("Duplicate fixture was not added.")
        if q_add.button("ADD MATCH", key="quick_add"):
            try: quick_add(False)
            except ValueError as error: st.error(str(error))
        if q_open.button("ADD & OPEN POLL", key="quick_add_open"):
            try: quick_add(True)
            except ValueError as error: st.error(str(error))
        st.markdown("#### Matches")
        mobile_fixtures = rows(db,"SELECT f.*,COUNT(a.person_id) responses FROM fixtures f LEFT JOIN availability a ON a.fixture_id=f.id WHERE f.tournament=:tournament AND f.starts_at>=:today GROUP BY f.id ORDER BY f.starts_at LIMIT 12", {"tournament": tournament, "today": datetime.now(ZoneInfo(SGIA_TIMEZONE)).replace(hour=0,minute=0,second=0,microsecond=0,tzinfo=None)})
        for fixture in mobile_fixtures:
            with st.expander(f"{pd.Timestamp(fixture['starts_at']).strftime('%a %d %b · %I:%M %p')} — {fixture['home_team']} vs {fixture['away_team']}"):
                st.markdown(f'<span class="match-badge status-{fixture["match_status"].lower()}">{fixture["match_status"]}</span> · {fixture["poll_state"]} · {fixture["responses"]} available', unsafe_allow_html=True)
                action_cols=st.columns(4)
                for idx,(label,state) in enumerate((("Open","OPEN"),("Close","CLOSED"),("Freeze","FROZEN"),("Publish","PUBLISHED"))):
                    if action_cols[idx].button(label,key=f"mobile_state_{fixture['id']}_{state}"):
                        set_fixture_poll_state(db, fixture["id"], state)
                        st.rerun()
                match_actions = st.columns(3)
                for idx, (label, status) in enumerate((("MARK COMPLETED", "COMPLETED"), ("MARK CANCELLED", "CANCELLED"), ("RESTORE TO SCHEDULED", "SCHEDULED"))):
                    if match_actions[idx].button(label, key=f"match_status_{fixture['id']}_{status}"):
                        try:
                            set_match_status(db, fixture["id"], status)
                            st.success(f"Match is now {status}.")
                            st.rerun()
                        except ValueError as error:
                            st.warning(str(error))
        st.markdown("#### Final allocation")
        quick_board = allocation_board(db, tournament=tournament)
        active_names = [person["name"] for person in rows(db,"SELECT name FROM people WHERE active=true ORDER BY name")]
        for match in quick_board:
            with st.container(border=True):
                st.write(f"**{match['Day']} · {match['Time']}**")
                st.caption(f"{match['TEAM 1']} vs {match['TEAM 2']}")
                edited_match = dict(match)
                for role in ("Umpire 1","Umpire 2","Scorer"):
                    current = match[role] if match[role] in active_names else active_names[0]
                    edited_match[role] = st.selectbox(role,active_names,index=active_names.index(current),key=f"quick_{match['fixture_id']}_{role}")
                if st.button("SAVE",key=f"quick_save_{match['fixture_id']}"):
                    save_allocation_board(db,[edited_match]);st.success("Assignment saved.");st.rerun()
        if quick_board:
            quick_png=allocation_board_png(quick_board,"assets/sgia-logo.png")
            st.image(quick_png,use_container_width=True)
            st.download_button("DOWNLOAD PNG",quick_png,"sgia-official-allocation.png","image/png",key="quick_png")
            st.download_button("DOWNLOAD CSV",pd.DataFrame(quick_board)[BOARD_COLUMNS].to_csv(index=False),"sgia-allocation.csv","text/csv",key="quick_csv")
            st.text_area("COPY WHATSAPP MESSAGE",allocation_message(db, tournament=tournament),height=220,key="quick_whatsapp")
    if admin_section == "Open Poll":
        st.subheader("Availability schedule")
        st.caption("Prepare upcoming games here. Past dates are hidden automatically; match status is never changed automatically.")
        today = datetime.now(ZoneInfo(SGIA_TIMEZONE)).date()
        filter_cols = st.columns(3)
        start_date = filter_cols[0].date_input("From date", today, key="poll_from")
        end_date = filter_cols[1].date_input("To date", today + timedelta(days=14), key="poll_to")
        status_filter = filter_cols[2].selectbox("Show", ["Ready to open / Open", "Frozen", "Published", "All states"], key="poll_status_filter")
        if end_date < start_date:
            st.warning("Choose a To date on or after From date.")
            return
        state_filter = {"Ready to open / Open": "AND f.poll_state IN ('OPEN','CLOSED') AND f.match_status='SCHEDULED'", "Frozen": "AND f.poll_state='FROZEN'", "Published": "AND f.poll_state='PUBLISHED'", "All states": ""}[status_filter]
        params = {"start": datetime.combine(start_date, datetime.min.time()), "end": datetime.combine(end_date + timedelta(days=1), datetime.min.time())}
        params["tournament"] = tournament
        where = f"f.tournament=:tournament AND f.starts_at>=:start AND f.starts_at<:end {state_filter}"
        count = rows(db, f"SELECT COUNT(*) n FROM fixtures f WHERE {where}", params)[0]["n"]
        pages = max(1, (count + 11) // 12)
        page = st.selectbox("Page", list(range(1, pages + 1)), key="poll_page")
        params.update({"limit": 12, "offset": (page - 1) * 12})
        fixtures = rows(db, f"SELECT f.* FROM fixtures f WHERE {where} ORDER BY f.starts_at LIMIT :limit OFFSET :offset", params)
        st.caption(f"{count} matching games · showing at most 12 per page. Other open slots are preserved when you save.")
        if not fixtures:
            st.info("No games match these filters. Adjust the dates or status above.")
        voter_map = {}
        if fixtures:
            ids = {f"id_{index}": fixture["id"] for index, fixture in enumerate(fixtures)}
            placeholders = ",".join(f":{key}" for key in ids)
            for voter in rows(db, f"SELECT a.fixture_id,p.name FROM availability a JOIN people p ON p.id=a.person_id WHERE a.fixture_id IN ({placeholders}) ORDER BY p.name", ids):
                voter_map.setdefault(voter["fixture_id"], []).append(voter["name"])
        for fixture in fixtures:
            fixture["responses"] = len(voter_map.get(fixture["id"], []))
        state_counts = rows(db, "SELECT poll_state,COUNT(*) count FROM fixtures GROUP BY poll_state")
        st.caption(" · ".join(f"{item['poll_state']}: {item['count']}" for item in state_counts))
        freeze_col, publish_col = st.columns(2)
        if freeze_col.button("Freeze Open Poll", use_container_width=True):
            transition_poll_state(db, "OPEN", "FROZEN", tournament=tournament)
            st.success("Open availability is now frozen.")
            st.rerun()
        if publish_col.button("Publish Frozen Allocation", use_container_width=True):
            transition_poll_state(db, "FROZEN", "PUBLISHED", tournament=tournament)
            st.success("Allocation published. Volunteers can now see their confirmed duties.")
            st.rerun()
        opened = []
        for fixture in fixtures:
            locked = fixture["poll_state"] in ("FROZEN", "PUBLISHED") or fixture["match_status"] != "SCHEDULED"
            if st.checkbox(f"[{fixture['poll_state']}] {pd.Timestamp(fixture['starts_at']).strftime('%a %d %b, %I:%M %p')} — {fixture['home_team']} vs {fixture['away_team']} ({fixture['responses']} available)", value=fixture["poll_state"] == "OPEN", key=f"open_{fixture['id']}", disabled=locked):
                opened.append(fixture["id"])
            voters = voter_map.get(fixture["id"], [])
            if voters:
                st.caption("Available: " + ", ".join(voters))
        if st.button("Update open slots", disabled=not fixtures):
            update_open_slots(db, opened, visible_fixture_ids=[fixture["id"] for fixture in fixtures])
            st.success("Open slots updated")
            st.rerun()
        if fixtures:
            with st.expander("Record match completion / cancellation"):
                st.caption("To find older games, change From date above and choose All states. Completion updates Season Workload; only published games can be marked completed.")
                status_fixture = st.selectbox("Match to update", fixtures, format_func=lambda item: f"{pd.Timestamp(item['starts_at']).strftime('%d %b %Y %I:%M %p')} · {item['home_team']} vs {item['away_team']} · {item['match_status']}", key="poll_match_to_update")
                new_match_status = st.selectbox("Match status", ["COMPLETED", "CANCELLED", "SCHEDULED"], key="poll_match_status")
                if st.button("Save match status", key="poll_save_match_status"):
                    try:
                        set_match_status(db, status_fixture["id"], new_match_status)
                        st.rerun()
                    except ValueError as error:
                        st.warning(str(error))
    if admin_section == "Fixtures":
        st.subheader("Fixture Manager")
        fixture_section = st.radio(
            "Fixture action",
            ["Add Fixture", "Edit Fixture", "Bulk Import"],
            horizontal=True,
            label_visibility="collapsed",
            key="fixture_navigation",
        )
        if fixture_section == "Add Fixture":
            add_date = st.text_input("Date", placeholder="22-Aug-2026", key="fixture_add_date")
            add_time = st.text_input("Time", placeholder="11:00 AM", key="fixture_add_time")
            add_team_1 = st.text_input("TEAM 1", key="fixture_add_team_1")
            add_team_2 = st.text_input("TEAM 2", key="fixture_add_team_2")
            if st.button("Add Fixture"):
                try:
                    if add_fixture(db, add_date, add_time, add_team_1, add_team_2, tournament=tournament):
                        st.success("Fixture added.")
                    else:
                        st.warning("Duplicate fixture was not added.")
                except ValueError as error:
                    st.error(str(error))
        if fixture_section == "Edit Fixture":
            fixture_options = rows(db, "SELECT id,starts_at,home_team,away_team FROM fixtures WHERE tournament=:tournament AND starts_at>:now ORDER BY starts_at", {"tournament": tournament, "now": singapore_now()})
            fixture_labels = {f"{pd.Timestamp(item['starts_at']).strftime('%d-%b-%Y %I:%M %p')} · {item['home_team']} vs {item['away_team']}": item for item in fixture_options}
            selected_label = st.selectbox("Fixture", list(fixture_labels), key="fixture_edit_select")
            if selected_label:
                selected_fixture = fixture_labels[selected_label]
                starts = pd.Timestamp(selected_fixture["starts_at"])
                edit_date = st.text_input("Date", starts.strftime("%d-%b-%Y"), key="fixture_edit_date")
                edit_time = st.text_input("Time", starts.strftime("%I:%M %p").lstrip("0"), key="fixture_edit_time")
                edit_team_1 = st.text_input("TEAM 1", selected_fixture["home_team"], key="fixture_edit_team_1")
                edit_team_2 = st.text_input("TEAM 2", selected_fixture["away_team"], key="fixture_edit_team_2")
                if st.button("Save Fixture Changes"):
                    try:
                        edit_fixture(db, selected_fixture["id"], edit_date, edit_time, edit_team_1, edit_team_2)
                        st.success("Fixture updated.")
                        st.rerun()
                    except Exception as error:
                        st.error(f"Fixture could not be updated: {error}")
        if fixture_section == "Bulk Import":
            st.subheader("Fixture Bulk Import")
            st.markdown("**1. Download Template  \n2. Fill Schedule  \n3. Upload File  \n4. Preview  \n5. Import Ready Fixtures**")
            template_csv_col, template_xlsx_col = st.columns(2)
            template_csv_col.download_button(
                "DOWNLOAD CSV TEMPLATE",
                fixture_template_csv(),
                "sgia-fixture-template.csv",
                "text/csv",
                use_container_width=True,
            )
            template_xlsx_col.download_button(
                "DOWNLOAD EXCEL TEMPLATE",
                fixture_template_xlsx(),
                "sgia-fixture-template.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
            current_csv_col, current_xlsx_col = st.columns(2)
            current_csv_col.download_button(
                "DOWNLOAD CURRENT FIXTURES CSV",
                current_fixtures_csv(db, tournament),
                "sgia-current-fixtures.csv",
                "text/csv",
                use_container_width=True,
            )
            current_xlsx_col.download_button(
                "DOWNLOAD CURRENT FIXTURES EXCEL",
                current_fixtures_xlsx(db, tournament),
                "sgia-current-fixtures.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
            )
            uploaded_fixture_file = st.file_uploader(
                "UPLOAD FIXTURE FILE",
                type=["csv", "xlsx"],
                help="Upload the completed CSV or Excel template. Existing fixture times will be marked DUPLICATE.",
            )
            if uploaded_fixture_file and st.button("PREVIEW UPLOADED FILE", type="primary", use_container_width=True):
                try:
                    st.session_state.fixture_preview = preview_fixture_file(
                        db, uploaded_fixture_file.name, uploaded_fixture_file.getvalue(), tournament=tournament
                    )
                except Exception as error:
                    st.session_state.fixture_preview = [{
                        "Line": 1, "Day": "", "Date": "", "Time": "", "TEAM 1": "", "TEAM 2": "",
                        "Status": "ERROR", "Error": f"File could not be read: {error}",
                    }]
            st.markdown("#### OR Paste from Excel / Text")
            st.caption("Paste pipe-separated text, tab-separated rows copied from Excel/Google Sheets, or CSV. Day is optional.")
            bulk_text = st.text_area(
                "Paste fixtures",
                placeholder="Day | Date | Time | TEAM 1 | TEAM 2\nSaturday | 05-Sep-2026 | 11:00 AM | Team A | Team B",
                height=180,
            )
            if st.button("PREVIEW PASTED FIXTURES", use_container_width=True):
                st.session_state.fixture_preview = preview_bulk_fixtures(db, bulk_text, tournament=tournament)
            fixture_preview = st.session_state.get("fixture_preview", [])
            if fixture_preview:
                st.caption("Preview tournament: " + fixture_preview[0].get("tournament", tournament))
                preview_frame = pd.DataFrame(fixture_preview)
                for column in PREVIEW_COLUMNS:
                    if column not in preview_frame:
                        preview_frame[column] = ""
                st.markdown("#### Preview")
                st.dataframe(preview_frame[PREVIEW_COLUMNS], hide_index=True, use_container_width=True)
                ready = sum(item.get("Status") == "READY" for item in fixture_preview)
                duplicates = sum(item.get("Status") == "DUPLICATE" for item in fixture_preview)
                errors = sum(item.get("Status") == "ERROR" for item in fixture_preview)
                st.caption(f"READY: {ready} · DUPLICATE: {duplicates} · ERROR: {errors}")
                if st.button("IMPORT READY FIXTURES", type="primary", use_container_width=True, disabled=ready == 0):
                    imported = import_bulk_fixtures(db, fixture_preview)
                    duplicates += max(ready - imported, 0)
                    st.success(f"Imported: {imported} · Duplicates skipped: {duplicates} · Errors: {errors}")
                    st.session_state.fixture_preview = []
    if admin_section == "Allocations":
        st.subheader("Allocation Review")
        now = singapore_now()
        day = st.date_input("Week containing", now.date(), key="allocation_review_date")
        start, end = week_bounds(day)
        period = st.radio("Matches to review", ["Entire week", "Tuesday–Friday", "Saturday–Sunday"],
                          horizontal=True, key="allocation_review_period")
        if period == "Tuesday–Friday":
            start, end = start + timedelta(days=1), start + timedelta(days=5)
        elif period == "Saturday–Sunday":
            start += timedelta(days=5)
        start = max(start, now)
        st.caption(f"{tournament} · Upcoming matches through {end - timedelta(days=1):%a %d %b}")
        scheduled = rows(db, f"""
            SELECT starts_at,home_team,away_team,poll_state FROM fixtures
            WHERE {WEEK_FILTER} ORDER BY starts_at
        """, {"tournament": tournament, "start": start, "end": end})
        for match in scheduled:
            if match["poll_state"] in ("CLOSED", "PUBLISHED"):
                state = "Enable in Schedule" if match["poll_state"] == "CLOSED" else "Allocation published"
                st.write(f"{date_label(match['starts_at'])} · {match['home_team']} vs {match['away_team']} · {state}")
        review_rows = allocation_review(db, tournament=tournament, week=(start, end))
        left, right, confirm_all_col = st.columns(3)
        if left.button("Generate proposed allocation", disabled=not review_rows, use_container_width=True):
            propose(db, week=(tournament, start, end))
            st.rerun()
        if right.button("Regenerate unconfirmed only", disabled=not review_rows, use_container_width=True):
            propose(db, regenerate_unconfirmed=True, week=(tournament, start, end))
            st.rerun()
        proposed = [r for r in review_rows if r["Status"] == "Proposed"]
        if confirm_all_col.button("Confirm all proposed", disabled=not proposed, use_container_width=True):
            try:
                save_allocation_review(db, proposed, confirm=True)
                st.rerun()
            except ValueError as error:
                st.error(str(error))
        active_people = rows(db, "SELECT id,name,can_umpire,can_score FROM people WHERE active=true ORDER BY name")
        umpire_names = [person["name"] for person in active_people if person["can_umpire"]]
        scorer_names = [person["name"] for person in active_people if person["can_score"]]
        if not review_rows:
            st.info("No upcoming matches are awaiting allocation for these dates.")
        else:
            paste_scope = f"{tournament}_{start.date()}_{period}"
            paste_preview_key = f"allocation_paste_preview_{paste_scope}"
            notice = st.session_state.pop("allocation_paste_notice", None)
            if notice:
                st.success(notice)
            with st.expander("Paste allocations", expanded=paste_preview_key in st.session_state):
                with st.form(f"allocation_paste_{paste_scope}"):
                    pasted = st.text_area(
                        "One match per line, in umpire 1, umpire 2, scorer order",
                        placeholder="Sat 11 AM Umpire Name, Umpire Name, Scorer Name",
                        height=180,
                    )
                    if st.form_submit_button("Preview allocations"):
                        st.session_state[paste_preview_key] = pasted
                if paste_preview_key in st.session_state:
                    records, errors = preview_allocations(st.session_state[paste_preview_key], review_rows, active_people)
                    for error in errors:
                        st.error(error)
                    if records:
                        columns = ["Date", "Time", "Team 1", "Team 2", "Umpire 1", "Umpire 2", "Scorer"]
                        st.dataframe(pd.DataFrame(records)[columns], hide_index=True, use_container_width=True)
                    if st.button("Save and confirm preview", disabled=bool(errors), type="primary"):
                        try:
                            save_allocation_review(db, records, confirm=True)
                        except ValueError as error:
                            st.error(str(error))
                        else:
                            del st.session_state[paste_preview_key]
                            st.session_state["allocation_paste_notice"] = f"Saved and confirmed {len(records)} match allocations. Publish them from Schedule."
                            st.rerun()
            desktop_frame = pd.DataFrame(review_rows)
            with st.container(key="desktop_allocation_review"):
                st.markdown("#### Fixture allocation table")
                with st.form("desktop_allocation_edit_form"):
                    edited_review = st.data_editor(
                        desktop_frame,
                        hide_index=True,
                        use_container_width=True,
                        disabled=["fixture_id", "Date", "Time", "Team 1", "Team 2", "Reason", "Status", "Actions"],
                        column_config={
                            "fixture_id": None,
                            "Umpire 1": st.column_config.SelectboxColumn("Umpire 1", options=umpire_names, required=True),
                            "Umpire 2": st.column_config.SelectboxColumn("Umpire 2", options=umpire_names, required=True),
                            "Scorer": st.column_config.SelectboxColumn("Scorer", options=scorer_names, required=True),
                        },
                        key=f"allocation_review_table_{tournament}_{day}_{period}_{tuple(r['fixture_id'] for r in review_rows)}",
                    )
                    edited_records = edited_review.to_dict("records")
                    action_labels = [f"{record['Date']} · {record['Time']} · {record['Team 1']} vs {record['Team 2']}" for record in edited_records]
                    selected_label = st.selectbox("Fixture for row action", action_labels)
                    selected_record = edited_records[action_labels.index(selected_label)]
                    save_row, confirm_row, save_all, confirm_visible = st.columns(4)
                    if save_row.form_submit_button("Save row", use_container_width=True):
                        try:
                            save_allocation_review(db, [selected_record], confirm=False)
                            st.success("Selected row saved.")
                            st.rerun()
                        except ValueError as error:
                            st.error(str(error))
                    if confirm_row.form_submit_button("Confirm row", use_container_width=True):
                        try:
                            save_allocation_review(db, [selected_record], confirm=True)
                            st.success("Selected row confirmed.")
                            st.rerun()
                        except ValueError as error:
                            st.error(str(error))
                    if save_all.form_submit_button("Save all visible", use_container_width=True):
                        try:
                            save_allocation_review(db, edited_records, confirm=False)
                            st.success("Visible allocation rows saved.")
                            st.rerun()
                        except ValueError as error:
                            st.error(str(error))
                    if confirm_visible.form_submit_button("Confirm all visible", use_container_width=True):
                        try:
                            save_allocation_review(db, edited_records, confirm=True)
                            st.success("Visible allocation rows confirmed.")
                            st.rerun()
                        except ValueError as error:
                            st.error(str(error))
            with st.container(key="mobile_allocation_review"):
                for review in review_rows:
                    with st.container(border=True):
                        st.write(f"**{review['Date']} · {review['Time']}**")
                        st.write(f"{review['Team 1']} vs {review['Team 2']}")
                        mobile = dict(review)
                        for column, options in (("Umpire 1", umpire_names), ("Umpire 2", umpire_names), ("Scorer", scorer_names)):
                            options = [""] + options
                            current = review[column] if review[column] in options else ""
                            mobile[column] = st.selectbox(column, options, index=options.index(current), key=f"mobile_review_{review['fixture_id']}_{column}")
                        st.caption(f"{review['Status']} · {review['Reason'] or 'Manual selection'}")
                        save_row, confirm_row = st.columns(2)
                        if save_row.button("Save row", key=f"save_review_{review['fixture_id']}", use_container_width=True):
                            try:
                                save_allocation_review(db, [mobile], confirm=False)
                                st.success("Row saved.")
                                st.rerun()
                            except ValueError as error:
                                st.error(str(error))
                        if confirm_row.button("Confirm row", key=f"confirm_review_{review['fixture_id']}", use_container_width=True):
                            try:
                                save_allocation_review(db, [mobile], confirm=True)
                                st.success("Row confirmed.")
                                st.rerun()
                            except ValueError as error:
                                st.error(str(error))
    if admin_section == "Allocation Board":
        st.subheader("Current Allocation Board")
        allocation_summary = current_allocation_summary(db, tournament=tournament)
        if allocation_summary:
            st.caption(allocation_cycle_caption(allocation_summary))
        replacements = rows(db, """
            SELECT a.fixture_id,a.role,a.person_id,p.name,f.starts_at,f.home_team,f.away_team
            FROM assignments a JOIN people p ON p.id=a.person_id JOIN fixtures f ON f.id=a.fixture_id
            WHERE f.tournament=:tournament AND a.status='REPLACEMENT_REQUIRED' ORDER BY f.starts_at,a.role
        """, {"tournament": tournament})
        if replacements:
            st.error(f"{len(replacements)} assignment(s) require replacement")
            active_people = rows(db, "SELECT id,name FROM people WHERE active=true ORDER BY name")
            for replacement in replacements:
                with st.container(border=True):
                    st.write(f"⚠️ **Replacement Required** — {date_label(replacement['starts_at'])} · {replacement['home_team']} vs {replacement['away_team']} · {replacement['role'].replace('_',' ').title()} ({replacement['name']} withdrew)")
                    suggest_col, manual_col = st.columns(2)
                    if suggest_col.button("Suggest Replacement", key=f"suggest_{replacement['fixture_id']}_{replacement['role']}"):
                        candidate = suggest_replacement(db, replacement["fixture_id"], replacement["role"])
                        if candidate:
                            st.success(f"Suggested {candidate['name']}. Review and confirm below.")
                            st.rerun()
                        else:
                            st.warning("No eligible available replacement found.")
                    options = [person["name"] for person in active_people if person["id"] != replacement["person_id"]]
                    manual = manual_col.selectbox("Manual replacement", options, key=f"manual_{replacement['fixture_id']}_{replacement['role']}")
                    if manual_col.button("Assign Replacement", key=f"assign_replacement_{replacement['fixture_id']}_{replacement['role']}"):
                        person_id = next(person["id"] for person in active_people if person["name"] == manual)
                        replace_assignment(db, replacement["fixture_id"], replacement["role"], person_id)
                        st.rerun()
        board_rows = allocation_board(db, tournament=tournament)
        if not board_rows:
            if allocation_summary:
                st.info("Generate proposed allocations first to populate the board.")
            else:
                st.info("No current allocation is being prepared.")
        else:
            active_names = [person["name"] for person in rows(db, "SELECT name FROM people WHERE active=true ORDER BY name")]
            board_frame = pd.DataFrame(board_rows)
            edited_board = st.data_editor(
                board_frame,
                hide_index=True,
                use_container_width=True,
                disabled=["fixture_id", "Day", "Date", "Time", "TEAM 1", "TEAM 2"],
                column_config={
                    "fixture_id": None,
                    "Umpire 1": st.column_config.SelectboxColumn("Umpire 1", options=active_names, required=True),
                    "Umpire 2": st.column_config.SelectboxColumn("Umpire 2", options=active_names, required=True),
                    "Scorer": st.column_config.SelectboxColumn("Scorer", options=active_names, required=True),
                },
                key="allocation_board_editor",
            )
            if st.button("Save Final Allocation Board", type="primary"):
                save_allocation_board(db, edited_board.to_dict("records"))
                st.success("Final allocation board saved and confirmed.")
                st.rerun()
            preview_records = edited_board.to_dict("records")
            png = allocation_board_png(preview_records, "assets/sgia-logo.png")
            st.subheader("Image Preview")
            st.image(png, use_container_width=True)
            st.download_button("Download PNG", png, "sgia-official-allocation.png", "image/png")
            st.download_button("Download Board CSV", edited_board[BOARD_COLUMNS].to_csv(index=False), "sgia-allocation-board.csv", "text/csv")
        published_cycles = published_allocation_cycles(db, tournament=tournament)
        if published_cycles:
            with st.expander("Published Allocations"):
                labels = {
                    f"{pd.Timestamp(cycle['starts_at']).strftime('%d %b %Y')} \u2013 {pd.Timestamp(cycle['ends_at']).strftime('%d %b %Y')} | {cycle['match_count']} matches": cycle
                    for cycle in published_cycles
                }
                published_label = st.selectbox("Published cycle", list(labels), key="published_allocation_cycle")
                published_board = allocation_board(db, confirmed_only=True, cycle_id=labels[published_label]["id"], tournament=tournament, published_only=True)
                if published_board:
                    st.dataframe(pd.DataFrame(published_board)[BOARD_COLUMNS], hide_index=True, use_container_width=True)
                    by_id = {r["fixture_id"]: r for r in published_board}
                    def fixture_label(fid):
                        r = by_id[fid]
                        return f"{r['Day']} {r['Date']} · {r['Time']} · {r['TEAM 1']} vs {r['TEAM 2']}"
                    chosen = st.multiselect("Matches to share", list(by_id), default=list(by_id),
                                            format_func=fixture_label,
                                            key=f"published_share_{tournament}_{labels[published_label]['id']}")
                    selected = [r for r in published_board if r["fixture_id"] in chosen]
                    if selected:
                        png = allocation_board_png(selected, "assets/sgia-logo.png")
                        st.image(png, caption="SGIA Official · Published allocation", use_container_width=True)
                        st.download_button("Download published allocation PNG", png,
                                           f"{tournament}-{selected[0]['Date']}-allocation.png", "image/png")
                else:
                    st.info("This published cycle has no confirmed allocation rows.")
    if admin_section == "People":
        roster = rows(db, "SELECT id,name,can_umpire,can_score,preferred_role,active,CASE WHEN pin_hash IS NULL THEN 'NOT SET' ELSE 'SET' END pin_status FROM people ORDER BY name")
        edited = st.data_editor(pd.DataFrame(roster), disabled=["id", "pin_status"], hide_index=True, num_rows="dynamic")
        if st.button("Save people"):
            with db.begin() as connection:
                for _, person in edited.iterrows():
                    values = {"name": person["name"], "umpire": bool(person["can_umpire"]), "score": bool(person["can_score"]), "preferred": person["preferred_role"], "active": bool(person["active"])}
                    if pd.isna(person.get("id")):
                        connection.execute(text("INSERT INTO people(name,can_umpire,can_score,preferred_role,active) VALUES(:name,:umpire,:score,:preferred,:active)"), values)
                    else:
                        values["id"] = int(person["id"])
                        connection.execute(text("UPDATE people SET name=:name,can_umpire=:umpire,can_score=:score,preferred_role=:preferred,active=:active WHERE id=:id"), values)
            st.success("People saved")
            st.rerun()
        st.subheader("Personal PIN")
        pin_people = rows(db, "SELECT id,name,CASE WHEN pin_hash IS NULL THEN 'NOT SET' ELSE 'SET' END pin_status FROM people WHERE active=true ORDER BY name")
        pin_names = [f"{person['name']} · {person['pin_status']}" for person in pin_people]
        pin_selection = st.selectbox("Volunteer", pin_names, key="pin_person")
        new_pin = st.text_input("New 4-digit PIN", type="password", max_chars=4, key="new_person_pin")
        revoke = st.checkbox("Revoke remembered devices", value=True, key="revoke_person_devices")
        if st.button("Set / Reset PIN"):
            person = pin_people[pin_names.index(pin_selection)]
            try:
                set_person_pin(db, person["id"], new_pin, revoke_tokens=revoke)
                st.success("PIN securely updated. The plaintext PIN was not stored.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))
    if admin_section == "Season Workload":
        st.subheader(f"{tournament} · Season Workload")
        st.caption("Confirmed allocations count as completed from midnight after match day (Singapore time). Cancelled matches are excluded. You can mark a match completed earlier on match day.")
        pending = rows(db, """
            SELECT id,starts_at,home_team,away_team FROM fixtures
            WHERE tournament=:tournament AND match_status='SCHEDULED' AND poll_state='PUBLISHED'
              AND starts_at>=:today AND starts_at<=:now ORDER BY starts_at DESC
        """, {"tournament": tournament, "now": singapore_now(), "today": singapore_now().date()})
        if pending:
            with st.expander(f"Mark a played match completed ({len(pending)})"):
                match = st.selectbox("Played match", pending, format_func=lambda f:
                    f"{date_label(f['starts_at'])} · {f['home_team']} vs {f['away_team']}", key=f"workload_match_{tournament}")
                if st.button("Mark match completed", key=f"complete_{match['id']}"):
                    set_match_status(db, match["id"], "COMPLETED")
                    st.rerun()
        workload_search = st.text_input("Search person", key="workload_search").strip().lower()
        workload = season_workload(db, tournament=tournament)
        if workload_search:
            workload = [person for person in workload if workload_search in person["name"].lower()]
        workload_frame = pd.DataFrame(workload).rename(columns={
            "name": "Person", "games_completed": "Completed", "umpire_completed": "Umpire",
            "scorer_completed": "Scorer", "upcoming_duties": "Upcoming", "total_assigned": "Total Assigned", "awaiting_completion": "Awaiting completion",
        })
        if not workload_frame.empty:
            desktop_columns = ["Person", "Completed", "Umpire", "Scorer", "Upcoming", "Awaiting completion", "Total Assigned"]
            st.dataframe(workload_frame[desktop_columns], hide_index=True, use_container_width=True)
            st.download_button("Download Workload CSV", workload_frame[desktop_columns].to_csv(index=False), "sgia-season-workload.csv", "text/csv")
            st.markdown("#### Mobile summary")
            for person in workload:
                st.markdown(
                    f'<div class="quick-card"><strong>{person["name"]}</strong><br>Completed {person["games_completed"]}<br>'
                    f'<span class="quick-label">Umpire {person["umpire_completed"]} | Scorer {person["scorer_completed"]}<br>'
                    f'Upcoming {person["upcoming_duties"]} · Awaiting completion {person["awaiting_completion"]} · Total {person["total_assigned"]}</span></div>',
                    unsafe_allow_html=True,
                )
        else:
            st.info("No active people match this search.")
    if admin_section == "History":
        st.subheader("Assignment History")
        history = assignment_history(db)
        if not history:
            st.info("No assignment events recorded yet.")
        else:
            people_filter = ["All"] + sorted({item["person"] for item in history} | {item["replacement"] for item in history if item["replacement"]})
            action_filter = ["All"] + sorted({item["action"] for item in history})
            filter_person = st.selectbox("Person", people_filter, key="history_person")
            filter_action = st.selectbox("Action", action_filter, key="history_action")
            filter_date = st.date_input("Date", value=None, key="history_date")
            display = []
            for item in history:
                starts = pd.Timestamp(item["starts_at"])
                if filter_person != "All" and filter_person not in (item["person"], item["replacement"]):
                    continue
                if filter_action != "All" and item["action"] != filter_action:
                    continue
                if filter_date and starts.date() != filter_date:
                    continue
                display.append({"Date": starts.strftime("%d-%b-%Y"), "Time": starts.strftime("%I:%M %p").lstrip("0"), "Match": f"{item['home_team']} vs {item['away_team']}", "Role": item["role"].replace("_", " ").title(), "Person": item["person"], "Action": item["action"], "Replacement": item["replacement"] or "", "Reason": item["reason"] or "", "Timestamp": item["created_at"]})
            st.dataframe(pd.DataFrame(display), hide_index=True, use_container_width=True)
        st.subheader("Match Status History")
        match_history = fixture_history(db)
        if match_history:
            st.dataframe(pd.DataFrame([{
                "Date": pd.Timestamp(item["starts_at"]).strftime("%d-%b-%Y"),
                "Time": pd.Timestamp(item["starts_at"]).strftime("%I:%M %p").lstrip("0"),
                "Match": f'{item["home_team"]} vs {item["away_team"]}',
                "Action": item["action"], "Previous": item["previous_status"], "New": item["new_status"],
                "Timestamp": item["created_at"],
            } for item in match_history]), hide_index=True, use_container_width=True)
        else:
            st.info("No match status events recorded yet.")
    if admin_section == "Output":
        st.subheader("Final Confirmed Allocation")
        allocation_summary = current_allocation_summary(db, tournament=tournament)
        if allocation_summary:
            st.caption(allocation_cycle_caption(allocation_summary) + ". Exports include only complete confirmed assignments in this batch.")
        final_board = confirmed_allocation_board(db, tournament=tournament) if allocation_summary else []
        if not allocation_summary:
            st.info("No current allocation is being prepared.")
        elif not final_board:
            st.info("No complete confirmed fixture allocations are ready for export.")
        else:
            if st.button("Regenerate preview", use_container_width=True):
                st.rerun()
            final_png = allocation_board_png(final_board, "assets/sgia-logo.png")
            st.markdown("#### Preview image")
            st.image(final_png, use_container_width=True)
            png_col, csv_col = st.columns(2)
            png_col.download_button("Download PNG", final_png, "sgia-official-allocation.png", "image/png", use_container_width=True)
            csv_col.download_button("Download CSV", allocation_board_csv(final_board), "sgia-official-allocation.csv", "text/csv", use_container_width=True)
        st.markdown("#### WhatsApp text")
        message = allocation_message(db, tournament=tournament) if allocation_summary else "\U0001f3cf *SGIA Umpires \u2013 Final Allocation*\n"
        st.text_area("Copy WhatsApp Message", message, height=360)


db = engine(schema_version="workload-duties-v1")


@st.fragment(run_every="60s")
def check_availability_schedule():
    closed = close_past_matches(db)
    opened = open_due_availability(db)
    if closed or opened:
        st.rerun()


check_availability_schedule()
if ADMIN_MODE:
    render_admin(db)
else:
    render_public(db)
