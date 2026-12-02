"""Review normalized fields before the explicit local import action."""

import sqlite3
from hashlib import sha256

import streamlit as st

from opportunity_hunter.application.ingestion import ImportDecision, ImportReviewError
from opportunity_hunter.domain.models.extraction import LivePreview
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.domain.services.normalization import normalize_extraction
from opportunity_hunter.infrastructure.web_store import WebStore
from opportunity_hunter.presentation.state import focus_discover, scenario_time
from opportunity_hunter.presentation.view_models.catalog import CATEGORY_LABELS, format_datetime, format_value


def review_key(preview: LivePreview) -> str:
    """A new source or extraction must never inherit an earlier confirmation."""
    return sha256(
        (preview.source.id + preview.source.content_hash +
         preview.extraction.opportunity.model_dump_json()).encode("utf-8")
    ).hexdigest()[:16]


def render_import_receipt() -> None:
    """Keep the catalog destination available after the pending queue changes."""
    receipt = st.session_state.get("last_catalog_import")
    if receipt is None:
        return
    if receipt["changed"]:
        st.success(f'Imported into Discover: {receipt["title"]}. Its source evidence and eligibility check are saved.')
    else:
        st.info(f'This reviewed preview is already imported: {receipt["title"]}. No duplicate was created.')
    with st.container(horizontal=True):
        if st.button("Open imported opportunity", key="open_imported_opportunity",
                     type="primary", icon=":material/open_in_new:"):
            focus_discover(view="imported", opportunity_id=receipt["id"])
            st.switch_page("app_pages/discover.py")
        if st.button("View imported opportunities", key="view_imported_opportunities",
                     icon=":material/library_books:"):
            focus_discover(view="imported")
            st.switch_page("app_pages/discover.py")


def render_import_review(preview: LivePreview, store: WebStore) -> None:
    item = preview.extraction.opportunity
    try:
        item.verify_against(preview.source.text)
    except ValueError:
        st.error("This preview has invalid evidence. Fetch a new preview before importing.")
        return
    fields = normalize_extraction(item, preview.source.url)
    suffix = review_key(preview)
    st.divider()
    st.subheader("Review and import", anchor=False)
    st.caption(
        "Import stores the source snapshot and your reviewed category. "
        "Unresolved wording stays visible and cannot establish eligibility or an application cutoff."
    )
    category = st.selectbox(
        "Reviewed category", [kind.value for kind in OpportunityType],
        index=list(OpportunityType).index(item.category),
        format_func=lambda value: CATEGORY_LABELS[OpportunityType(value)],
        key=f"import_category_{suffix}", persist_state="session",
    )
    if fields.criteria:
        st.table(
            [{
                "Source wording": rule.source_excerpt, "Profile field": rule.field.value.replace("_", " "),
                "Rule": rule.operator.value.replace("_", " "),
                "Required value": format_value(rule.expected_value),
            } for rule in fields.criteria],
            alt="Recognized source requirements and the deterministic profile checks used after import",
        )
    elif fields.open_to_all:
        st.info("The extracted source wording explicitly says all applicants may apply.")
    else:
        st.info("No comparable hard rules were recognized. Eligibility will remain uncertain.")
    if fields.unresolved_requirements:
        st.warning("Some requirements could not be converted into rules. Eligibility needs review.")
        for quote in fields.unresolved_requirements:
            st.text(quote)
    deadlines = {deadline.id: deadline for deadline in fields.deadlines}
    supported = list(deadlines) if not fields.unresolved_deadlines else []
    options: list[str | None] = [None, *supported]
    primary = st.selectbox(
        "Deadline for this participation path", options,
        index=1 if len(supported) == 1 else 0,
        format_func=lambda value: (
            f"{deadlines[value].kind.value.replace('_', ' ').capitalize()}: "
            f"{format_datetime(deadlines[value].at)}" if value else "Keep application deadline unknown"
        ),
        key=f"import_primary_{suffix}", disabled=not supported, persist_state="session",
    )
    if fields.unresolved_deadlines:
        st.warning("Some deadline text is incomplete or conflicting. Application status will stay unknown.")
        for quote in fields.unresolved_deadlines:
            st.text(quote)
    if fields.rolling:
        st.info("The source explicitly states that applications are accepted on a rolling basis.")
    st.caption("Catalog checks use the sidebar scenario date. Set it to today when inspecting live listings.")
    confirmed = st.checkbox(
        "I checked the official source, extracted requirements, category and deadline selection.",
        key=f"import_confirm_{suffix}", persist_state="session",
    )
    if st.button(
        "Import into Discover", key=f"import_submit_{suffix}", disabled=not confirmed,
        type="primary", icon=":material/library_add:",
    ):
        try:
            result = store.import_preview(
                preview, ImportDecision(
                    confirmed=confirmed, category=OpportunityType(category), primary_deadline_id=primary,
                ), as_of=scenario_time(),
            )
            st.session_state["last_catalog_import"] = {
                "id": result.opportunity.id, "title": result.opportunity.title, "changed": result.changed,
            }
            focus_discover(view="imported", opportunity_id=result.opportunity.id)
            st.rerun()
        except ImportReviewError as error:
            st.error(str(error))
        except sqlite3.Error:
            st.error("The import could not be saved. Your previous catalog was preserved; try again later.")
