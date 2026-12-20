"""Web entry point. Pages are scripts; shared logic lives in the package."""

import sqlite3

import streamlit as st

from opportunity_hunter.presentation.animation import render_compass_animation
from opportunity_hunter.presentation.state import flash_message, initialize
from opportunity_hunter.presentation.retro import asset, inject_retro_style

st.set_page_config(
    page_title="Opportunity Hunter", page_icon=str(asset("icons/compass.svg")), layout="wide",
)
inject_retro_style()

try:
    store = initialize()
except (ValueError, OSError, sqlite3.Error) as error:
    st.error(f"The local workspace could not be loaded: {error}")
    st.caption("Run uv sync --locked from the project folder and check that fixtures are available.")
    st.stop()

with st.sidebar:
    with st.container(key="retro_brand"):
        with st.container(horizontal=True, wrap=False, vertical_alignment="center", gap="xsmall"):
            render_compass_animation()
            st.title("Opportunity Hunter", anchor=False)
        st.caption("Evidence-backed opportunity discovery.")
    st.divider()
    from opportunity_hunter.presentation.auth import render_account
    if store.account is not None:
        render_account(store.account)
    from opportunity_hunter.domain.services.timekeeping import DISPLAY_TIMEZONES
    st.selectbox("Display timezone", DISPLAY_TIMEZONES, key="display_timezone",
        on_change=lambda: store.set_display_timezone(st.session_state["display_timezone"]),
        help="Changes displayed times only. Reminder schedules keep the same instant.")
    if st.session_state["display_timezone"] not in DISPLAY_TIMEZONES:
        st.error("Choose a supported display timezone.")
        st.stop()
    if store.account is not None and store.account.is_demo:
        st.date_input("Demo scenario date", key="scenario_date",
            help="Synthetic eligibility checks use 20:30 Asia/Kolkata. Reminder scheduling always uses real time.")
        st.caption("Demo matching uses the scenario date. Reminder scheduling uses the real clock.")
    else:
        st.caption("Matching and reminders use the real current time.")
    with st.expander("About this demo"):
        st.markdown(
            "- Covers 9 categories: internships, jobs, research conferences, learning, "
            "scholarships, hackathons, fellowships, grants, and competitions.\n"
            "- All changes save locally in SQLite.\n"
            "- Use **Find opportunities** or **Verify sources** to check and bring in live official listings."
        )

page = st.navigation(
    [
        st.Page("app_pages/discover.py", title="Discover", default=True,
                help="Browse categories and inspect evidence-backed eligibility."),
        st.Page("app_pages/find_opportunities.py", title="Find opportunities",
                help="Search official sites or scan curated pages and review candidates."),
        st.Page("app_pages/live_sources.py", title="Verify sources",
                help="Open a pre-approved official page, cross-check extracted details, and import it."),
        st.Page("app_pages/profile.py", title="Profile",
                help="Edit your profile and verify facts used in eligibility checks."),
        st.Page("app_pages/documents.py", title="Documents",
                help="Upload a resume or documents to generate editable profile facts and preferences."),
        st.Page("app_pages/preferences.py", title="Preferences",
                help="Manage soft preferences (work mode, hours, priorities) without affecting eligibility."),
        st.Page("app_pages/email_import.py", title="Email import",
                help="Review a pasted email or .eml file before adding its opportunity to Discover."),
        st.Page("app_pages/saved.py", title="Saved",
                help="Revisit bookmarked opportunities and their current eligibility."),
        st.Page("app_pages/applications.py", title="Applications",
                help="Track requirement evidence, deadlines and application readiness."),
        st.Page("app_pages/activity.py", title="Activity",
                help="See persisted profile edits, saved opportunities and evaluation runs."),
    ],
    position="top",
)
flash_message()
page.run()
