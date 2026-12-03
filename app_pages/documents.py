"""Review and confirm profile facts found in an uploaded document."""

from datetime import datetime, timezone

import streamlit as st

from opportunity_hunter.domain.models.document import (
    DocumentExtraction,
    DocumentFieldConfirmation,
)
from opportunity_hunter.infrastructure.documents import DocumentExtractionError
from opportunity_hunter.presentation.state import current_store, scenario_time
from opportunity_hunter.presentation.view_models.documents import (
    FIELD_LABELS,
    format_edit_value,
    parse_edit_value,
)

store = current_store()
profile = store.load(as_of=scenario_time()).profile
st.caption("DOCUMENT IMPORT")
st.title("Turn a document into profile facts", anchor=False)
st.caption(
    "Upload a resume, transcript or other relevant document. We extract text, show the exact "
    "supporting quote, and save only the fields you confirm."
)
st.info(
    "The uploaded file is processed in memory and is not stored. Scanned pages use OCR when "
    "Tesseract is installed. Unsupported or unreadable documents are left untouched."
)

uploaded = st.file_uploader(
    "Document (PDF, DOCX, TXT, Markdown or image; up to 10 MB)",
    type=["pdf", "docx", "txt", "md", "png", "jpg", "jpeg", "tif", "tiff"],
    key="document_upload",
    help="Only text and the fields you approve are used. The original upload is not saved.",
)

if uploaded is not None:
    st.caption(f"Selected: {uploaded.name} · {uploaded.size / 1024:.1f} KB")
    if st.button("Extract text and suggest fields", type="primary", key="document_extract"):
        try:
            with st.spinner("Reading the document and checking every proposed value against its source..."):
                document = store.extract_document(
                    file_name=uploaded.name, data=uploaded.getvalue(),
                    media_type=uploaded.type or "",
                )
                extraction = store.propose_document_fields(document)
            st.session_state["document_extraction"] = extraction
        except DocumentExtractionError as error:
            st.session_state.pop("document_extraction", None)
            st.error(str(error))
        else:
            st.success("Document read. Review the supporting quotes before saving anything.")

extraction = st.session_state.get("document_extraction")
if isinstance(extraction, DocumentExtraction):
    st.divider()
    st.subheader("Extracted information to review", anchor=False)
    st.caption(
        f"{extraction.document.file_name} · {len(extraction.document.pages)} page(s) · "
        f"SHA-256 {extraction.document.content_hash[:16]}… · Saved: "
        f"{'OCR used' if extraction.document.ocr_used else 'text layer used'}"
    )
    with st.expander("Read the extracted text"):
        for page in extraction.document.pages:
            st.caption(f"Page {page.page_number}" + (" · OCR" if page.ocr_used else ""))
            st.text(page.text)

    if not extraction.proposals:
        st.warning(
            "No profile fields could be tied to a literal quote. Nothing will be saved. "
            "Edit Profile manually if the document contains facts that matter."
        )
    else:
        st.caption(
            "Each proposal below came from the quoted document text. Check the value and the "
            "quote; edit or uncheck anything that is wrong. Missing fields are never guessed."
        )
        include: dict[str, bool] = {}
        edited: dict[str, str] = {}
        with st.container(border=False):
            for proposal in extraction.proposals:
                key = proposal.field.value
                with st.container(border=True, key=f"document_field_{key}"):
                    st.markdown(f"**{FIELD_LABELS[proposal.field]}**")
                    include[key] = st.checkbox(
                        "Include this field", value=True, key=f"document_include_{key}",
                    )
                    edited[key] = st.text_input(
                        "Value to save", value=format_edit_value(proposal.proposed_value),
                        key=f"document_value_{key}",
                        help="You can correct the value. It is saved only after your confirmation.",
                    )
                    st.caption(f"Supporting text · page {proposal.page_number} · {proposal.method}")
                    st.text(proposal.quote)
            confirmed = st.checkbox(
                "I reviewed these values and confirm they are accurate. "
                "Unconfirmed values will not be saved.",
                key="document_confirm",
            )
            submitted = st.button(
                "Save confirmed fields", type="primary", key="document_save",
            )
        if submitted:
            if not confirmed:
                st.error("Confirm that you reviewed the values before saving.")
            else:
                confirmations: list[DocumentFieldConfirmation] = []
                errors: list[str] = []
                for proposal in extraction.proposals:
                    if not include.get(proposal.field.value):
                        continue
                    try:
                        value = parse_edit_value(
                            proposal.field, edited.get(proposal.field.value, "")
                        )
                        confirmations.append(DocumentFieldConfirmation(
                            field=proposal.field,
                            value=value,
                            quote=proposal.quote,
                            page_number=proposal.page_number,
                        ))
                    except ValueError as error:
                        errors.append(str(error))
                if errors:
                    st.error(" ".join(errors))
                elif not confirmations:
                    st.error("Select at least one field to save.")
                else:
                    try:
                        updated = store.apply_document_fields(
                            expected_version=profile.version,
                            document=extraction.document,
                            confirmations=tuple(confirmations),
                            confirmed=True,
                            as_of=scenario_time(),
                            now=datetime.now(timezone.utc),
                        )
                    except (LookupError, ValueError) as error:
                        st.error(str(error))
                    else:
                        st.session_state.pop("document_extraction", None)
                        st.session_state["editor_loaded"] = False
                        st.session_state["flash"] = (
                            f"Saved document evidence in profile version {updated.version}. "
                            "The uploaded file was not stored."
                        )
                        st.rerun()

    if st.button("Discard this extraction", key="document_discard"):
        st.session_state.pop("document_extraction", None)
        st.rerun()
else:
    st.caption(
        "No document is awaiting review. You can also manage existing facts on the Profile page."
    )
