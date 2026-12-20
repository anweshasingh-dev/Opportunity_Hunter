"""Review an explicitly supplied email; no mailbox connection is implied."""

from datetime import date, datetime, time, timedelta, timezone

import streamlit as st
from opportunity_hunter.presentation.state import format_datetime
from pydantic import ValidationError

from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.infrastructure.source_registry import source_allowed, canonical_source_url
from opportunity_hunter.application.email_imports import EmailImportError
from opportunity_hunter.domain.models.email_import import (
    EmailImportDecision,
    EmailOpportunityDraft,
    EmailSource,
)
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.infrastructure.email_import import EmailParseError
from opportunity_hunter.presentation.state import current_store, focus_discover, scenario_time
from opportunity_hunter.presentation.view_models.catalog import CATEGORY_LABELS

store = current_store()
st.title("Import from email", anchor=False)
st.caption("Paste an email or upload an .eml file, review the extracted quotes, and add it to Discover.")
with st.expander("About email import & Gmail status"):
    st.markdown(
        "- **Local only:** Gmail is not connected; nothing reads your inbox or sends email.\n"
        "- Email text remains a review candidate until an approved official page is fetched and you confirm.\n"
        "- See `docs/google-oauth.md` for the planned read-only Gmail & Calendar integration."
    )

if "email_source" not in st.session_state:
    st.session_state["email_source"] = None
if "email_draft" not in st.session_state:
    st.session_state["email_draft"] = None


def accept_source(source: EmailSource) -> None:
    st.session_state["email_source"] = source
    st.session_state["email_draft"] = store.propose_email_opportunity(source)


paste_tab, eml_tab = st.tabs(["Paste an email", "Upload .eml"])

TIMEZONE_OFFSETS: dict[str, timedelta] = {
    "IST (+05:30)": timedelta(hours=5, minutes=30),
    "UTC (+00:00)": timedelta(0),
    "EST (-05:00)": timedelta(hours=-5),
    "EDT (-04:00)": timedelta(hours=-4),
    "PST (-08:00)": timedelta(hours=-8),
    "PDT (-07:00)": timedelta(hours=-7),
    "GMT (+00:00)": timedelta(0),
    "CET (+01:00)": timedelta(hours=1),
    "CEST (+02:00)": timedelta(hours=2),
    "GST (+04:00)": timedelta(hours=4),
    "SGT (+08:00)": timedelta(hours=8),
    "JST (+09:00)": timedelta(hours=9),
}

with paste_tab:
    st.caption(
        "Paste the subject, sender, received date/time, and message body below."
    )
    with st.form("email_paste_form", border=True):
        subject = st.text_input("Subject", key="email_paste_subject")
        sender = st.text_input(
            "From", key="email_paste_sender", placeholder="Example Foundation <grants@example.org>",
        )
        d_col, t_col, tz_col = st.columns([2, 2, 2])
        with d_col:
            received_date = st.date_input(
                "Received date",
                value=st.session_state.get("scenario_date") or date.today(),
                key="email_paste_date",
            )
        with t_col:
            received_time = st.time_input(
                "Received time",
                value=time(10, 0),
                step=300,
                key="email_paste_time",
            )
        with tz_col:
            received_tz = st.selectbox(
                "Timezone",
                list(TIMEZONE_OFFSETS),
                index=0,
                key="email_paste_tz",
                help="Explicit timezone shown on the email. Timezone is never guessed silently.",
            )
        body = st.text_area("Email text", key="email_paste_body", height=240)
        paste_submitted = st.form_submit_button(
            "Read pasted email", type="primary", key="email_paste_submit",
        )
    if paste_submitted:
        try:
            if not isinstance(received_date, date) or not isinstance(received_time, time):
                raise ValueError("Choose both a valid received date and time.")
            offset = timezone(TIMEZONE_OFFSETS[received_tz])
            received_at = datetime.combine(received_date, received_time, tzinfo=offset)
            source = store.email_source_from_paste(
                subject=subject, sender=sender, received_at=received_at, body=body,
            )
        except ValueError as error:
            st.error(
                "Check the received date, time, and email text. "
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
        "No email is awaiting review. Paste an email or upload a .eml file above, or cross-check an "
        "official page from **Verify sources**."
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
    verification_key = f"email_verified_{suffix}"
    verified_source = st.session_state.get(verification_key)
    if verified_source is not None and (
        not source_allowed(source_url) or verified_source.url != canonical_source_url(source_url)
    ):
        verified_source = None
        st.session_state.pop(verification_key, None)
    if st.button(
        "Fetch official source for review", key=f"email_verify_{suffix}",
        disabled=not source_allowed(source_url),
    ):
        try:
            checked = store.verify_email_source(source, source_url)
        except (EmailImportError, ExtractionError, ValueError) as error:
            st.error(str(error))
        else:
            st.session_state[verification_key] = checked
            st.session_state.pop(f"email_confirm_{suffix}", None)
            st.rerun()
    if not source_allowed(source_url):
        st.info("This link is outside the approved source scopes. Keep it as a lead; it cannot enter Discover.")
    if verified_source is not None:
        st.caption(f"Official page retrieved: {format_datetime(verified_source.retrieved_at)}")
        with st.expander("Read the checked official page"):
            st.text(verified_source.text)
    confirmed = st.checkbox(
        "I checked the official page, resolved conflicting claims and reviewed its full requirements.",
        key=f"email_confirm_{suffix}",
    )
    submitted = st.button(
        "Import verified opportunity", type="primary", key=f"email_import_{suffix}",
        disabled=verified_source is None,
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
                source_url=verified_source.url if verified_source is not None else source_url,
                deadline_quote=draft.deadline_quote if include_deadline else None,
                requirement_quotes=tuple(selected_requirements),
            )
            result = store.import_email(
                source, decision, as_of=scenario_time(), now=datetime.now(timezone.utc),
                verified_source=verified_source,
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
            focus_discover(view="imported", opportunity_id=result.opportunity_id)
            st.rerun()

if st.button("Discard this email", key="email_discard"):
    st.session_state["email_source"] = None
    st.session_state["email_draft"] = None
    st.rerun()
