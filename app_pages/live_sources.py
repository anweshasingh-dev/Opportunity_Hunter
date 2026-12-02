"""Explicit, one-page live extraction preview; no calls occur on page load."""

import streamlit as st

from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.infrastructure.config import ConfigurationError, LLMSettings
from opportunity_hunter.infrastructure.live import build_live_service
from opportunity_hunter.infrastructure.public_source import APPROVED_SOURCES
from opportunity_hunter.presentation.view_models.catalog import CATEGORY_LABELS
from opportunity_hunter.presentation.components.import_review import render_import_receipt, render_import_review
from opportunity_hunter.presentation.state import current_store

st.title("Live sources", anchor=False)
st.caption("Extract details from an approved official page and inspect the evidence.")
st.info(
    "Extraction produces a preview. Review its source evidence and normalized fields, "
    "then explicitly import it into Discover. Extraction alone does not change the catalog."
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
st.link_button("Open official page", APPROVED_SOURCES[selected][1], icon=":material/open_in_new:")
st.caption(
    f"Each click fetches one approved page and makes at most one Gemini request. "
    f"The configured model cost ceiling is ${settings.max_cost_per_run:.2f} per request. "
    "No profile information is sent. Ordinary page navigation makes no API calls."
)

if st.button(
    "Fetch and extract", key="live_extract", type="primary",
    icon=":material/travel_explore:", disabled=not settings.key_configured,
):
    try:
        with st.spinner("Fetching the official page, extracting details and checking quotes..."):
            service = build_live_service(settings)
            st.session_state["live_preview"] = service.preview(selected)
        st.success("Extraction completed. All returned evidence quotes occur in the fetched text.")
    except ExtractionError as error:
        st.error(str(error))
        st.caption("Your offline catalog and any previous successful preview are unchanged.")

render_import_receipt()

preview = st.session_state.get("live_preview")
if preview is not None:
    extraction = preview.extraction
    item = extraction.opportunity
    st.divider()
    st.subheader("Last successful preview", anchor=False)
    st.caption("Source quotes are checked mechanically; meaning and completeness still need your review.")
    st.text(item.title.value)
    st.caption(f"Suggested category: {CATEGORY_LABELS[item.category]} (model classification)")
    st.text(item.description.value)
    st.link_button("Verify at the source", preview.source.url, key="live_verify_source")
    st.caption(f"Fetched: {preview.source.retrieved_at.isoformat()}")

    with st.expander("Field evidence"):
        for label, field in [
            ("Title", item.title), ("Provider", item.provider), ("Description", item.description),
        ]:
            st.caption(label)
            if field is None:
                st.text("Not stated in the extracted information.")
            else:
                st.text(field.value)
                st.text(field.quote)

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
