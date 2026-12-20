"""Generate editable profile facts and preferences from uploaded documents."""

from datetime import datetime, timezone

import streamlit as st
from pydantic import ValidationError

from opportunity_hunter.domain.models.document import (
    DocumentBundleConfirmation,
    DocumentProfileBundle,
    DocumentText,
)
from opportunity_hunter.domain.models.opportunity import CommunicationLoad, OpportunityType
from opportunity_hunter.domain.models.preferences import WorkModePreference
from opportunity_hunter.infrastructure.documents import DocumentExtractionError
from opportunity_hunter.presentation.state import current_store, scenario_time
from opportunity_hunter.presentation.view_models.catalog import CATEGORY_LABELS
from opportunity_hunter.presentation.view_models.documents import (
    FIELD_LABELS,
    format_edit_value,
    parse_edit_value,
)
from opportunity_hunter.presentation.view_models.profile import split_list

WORK_MODE_LABELS = {
    WorkModePreference.REMOTE: "Remote preferred",
    WorkModePreference.ONSITE: "Onsite preferred",
    WorkModePreference.HYBRID: "Hybrid preferred",
    WorkModePreference.NO_PREFERENCE: "No work-mode preference",
    WorkModePreference.UNKNOWN: "Not stated",
}
LOAD_LABELS = {
    CommunicationLoad.LOW: "Lower meeting load",
    CommunicationLoad.MEDIUM: "Medium meeting load",
    CommunicationLoad.HIGH: "High meeting load",
    CommunicationLoad.UNSPECIFIED: "Not stated",
}

store = current_store()
as_of = scenario_time()
workspace = store.load(as_of=as_of)
profile = workspace.profile
saved_prefs = workspace.preferences

st.title("Build profile from documents", anchor=False)
st.caption("Upload a resume, transcript, or notes to generate editable profile facts and preferences.")

with st.expander("How document import works"):
    st.markdown(
        "- Files are read in memory and never stored; only confirmed values and short quotes are saved.\n"
        "- Text-based PDFs, DOCX, TXT, and Markdown work directly. Scanned images require Tesseract OCR.\n"
        "- Local processing is the default. Gemini is optional and requires a separate text preview and sharing approval.\n"
        "- Original files stay in memory. Only confirmed profile values and supporting quotes are saved."
    )

receipt = st.session_state.get("document_saved_receipt")
if receipt:
    with st.container(horizontal=True):
        if st.button("Edit in Profile", key="doc_goto_profile"):
            st.session_state.pop("document_saved_receipt", None)
            st.switch_page("app_pages/profile.py")
        if st.button("Edit in Preferences", key="doc_goto_preferences"):
            st.session_state.pop("document_saved_receipt", None)
            st.switch_page("app_pages/preferences.py")
        if st.button("See matches in Discover", key="doc_goto_discover", type="primary"):
            st.session_state.pop("document_saved_receipt", None)
            st.switch_page("app_pages/discover.py")

uploaded_files = st.file_uploader(
    "Upload resume or documents (PDF, DOCX, TXT, Markdown, or image; up to 10 MB each)",
    type=["pdf", "docx", "txt", "md", "png", "jpg", "jpeg", "tif", "tiff"],
    accept_multiple_files=True,
    key="document_upload",
    help="You can upload one or more files together. Original files are never stored.",
)

processing_mode = st.radio(
    "Processing method", ["Local processing", "Gemini"], key="document_processing_mode",
    help="Local processing keeps text on this server. Gemini requires a separate sharing approval.",
)

def accept_bundle(bundle):
    st.session_state["document_bundle"] = bundle
    for key in list(st.session_state):
        if key.startswith(("doc_profile_", "doc_pref_", "document_include_", "document_value_")):
            st.session_state.pop(key, None)
    st.session_state.pop("document_confirm", None)

if uploaded_files and processing_mode == "Gemini":
    from opportunity_hunter.presentation.components.document_sharing import render_document_sharing
    shared_bundle = render_document_sharing(store, uploaded_files)
    if shared_bundle is not None:
        accept_bundle(shared_bundle)
        st.session_state["flash"] = "Reviewed text processed. Check the supporting quotes before saving."
        st.rerun()

if uploaded_files and processing_mode == "Local processing":
    names = ", ".join(f"{f.name} ({f.size / 1024:.1f} KB)" for f in uploaded_files)
    st.caption(f"Selected: {names}")
    if st.button("Generate profile & preferences", type="primary", key="document_extract"):
        try:
            with st.spinner("Reading documents and generating profile & preferences..."):
                extracted_docs: list[DocumentText] = []
                for item in uploaded_files:
                    extracted_docs.append(
                        store.extract_document(
                            file_name=item.name,
                            data=item.getvalue(),
                            media_type=item.type or "",
                        )
                    )
                bundle = store.propose_document_bundle(tuple(extracted_docs))
            st.session_state["document_bundle"] = bundle
            for key in list(st.session_state):
                if key.startswith(("doc_profile_", "doc_pref_", "document_include_", "document_value_")):
                    st.session_state.pop(key, None)
            st.session_state.pop("document_confirm", None)
        except DocumentExtractionError as error:
            st.session_state.pop("document_bundle", None)
            st.error(str(error))
        else:
            st.success("Document read. Review the supporting quotes before saving anything.")

bundle = st.session_state.get("document_bundle")
if isinstance(bundle, DocumentProfileBundle):
    st.divider()
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader("Review generated profile & preferences", anchor=False)
        is_ai = "gemini" in bundle.engine.lower()
        st.badge(bundle.engine, color="green" if is_ai else "blue")

    if bundle.notes:
        with st.expander("Extraction details & source text"):
            for note in bundle.notes:
                st.markdown(f"- {note}")
            for doc in bundle.documents:
                st.markdown(
                    f"**{doc.file_name}** · {len(doc.pages)} page(s) · "
                    f"{'OCR used' if doc.ocr_used else 'text layer'}"
                )
                for page in doc.pages:
                    st.text(page.text)

    st.markdown("#### 1. Profile overview")
    left, right = st.columns(2)
    with left:
        doc_name = st.text_input(
            "Display name",
            value=bundle.display_name or profile.display_name,
            key="doc_profile_name",
        )
        if bundle.display_name_quote:
            st.caption(f'From document: "{bundle.display_name_quote}"')
    with right:
        doc_goals_text = st.text_input(
            "Opportunity interests",
            value=", ".join(bundle.goals or profile.goals),
            key="doc_profile_goals",
            help="Comma-separated goals such as internships, jobs, research conferences, hackathons.",
        )
        if bundle.goals_quotes:
            st.caption(f'From document: "{bundle.goals_quotes[0]}"')

    st.markdown("#### 2. Extracted profile facts")
    include: dict[str, bool] = {}
    edited: dict[str, str] = {}
    if not bundle.proposals:
        st.warning(
            "No structured profile fields could be tied to a literal quote. "
            "You can still save the overview/preferences below or edit Profile manually."
        )
    else:
        for proposal in bundle.proposals:
            key = proposal.field.value
            with st.container(border=True, key=f"document_field_{key}"):
                col_head, col_toggle = st.columns([3, 1], vertical_alignment="center")
                with col_head:
                    st.markdown(f"**{FIELD_LABELS[proposal.field]}**")
                with col_toggle:
                    include[key] = st.checkbox(
                        "Include", value=True, key=f"document_include_{key}",
                    )
                edited[key] = st.text_input(
                    "Value to save",
                    value=format_edit_value(proposal.proposed_value),
                    key=f"document_value_{key}",
                    help="Edit if needed. Saved only after you confirm below.",
                )
                st.caption(f"{proposal.file_name} · page {proposal.page_number} · {proposal.method}")
                st.text(proposal.quote)

    st.markdown("#### 3. Generated preferences")
    pref_draft = bundle.preferences
    save_prefs = st.checkbox(
        "Also save these preferences (can be edited later on Preferences)",
        value=pref_draft is not None,
        key="doc_pref_include",
    )
    pref_categories = st.multiselect(
        "Category priorities (in order)",
        list(OpportunityType),
        default=list(pref_draft.priority_categories) if pref_draft else (list(saved_prefs.priority_categories) if saved_prefs else []),
        format_func=lambda item: CATEGORY_LABELS[item],
        key="doc_pref_categories",
        disabled=not save_prefs,
    )
    p_left, p_right = st.columns(2)
    with p_left:
        pref_mode = st.selectbox(
            "Work mode",
            list(WorkModePreference),
            index=list(WorkModePreference).index(
                pref_draft.work_mode if pref_draft else (saved_prefs.work_mode if saved_prefs else WorkModePreference.UNKNOWN)
            ),
            format_func=lambda mode: WORK_MODE_LABELS[mode],
            key="doc_pref_mode",
            disabled=not save_prefs,
        )
        pref_min = st.number_input(
            "Minimum hours per week",
            min_value=1,
            max_value=168,
            step=1,
            value=pref_draft.min_hours_per_week if pref_draft else (saved_prefs.min_hours_per_week if saved_prefs else None),
            placeholder="Not stated",
            key="doc_pref_min",
            disabled=not save_prefs,
        )
    with p_right:
        pref_load = st.selectbox(
            "Meeting load",
            [CommunicationLoad.LOW, CommunicationLoad.MEDIUM, CommunicationLoad.HIGH, CommunicationLoad.UNSPECIFIED],
            index=[CommunicationLoad.LOW, CommunicationLoad.MEDIUM, CommunicationLoad.HIGH, CommunicationLoad.UNSPECIFIED].index(
                pref_draft.meeting_load if pref_draft else (saved_prefs.meeting_load if saved_prefs else CommunicationLoad.UNSPECIFIED)
            ),
            format_func=lambda load: LOAD_LABELS[load],
            key="doc_pref_load",
            disabled=not save_prefs,
        )
        pref_max = st.number_input(
            "Maximum hours per week",
            min_value=1,
            max_value=168,
            step=1,
            value=pref_draft.max_hours_per_week if pref_draft else (saved_prefs.max_hours_per_week if saved_prefs else None),
            placeholder="Not stated",
            key="doc_pref_max",
            disabled=not save_prefs,
        )
    pref_notes = st.text_area(
        "Preference notes",
        value=(
            pref_draft.raw_notes
            if pref_draft
            else (saved_prefs.raw_notes if saved_prefs else "Preferences generated from uploaded documents.")
        ),
        height=90,
        key="doc_pref_notes",
        disabled=not save_prefs,
    )
    if pref_draft and pref_draft.evidence_quotes:
        with st.expander("Supporting quotes for preferences"):
            for quote in pref_draft.evidence_quotes:
                st.text(quote)

    confirmed = st.checkbox(
        "I reviewed these values and confirm they are accurate. Unconfirmed values will not be saved.",
        key="document_confirm",
    )
    with st.container(horizontal=True):
        submitted = st.button(
            "Save to Profile & Preferences", type="primary", key="document_save",
        )
        if st.button("Discard extraction", key="document_discard"):
            st.session_state.pop("document_bundle", None)
            st.rerun()

    if submitted:
        if not confirmed:
            st.error("Confirm that you reviewed the values before saving.")
        else:
            confirmations: list[DocumentBundleConfirmation] = []
            errors: list[str] = []
            for proposal in bundle.proposals:
                if not include.get(proposal.field.value):
                    continue
                try:
                    value = parse_edit_value(
                        proposal.field, edited.get(proposal.field.value, "")
                    )
                    confirmations.append(DocumentBundleConfirmation(
                        file_name=proposal.file_name,
                        content_hash=proposal.content_hash,
                        field=proposal.field,
                        value=value,
                        quote=proposal.quote,
                        page_number=proposal.page_number,
                    ))
                except ValueError as error:
                    errors.append(str(error))

            parsed_goals = split_list(doc_goals_text)
            if errors:
                st.error(" ".join(errors))
            elif (
                not confirmations
                and not save_prefs
                and doc_name.strip() == profile.display_name
                and parsed_goals == profile.goals
            ):
                st.error("Select at least one field, overview change, or preference to save.")
            else:
                try:
                    updated_profile, updated_prefs = store.apply_document_bundle_and_preferences(
                        expected_profile_version=profile.version,
                        documents=bundle.documents,
                        confirmations=tuple(confirmations),
                        display_name=doc_name.strip() or profile.display_name,
                        goals=parsed_goals,
                        save_preferences=save_prefs,
                        expected_preferences_version=saved_prefs.version if saved_prefs else 0,
                        raw_notes=pref_notes,
                        priority_categories=tuple(pref_categories),
                        work_mode=pref_mode,
                        min_hours_per_week=int(pref_min) if pref_min is not None else None,
                        max_hours_per_week=int(pref_max) if pref_max is not None else None,
                        meeting_load=pref_load,
                        confirmed=True,
                        as_of=as_of,
                        now=datetime.now(timezone.utc),
                    )
                except (LookupError, ValueError, ValidationError) as error:
                    st.error(str(error))
                else:
                    st.session_state.pop("document_bundle", None)
                    st.session_state["editor_loaded"] = False
                    for pref_key in (
                        "preference_notes",
                        "pref_priority_widget",
                        "pref_mode_widget",
                        "pref_load_widget",
                        "pref_min_widget",
                        "pref_max_widget",
                        "pref_confirm",
                        "preference_draft",
                    ):
                        st.session_state.pop(pref_key, None)
                    st.session_state["document_saved_receipt"] = True
                    prefs_msg = (
                        f" and preferences version {updated_prefs.version}"
                        if updated_prefs is not None
                        else ""
                    )
                    st.session_state["flash"] = (
                        f"Saved document evidence in profile version {updated_profile.version}"
                        f"{prefs_msg}. Uploaded files were not stored."
                    )
                    st.rerun()
