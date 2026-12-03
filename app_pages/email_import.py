"""Review an explicitly supplied email; no mailbox connection is implied."""

from datetime import datetime, timezone

import streamlit as st
from pydantic import ValidationError

from opportunity_hunter.application.email_imports import EmailImportError
from opportunity_hunter.domain.models.email_import import (
    EmailImportDecision,
    EmailOpportunityDraft,
    EmailSource,
)
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.infrastructure.email_import import EmailParseError
from opportunity_hunter.presentation.state import current_store, scenario_time
from opportunity_hunter.presentation.view_models.catalog import CATEGORY_LABELS, format_datetime

store = current_store()
st.caption("EMAIL IMPORT")
st.title("Bring an opportunity from your inbox", anchor=False)
st.caption(
    "Paste an email or upload one .eml file. We quote the exact text, let you correct the "
    "reviewed details, and add the opportunity only after you confirm it."
)
st.warning(
    "Gmail is not connected. This version cannot read your inbox or send email. "
    "Gmail OAuth is documented as a future integration, not a working feature."
)

if "email_source" not in st.session_state:
    st.session_state["email_source"] = None
if "email_draft" not in st.session_state:
    st.session_state["email_draft"] = None


def accept_source(source: EmailSource) -> None:
    st.session_state["email_source"] = source
    st.session_state["email_draft"] = store.propose_email_opportunity(source)


paste_tab, eml_tab = st.tabs(["Paste an email", "Upload .eml"])

with paste_tab:
    st.caption(
        "Use this for a message you can see. Include the subject, sender, received timestamp "
        "with timezone, and the relevant text."
    )
    with st.form("email_paste_form", border=True):
        subject = st.text_input("Subject", key="email_paste_subject")
        sender = st.text_input(
            "From", key="email_paste_sender", placeholder="Example Foundation <grants@example.org>",
        )
        received = st.text_input(
            "Received at", key="email_paste_received",
            placeholder="2026-11-30T10:00:00+05:30",
            help="ISO 8601 timestamp with an explicit offset. Guessing a timezone is not allowed.",
        )
        body = st.text_area("Email text", key="email_paste_body", height=240)
        paste_submitted = st.form_submit_button(
            "Read pasted email", type="primary", key="email_paste_submit",
        )
    if paste_submitted:
        try:
            received_at = datetime.fromisoformat(received.strip())
            source = store.email_source_from_paste(
                subject=subject, sender=sender, received_at=received_at, body=body,
            )
        except ValueError as error:
            st.error(
                "Check the received timestamp and the email text. "
                f"{error}"
            )
        else:
            accept_source(source)
            st.rerun()

with eml_tab:
    st.caption(
        "The file is read in memory and is not stored. Attachments are ignored; only the "
        "readable message text and links are used."
    )
    uploaded = st.file_uploader(
        "One email file (.eml, up to 5 MB)", type=["eml"], key="email_eml_upload",
    )
    if uploaded is not None:
        st.caption(f"Selected: {uploaded.name} · {uploaded.size / 1024:.1f} KB")
        if st.button("Read .eml file", type="primary", key="email_eml_read"):
            try:
                source = store.parse_email_file(
                    uploaded.getvalue(), file_name=uploaded.name,
                )
            except (EmailParseError, ValueError) as error:
                st.error(str(error))
            else:
                accept_source(source)
                st.rerun()

source = st.session_state.get("email_source")
draft = st.session_state.get("email_draft")
if not isinstance(source, EmailSource) or not isinstance(draft, EmailOpportunityDraft):
    st.info(
        "No email is awaiting review. Nothing is imported from your mailbox automatically. "
        "You can also save an official page directly from Live sources."
    )
    with st.expander("Gmail and Google Calendar (future integration)"):
        st.markdown(
            "The planned Gmail version will request read-only Gmail access, import incrementally, "
            "and still require review before saving. The planned Calendar version will create "
            "events only after approval using stable event IDs. See docs/google-oauth.md for the "
            "minimum scopes, Google verification requirements and token-handling rules."
        )
    st.stop()

st.divider()
st.subheader("Email details to review", anchor=False)
st.caption(f"Received: {format_datetime(source.received_at)} · {source.sender}")
st.text(source.subject)
if source.links:
    st.caption("Links found in this email")
    for link in source.links:
        st.code(link, language=None)
with st.expander("Read the supplied email text"):
    st.text(source.body)
with st.expander("Why each proposal is supported"):
    st.caption(
        "Every proposed field points to literal text above. Reviewing the quotes does not prove "
        "that the email is complete or that the linked page is official."
    )
    for evidence in draft.evidence:
        st.caption(evidence.field.replace("_", " ").capitalize())
        st.text(evidence.quote)

suffix = source.content_hash[:8]
with st.container(border=True):
    st.subheader("Confirm the opportunity details", anchor=False)
    title = st.text_input("Title", value=draft.title, key=f"email_title_{suffix}")
    provider = st.text_input("Provider", value=draft.provider, key=f"email_provider_{suffix}")
    category = st.selectbox(
        "Category",
        list(OpportunityType),
        index=list(OpportunityType).index(draft.category) if draft.category else None,
        format_func=lambda item: CATEGORY_LABELS[item],
        key=f"email_category_{suffix}",
        placeholder="Choose a category after reading the email",
    )
    description = st.text_area(
        "Description", value=draft.description, key=f"email_description_{suffix}", height=140,
    )
    source_url = st.text_input(
        "Official link", value=draft.source_url or "", key=f"email_url_{suffix}",
        help=(
            "The link is the duplicate-prevention identity. Use the application or programme "
            "page, not an unsubscribe or tracking link."
        ),
    )
    if draft.deadline_quote is not None:
        include_deadline = st.checkbox(
            "Use this deadline wording", value=True, key=f"email_include_deadline_{suffix}",
        )
        st.caption("Deadline text found in the email")
        st.text(draft.deadline_quote)
        st.caption(
            "A calendar date is created only when the wording includes an explicit date, time "
            "and timezone. Otherwise availability remains Unknown."
        )
    else:
        include_deadline = False
        st.info(
            "No deadline wording was found. The listing keeps application availability Unknown "
            "instead of guessing a date."
        )
    selected_requirements: list[str] = []
    if draft.requirement_quotes:
        st.caption("Requirement text found in the email")
        for index, quote in enumerate(draft.requirement_quotes):
            if st.checkbox(
                quote, value=True, key=f"email_requirement_{suffix}_{index}",
            ):
                selected_requirements.append(quote)
    else:
        st.info(
            "No requirement wording was found. Eligibility remains Unknown; this does not mean "
            "everyone is eligible."
        )
    confirmed = st.checkbox(
        "I reviewed this email and confirm these details. Only this reviewed content will be saved.",
        key=f"email_confirm_{suffix}",
    )
    submitted = st.button(
        "Import reviewed email", type="primary", key=f"email_import_{suffix}",
    )

if submitted:
    if category is None:
        st.error("Choose a category after reading the email.")
    elif not confirmed:
        st.error("Confirm that you reviewed the email before importing it.")
    else:
        try:
            decision = EmailImportDecision(
                confirmed=True,
                title=title,
                provider=provider,
                category=category,
                description=description,
                source_url=source_url,
                deadline_quote=draft.deadline_quote if include_deadline else None,
                requirement_quotes=tuple(selected_requirements),
            )
            result = store.import_email(
                source, decision, as_of=scenario_time(), now=datetime.now(timezone.utc),
            )
        except (EmailImportError, ValidationError, ValueError) as error:
            st.error(str(error))
        else:
            st.session_state["email_source"] = None
            st.session_state["email_draft"] = None
            if result.created:
                message = "Reviewed email imported into Discover."
            elif result.changed:
                message = "Newer email content updated the existing listing in Discover."
            else:
                message = "This reviewed email was already imported; no duplicate was created."
            st.session_state["flash"] = message
            st.rerun()

if st.button("Discard this email", key="email_discard"):
    st.session_state["email_source"] = None
    st.session_state["email_draft"] = None
    st.rerun()
