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
        st.caption("A little direction. A lot of possibility.")
    st.divider()
    st.badge("Demo workspace", color="orange")
    st.caption("Browse demo opportunities and reviewed live imports across 9 categories.")
    st.date_input(
        "Scenario date", key="scenario_date",
        help="Eligibility and deadlines use 20:30 IST on this date. Activity uses actual action times.",
    )
    st.caption("Internships · Jobs · Research · Learning · Funding · Challenges")
    st.divider()
    st.caption("Your changes are saved locally. Search and review official listings through Find opportunities.")

page = st.navigation(
    [
        st.Page("app_pages/discover.py", title="Discover", default=True,
                help="Browse categories and inspect evidence-backed eligibility."),
        st.Page("app_pages/find_opportunities.py", title="Find opportunities",
                help="Run bounded live discovery and review candidates before importing."),
        st.Page("app_pages/live_sources.py", title="Live sources",
                help="Extract an approved official page, review rules and dates, and import it into Discover."),
        st.Page("app_pages/profile.py", title="Profile",
                help="Edit the synthetic profile and verify the facts used in eligibility checks."),
        st.Page("app_pages/documents.py", title="Documents",
                help="Extract quote-backed profile facts from a resume, transcript or other document."),
        st.Page("app_pages/preferences.py", title="Preferences",
                help="Turn special notes into confirmed preferences that never change eligibility."),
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
