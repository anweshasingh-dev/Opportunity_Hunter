"""Durable shortlist with current eligibility and deadline states."""

import streamlit as st

from opportunity_hunter.presentation.components.opportunities import render_cards, render_detail
from opportunity_hunter.presentation.state import current_store, scenario_time
from opportunity_hunter.presentation.view_models.catalog import filter_matches

store = current_store()
workspace = store.load(as_of=scenario_time())
selected = st.session_state.get("selected_opportunity")
detail = next((item for item in workspace.matches if item.opportunity.id == selected), None)

if detail and st.session_state.get("detail_origin") == "saved":
    render_detail(detail, store, origin="saved")
else:
    st.caption("YOUR SHORTLIST")
    st.title("Worth coming back to", anchor=False)
    st.caption("Saved locally, ready when you are. Eligibility updates with your profile.")
    saved = filter_matches(workspace.matches, saved_only=True)
    if saved:
        st.caption(f"{len(saved)} saved opportunities")
        render_cards(saved, store, origin="saved")
    else:
        st.info("Your shortlist is empty. Save an opportunity from Discover to keep it here.")
        if st.button("Explore opportunities", type="primary", icon=":material/explore:", key="saved_browse"):
            st.session_state["selected_opportunity"] = None
            st.switch_page("app_pages/discover.py")
