"""Opportunity browsing and evidence inspection."""

import streamlit as st

from opportunity_hunter.presentation.components.opportunities import render_cards, render_detail
from opportunity_hunter.presentation.animation import render_ghost_animation
from opportunity_hunter.presentation.state import clear_discover_filters, current_store, scenario_time
from opportunity_hunter.presentation.view_models.catalog import (
    AVAILABILITY_LABELS,
    CATEGORY_LABELS,
    ELIGIBILITY_LABELS,
    RECOMMENDATION_LANE_DESCRIPTIONS,
    RECOMMENDATION_LANE_LABELS,
    RECOMMENDATION_LANE_ORDER,
    filter_matches,
    group_recommendation_lanes,
)

store = current_store()
as_of = scenario_time()
workspace = store.load(as_of=as_of)
selected = st.session_state.get("selected_opportunity")
detail = next((item for item in workspace.matches if item.opportunity.id == selected), None)

if detail and st.session_state.get("detail_origin") == "discover":
    render_detail(detail, store, origin="discover")
else:
    with st.container(key="retro_discover_hero"):
        hero_copy, hero_art = st.columns([3, 2], vertical_alignment="center")
        with hero_copy:
            st.caption("YOUR NEXT CHAPTER")
            st.title("Find your next opportunity", anchor=False)
            st.markdown("Explore a path, check the evidence, and keep what matters.")
        with hero_art:
            render_ghost_animation()
    synthetic_count = sum(match.opportunity.is_synthetic for match in workspace.matches)
    st.caption(
        f"{synthetic_count} synthetic listings and {len(workspace.matches) - synthetic_count} "
        "source-linked listings. Results reflect your profile and the scenario date."
    )

    catalog_view = st.segmented_control(
        "Catalog view", ["all", "imported", "saved", "synthetic"], required=True,
        format_func=lambda value: {
            "all": "All opportunities", "imported": "Imported opportunities",
            "saved": "Saved opportunities", "synthetic": "Demo opportunities",
        }[value],
        key="discover_view", persist_state="session", on_change=clear_discover_filters,
        help="Changing views clears search, category and status filters. Saving bookmarks a catalog listing.",
    )
    st.caption("Imports stay in the catalog. Bookmarks are also available on the Saved page.")
    st.button("Clear filters", key="discover_clear_filters", on_click=clear_discover_filters)

    query = st.text_input(
        "Search opportunities", key="discover_query", type="search",
        placeholder="Try Python, research, internship...",
        persist_state="session",
    )
    left, middle, right = st.columns([2, 1, 1])
    with left:
        categories = st.multiselect(
            "Opportunity categories", [item.value for item in CATEGORY_LABELS],
            format_func=lambda value: CATEGORY_LABELS[value], key="discover_categories",
            placeholder="All categories", persist_state="session",
        )
    with middle:
        eligibility = st.selectbox(
            "Eligibility", ["all", *[item.value for item in ELIGIBILITY_LABELS]],
            format_func=lambda value: "All results" if value == "all" else ELIGIBILITY_LABELS[value],
            key="discover_eligibility", persist_state="session",
        )
    with right:
        availability = st.selectbox(
            "Application status", ["all", *AVAILABILITY_LABELS],
            format_func=lambda value: "All statuses" if value == "all" else AVAILABILITY_LABELS[value],
            key="discover_availability", persist_state="session",
        )
    with st.container(horizontal=True, vertical_alignment="bottom"):
        sort = st.selectbox(
            "Sort by", ["fit", "eligibility", "title", "deadline"],
            format_func=lambda value: {
                "fit": "Best fit", "eligibility": "Eligibility first",
                "title": "Alphabetical", "deadline": "Closing date",
            }[value],
            key="discover_sort", width=220, persist_state="session",
        )
        limit = st.selectbox(
            "Show per lane", [6, 12, 24, "all"], key="discover_limit", width=150,
            format_func=lambda value: "All" if value == "all" else str(value), persist_state="session",
        )
        if st.button("Run discovery agent", key="run_discovery_agent"):
            with st.spinner("Checking trusted fixtures and verifying the catalog..."):
                trace = store.refresh_catalog(as_of=scenario_time())
            if trace.run.status.value == "succeeded":
                st.session_state["flash"] = trace.run.summary
                st.rerun()
            else:
                st.error(trace.run.summary)
        if st.button("Record eligibility checks", key="record_checks"):
            count = store.record_checks(as_of=scenario_time())
            st.session_state["flash"] = f"Recorded {count} eligibility checks. View the run in Activity."
            st.rerun()
    results = filter_matches(
        workspace.matches, query=query, categories=tuple(categories), eligibility=eligibility,
        availability=availability, sort=sort, catalog_view=catalog_view or "all",
    )
    lanes = group_recommendation_lanes(results, as_of=as_of)
    with st.grid(4):
        for lane in RECOMMENDATION_LANE_ORDER:
            with st.container(key=f"lane_metric_{lane.value}"):
                st.metric(RECOMMENDATION_LANE_LABELS[lane], len(lanes[lane]))

    if not results:
        st.info("No opportunities match these filters. Clear a filter or try a broader search.")
    else:
        per_lane = None if limit == "all" else int(limit)
        visible_count = sum(
            len(matches) if per_lane is None else min(per_lane, len(matches))
            for matches in lanes.values()
        )
        st.caption(f"Showing {visible_count} of {len(results)} matching opportunities across four lanes")
        if visible_count < len(results):
            st.info('More matches are saved in these lanes. Choose "All" under "Show per lane" to see them.')

        for lane in RECOMMENDATION_LANE_ORDER:
            matches = lanes[lane]
            st.subheader(f"{RECOMMENDATION_LANE_LABELS[lane]} ({len(matches)})", anchor=False)
            st.caption(RECOMMENDATION_LANE_DESCRIPTIONS[lane])
            if not matches:
                st.caption("No matches in this lane for the current filters.")
                continue
            visible = matches if per_lane is None else matches[:per_lane]
            render_cards(visible, store, origin="discover")
