"""Native controls for live discovery; network calls occur only on Find opportunities."""

from datetime import datetime, timezone
import sqlite3

import streamlit as st

from opportunity_hunter.application.discovery_plan import plan_queries, default_categories
from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.domain.models.discovery import DISCOVERY_CATEGORIES, DiscoveryLimits, DiscoveryRequest
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.infrastructure.config import ConfigurationError, DiscoverySettings, LLMSettings
from opportunity_hunter.infrastructure.live import build_live_coordinator
from opportunity_hunter.infrastructure.source_registry import SOURCES
from opportunity_hunter.infrastructure.web_store import WebStore
from opportunity_hunter.presentation.components.import_review import render_import_receipt, render_import_review
from opportunity_hunter.presentation.view_models.catalog import CATEGORY_LABELS


def render_live_discovery(store: WebStore) -> None:
    st.title("Find opportunities", anchor=False)
    st.caption("Search official sites and review candidates before adding them to Discover.")
    try:
        model = LLMSettings.from_environment()
        search = DiscoverySettings.from_environment()
    except ConfigurationError as error:
        st.error(str(error))
        return
    workspace = store.load(as_of=datetime.now(timezone.utc))
    categories = st.multiselect(
        "Categories to search", [item.value for item in DISCOVERY_CATEGORIES],
        default=default_categories(workspace.profile), format_func=lambda value: CATEGORY_LABELS[value],
        key="live_find_categories", persist_state="session",
    )
    mode = st.selectbox(
        "How to search", ["web_search", "approved_sources"] if search.key_configured else
        ["approved_sources", "web_search"],
        format_func=lambda value: "Search official sites (Olostep)" if value == "web_search" else "Scan saved official pages",
        key="live_find_mode", persist_state="session",
        help="Web search uses Olostep across approved domains; scanning checks the curated list directly.",
    )
    pages = st.selectbox("Maximum fresh pages", [1, 2, 3, 4], index=2,
                         key="live_find_pages", persist_state="session")
    refresh_known = st.checkbox(
        "Refresh previously seen pages",
        key="live_find_refresh_known", persist_state="session",
        help=(
            "Off: known URLs are skipped before they consume the page budget. "
            "On: fresh URLs are checked first, then known pages are revisited for updates."
        ),
    )
    if mode == "web_search" and not search.key_configured:
        st.warning("Add OLOSTEP_API_KEY to .env for web search, or choose Scan saved official pages.")
    source_urls = {
        category: tuple(source.seed_url for source in SOURCES if source.category == category)
        for category in DISCOVERY_CATEGORIES
    }
    selected = tuple(OpportunityType(value) for value in categories)
    queries = plan_queries(
        workspace.profile, selected, source_urls=source_urls, as_of=datetime.now(timezone.utc),
    )
    with st.expander("Queries, approved sites, and cost limits"):
        st.markdown(
            f"- Checks up to **{pages} {'page(s)' if refresh_known else 'fresh page(s)'}**; "
            f"Gemini use capped at **${search.max_cost_usd:.2f}** per search "
            "(search service charges separate).\n"
            "- Your name, income, contact details, and documents are never sent.\n"
            "- Query planning uses your verified skills/interests and selected categories."
        )
        for query in queries:
            st.text(query.text)
            st.caption("Approved domains: " + ", ".join(query.domains))
    disabled = (
        not selected or not model.key_configured
        or (mode == "web_search" and not search.key_configured)
    )
    if not model.key_configured:
        st.warning("Configure LLM_API_KEY to extract candidates. Existing catalog data remains available.")
    if st.button(
        "Find opportunities",
        key="live_find_run",
        type="primary",
        disabled=disabled,
        help=(
            f"Checks up to {pages} {'pages' if refresh_known else 'fresh pages'} "
            f"(Gemini cap ${search.max_cost_usd:.2f}). Profile PII is not sent."
        ),
    ):
        try:
            request = DiscoveryRequest(
                categories=selected, mode=mode, refresh_known=refresh_known,
                limits=DiscoveryLimits(max_pages=pages, max_cost_usd=search.max_cost_usd),
            )
            with st.spinner("Searching, checking sources and staging candidates for review..."):
                result = store.run_live_discovery(request, build_live_coordinator(model, search))
            st.session_state["live_find_last_run"] = result.trace.run.id
            if result.trace.run.status.value == "succeeded":
                st.success(result.trace.run.summary)
            else:
                st.warning(result.trace.run.summary)
                st.info("The run had issues or reached a limit. Inspect its steps in Activity; successful candidates remain available.")
        except ExtractionError as error:
            st.error(str(error))
        except (sqlite3.Error, ValueError):
            st.error("Discovery could not be saved. Your reviewed catalog is unchanged; check configuration and try again.")

    render_import_receipt()
    st.subheader("Candidates awaiting review", anchor=False)
    candidates = store.discovery_candidates()
    st.caption("These candidates are unreviewed. They do not appear in Discover until you explicitly import them.")
    if not candidates:
        st.info("No pending candidates. Run discovery, choose another category, or review previous runs in Activity.")
        return
    by_id = {candidate.id: candidate for candidate in candidates}
    candidate_id = st.session_state.get("live_find_candidate")
    if candidate_id not in by_id:
        candidate_id = candidates[0].id
        st.session_state["live_find_candidate"] = candidate_id
    st.caption(f"{len(candidates)} candidate(s) are ready. Choose any card to review its evidence and import details.")
    for item in candidates:
        extracted = item.preview.extraction.opportunity
        with st.container(border=True):
            st.subheader(extracted.title.value, anchor=False)
            st.caption(f"{CATEGORY_LABELS[item.query_category]} · {item.preview.source.url}")
            st.text(extracted.description.value)
            with st.container(horizontal=True):
                if st.button(
                    "Review candidate", key=f"review_{item.id}",
                    type="primary" if item.id == candidate_id else "secondary",
                ):
                    st.session_state["live_find_candidate"] = item.id
                    st.rerun()
                st.link_button("Open source", item.preview.source.url)
                if st.button("Dismiss", key=f"dismiss_{item.id}"):
                    store.dismiss_discovery_candidate(item.id)
                    st.rerun()
    st.divider()
    st.subheader("Review selected candidate", anchor=False)
    candidate = by_id[candidate_id]
    preview = candidate.preview
    st.text(preview.extraction.opportunity.title.value)
    st.text(preview.extraction.opportunity.description.value)
    st.caption(f"Fetched: {preview.source.retrieved_at.isoformat()}")
    with st.expander("Read fetched source text"):
        st.text(preview.source.text)
    render_import_review(preview, store)
