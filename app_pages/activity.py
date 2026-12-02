"""A plain-language history of actual local actions."""

import streamlit as st

from opportunity_hunter.presentation.components.agent_runs import render_agent_runs
from opportunity_hunter.presentation.state import current_store, scenario_time
from opportunity_hunter.presentation.view_models.catalog import format_datetime

workspace = current_store().load(as_of=scenario_time())
st.caption("A CLEAR RECORD")
st.title("Your activity", anchor=False)
st.caption("Profile edits, bookmarks, application checklists and checks are saved here. Browsing does not add history.")
render_agent_runs(workspace.agent_runs)
st.subheader("Local activity", anchor=False)
if not workspace.activity:
    st.info("No activity yet. Edit your profile, save or start an opportunity, or record eligibility checks.")
for event in workspace.activity:
    with st.container(border=True, key=f"activity_card_{event.id}"):
        st.markdown(f"**{event.title}**")
        st.caption(format_datetime(event.occurred_at))
        st.text(event.description)
