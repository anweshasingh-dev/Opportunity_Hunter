"""Local-only text preparation followed by explicit approval of a Gemini payload."""
from hashlib import sha256
from typing import TypedDict
from opportunity_hunter.domain.models.document import DocumentText
import streamlit as st
from opportunity_hunter.application.privacy import ModelConsent, payload_digest
from opportunity_hunter.infrastructure.document_privacy import sharing_document
from opportunity_hunter.infrastructure.documents import DocumentExtractionError

class _ShareStage(TypedDict):
    upload_key: str
    documents: tuple[DocumentText, ...]

def render_document_sharing(store, uploads):
    previous_error = st.session_state.pop("_document_share_error", None)
    if previous_error:
        st.error(previous_error)
    upload_key = sha256(b"".join(sha256(item.getvalue()).digest() for item in uploads)).hexdigest()
    stage: _ShareStage | None = st.session_state.get("document_share_stage")
    if stage is not None and stage["upload_key"] != upload_key:
        st.session_state.pop("document_share_stage", None)
        stage = None
    st.caption("Prepare a local text preview first. This step does not contact Gemini.")
    if st.button("Prepare text preview", key="document_prepare_share"):
        try:
            documents = tuple(store.extract_document(file_name=item.name, data=item.getvalue(),
                              media_type=item.type or "") for item in uploads)
        except DocumentExtractionError as error:
            st.error(str(error))
            return None
        stage = {"upload_key": upload_key, "documents": documents}
        st.session_state["document_share_stage"] = stage
    if stage is None:
        return None
    redact = st.checkbox("Remove detected emails, phone numbers, links and labelled addresses",
                         value=True, key="document_redact_contacts")
    st.caption("Review the text below and remove any remaining names or private details. "
               "Automatic redaction is best-effort. The preview uses generic filenames.")
    reviewed: list[DocumentText] = []
    for index, document in enumerate(stage["documents"], start=1):
        initial = sharing_document(document, index, redact=redact)
        text = st.text_area(f"Text to share from document {index}", value=initial.full_text,
                            height=200, key=f"document_share_text_{upload_key}_{index}_{redact}")
        if not text.strip():
            st.error("Remove an unwanted upload or keep some text for each selected document.")
            return None
        reviewed.append(sharing_document(document, index, text=text))
    try:
        settings, payload, truncated = store.document_model_preview(tuple(reviewed))
    except ValueError as error:
        st.info(str(error) + " You can still use local processing.")
        return None
    st.caption(f"Provider: {settings.provider} · Model: {settings.model} · Purpose: profile and preference extraction")
    st.markdown("Gemini receives the request below. Data handling depends on your API service tier. "
                "[Read Google's API data terms](https://ai.google.dev/gemini-api/terms).")
    with st.expander("Exact document request sent to Gemini", expanded=True):
        st.code(payload, language="json")
    if truncated:
        st.info("Only the text included in this bounded request will be sent.")
    fingerprint = payload_digest(payload + settings.provider + settings.model + store.profile_id)
    revision = st.session_state.get("_document_consent_revision", 0)
    approved = st.checkbox("I consent to sending this reviewed text to Gemini for this request.",
                           key=f"document_ai_consent_{fingerprint}_{revision}")
    if st.button("Send reviewed text to Gemini", key="document_send_gemini", type="primary",
                 disabled=not approved):
        if approved is not True:
            st.error("Approve sharing before sending.")
            return None
        st.session_state["_document_consent_revision"] = revision + 1
        consent = ModelConsent.grant(profile_id=store.profile_id, provider=settings.provider,
            model=settings.model, purpose="document_profile", payload=payload)
        try:
            with st.spinner("Extracting from your reviewed text..."):
                return store.propose_document_bundle(tuple(reviewed), use_model=True, consent=consent)
        except ValueError as error:
            st.session_state["_document_share_error"] = str(error)
            st.rerun()
    return None
