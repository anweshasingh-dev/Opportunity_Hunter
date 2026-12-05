"""Explicit, one-page live extraction preview; no calls occur on page load."""

import streamlit as st

from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.infrastructure.config import ConfigurationError, LLMSettings
from opportunity_hunter.infrastructure.live import build_live_service
from opportunity_hunter.infrastructure.public_source import APPROVED_SOURCES
from opportunity_hunter.presentation.view_models.catalog import CATEGORY_LABELS
from opportunity_hunter.presentation.components.import_review import render_import_receipt, render_import_review
from opportunity_hunter.presentation.state import current_store

st.title("Verify sources", anchor=False)
st.caption("Open an official page, cross-check extracted rules and dates against the source, and add it to Discover.")
with st.expander("How source verification works"):
    st.markdown(
        "- Select a pre-approved official source below or open its link directly to inspect it yourself.\n"
        "- Fetch & extract pulls the page text and checks every title, description, requirement, and deadline against a verbatim quote.\n"
        "- Nothing is added to **Discover** until you review and confirm."
    )

try:
    settings = LLMSettings.from_environment()
except ConfigurationError as error:
    st.error(str(error))
    st.stop()

if settings.key_configured:
    st.badge("Gemini key configured", color="green")
else:
    st.warning("Add your Gemini key to LLM_API_KEY in the local .env file, then refresh.")

selected = st.selectbox(
    "Official page", list(APPROVED_SOURCES),
    format_func=lambda key: APPROVED_SOURCES[key][0], key="live_source_id",
    persist_state="session",
)
with st.container(horizontal=True):
    clicked = st.button(
        "Fetch and extract",
        key="live_extract",
        type="primary",
        disabled=not settings.key_configured,
        help=(
            f"Checks one page and can use up to ${settings.max_cost_per_run:.2f} in Gemini calls. "
            "Your profile is not sent."
        ),
    )
    st.link_button("Open official page", APPROVED_SOURCES[selected][1])

if clicked:
    try:
        with st.spinner("Fetching the official page, extracting details and checking quotes..."):
            service = build_live_service(settings)
            st.session_state["live_preview"] = service.preview(selected)
        st.success("Page checked. Review the details below before adding it.")
    except ExtractionError as error:
        st.error(str(error))
        st.caption("Your offline catalog and any previous successful preview are unchanged.")

render_import_receipt()

preview = st.session_state.get("live_preview")
if preview is not None:
    extraction = preview.extraction
    item = extraction.opportunity
    st.divider()
    st.subheader("Page details to review", anchor=False)
    st.caption("We checked that the quoted text appears on the page. Please check what it means and whether anything is missing.")
    st.text(item.title.value)
    st.caption(f"Suggested category: {CATEGORY_LABELS[item.category]}")
    st.text(item.description.value)
    st.link_button("Verify at the source", preview.source.url, key="live_verify_source")
    st.caption(f"Fetched: {preview.source.retrieved_at.isoformat()}")

    with st.expander("Where these details came from"):
        for label, field in [
            ("Title", item.title), ("Provider", item.provider), ("Description", item.description),
        ]:
            st.caption(label)
            if field is None:
                st.text("Not stated in the extracted information.")
            else:
                st.text(field.value)
                if " ".join(field.quote.split()) != " ".join(field.value.split()):
                    st.caption("Source quote")
                    st.text(field.quote)
                else:
                    st.caption("Quoted verbatim from the page")

    st.subheader("Requirements quoted from the page", anchor=False)
    if item.requirements:
        for quote in item.requirements:
            st.text(quote)
    else:
        st.info("No requirements were extracted. This does not mean everyone is eligible.")

    st.subheader("Deadline text", anchor=False)
    if item.deadlines:
        for quote in item.deadlines:
            st.text(quote)
        st.caption("Dates and timezones have not been normalized or used for availability checks.")
    else:
        st.info("No deadline was extracted. Application status remains unknown.")

    with st.expander("Retrieval and model details"):
        st.text(f"Provider: {extraction.provider}\nModel: {extraction.model}\nPrompt: {extraction.prompt_version}")
        st.text(f"Input tokens: {extraction.input_tokens}\nOutput tokens: {extraction.output_tokens}")
        if extraction.estimated_cost_usd is not None:
            st.caption(f"Estimated model token cost: ${extraction.estimated_cost_usd:.6f}")
        else:
            st.caption("Token usage was not returned; cost is unavailable.")
        st.text(f"Source SHA-256: {preview.source.content_hash}")
        with st.expander("Fetched text used for extraction"):
            st.text(preview.source.text)

    render_import_review(preview, current_store())
