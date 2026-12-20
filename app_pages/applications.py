"""Application readiness workspace with a persisted evidence checklist."""

from datetime import datetime, timedelta, timezone
from typing import Literal

import streamlit as st

from opportunity_hunter.application.calendar_files import CalendarFileError
from opportunity_hunter.application.drafting import DraftingError, display_fact_value
from opportunity_hunter.application.reminders import ReminderError
from opportunity_hunter.domain.models.application import ChecklistItem, ChecklistItemState
from opportunity_hunter.domain.models.draft import DraftStatus
from opportunity_hunter.domain.models.reminder import ReminderStatus
from opportunity_hunter.domain.models.profile import ProfileField, VerificationState
from opportunity_hunter.presentation.animation import render_open_mail_animation
from opportunity_hunter.presentation.state import current_store, scenario_time
from opportunity_hunter.presentation.state import format_datetime


STATE_LABELS = {
    ChecklistItemState.MISSING: "Needs work",
    ChecklistItemState.READY: "Ready",
    ChecklistItemState.COMPLETED: "Done",
}


def state_color(state: ChecklistItemState) -> Literal["orange", "blue", "green"]:
    if state == ChecklistItemState.MISSING:
        return "orange"
    return "blue" if state == ChecklistItemState.READY else "green"

store = current_store()
applications = store.applications()
catalog = store.load(as_of=scenario_time())
opportunities = {item.opportunity.id: item.opportunity for item in catalog.matches}

st.caption("APPLICATION WORKSPACE")
st.title("Plan your application", anchor=False)
st.caption("See what you need, check off tasks, and write a draft.")

if not applications:
    with st.container(key="retro_hero"):
        left, right = st.columns([3, 1], vertical_alignment="center")
        left.info("No applications have been started. Begin with an opportunity from your Saved page.")
        with right:
            render_open_mail_animation()
    if st.button(
        "Open saved opportunities", type="primary",
        key="applications_open_saved",
    ):
        st.switch_page("app_pages/saved.py")
    st.stop()

application_ids = tuple(item.id for item in applications)
applications_by_id = {item.id: item for item in applications}
requested = st.session_state.get("selected_application")
if len(application_ids) == 1:
    selected_id = application_ids[0]
else:
    if requested in application_ids and st.session_state.get("application_selector") != requested:
        st.session_state["application_selector"] = requested
    elif st.session_state.get("application_selector") not in application_ids:
        st.session_state["application_selector"] = application_ids[0]

    selected_id = st.selectbox(
        "Switch application",
        application_ids,
        format_func=lambda workspace_id: (
            opportunities[applications_by_id[workspace_id].opportunity_id].title
            + " · "
            + str(applications_by_id[workspace_id].count(ChecklistItemState.COMPLETED))
            + "/"
            + str(len(applications_by_id[workspace_id].checklist))
            + " done"
        ),
        key="application_selector",
        help="Choose the application workspace you want to update.",
    )
st.session_state["selected_application"] = selected_id
workspace = applications_by_id[selected_id]
opportunity = opportunities[workspace.opportunity_id]
profile = catalog.profile
as_of = scenario_time()


def fact_is_ready(field: ProfileField) -> bool:
    fact = profile.fact_for(field)
    return bool(
        fact
        and fact.verification == VerificationState.VERIFIED
        and fact.verified_at is not None
        and fact.verified_at <= as_of
    )

total_items = len(workspace.checklist)
completed_count = workspace.count(ChecklistItemState.COMPLETED)
deadline = opportunity.primary_deadline
with st.container(border=True, key="retro_card_application_summary"):
    st.header(opportunity.title, anchor=False)
    st.caption(
        f"{opportunity.provider} · Started {format_datetime(workspace.created_at)}"
    )
    with st.container(horizontal=True):
        st.badge(
            f"{workspace.count(ChecklistItemState.MISSING)} needs work",
            color="orange",
        )
        st.badge(
            f"{workspace.count(ChecklistItemState.READY)} ready",
            color="blue",
        )
        st.badge(f"{completed_count} done", color="green")
    st.progress(
        completed_count / total_items,
        text=f"{completed_count} of {total_items} checklist items completed",
    )
    if deadline is not None:
        st.caption(f"Application deadline: {format_datetime(deadline.at)}")
    if opportunity.is_synthetic:
        st.caption("This is an example opportunity, not a real listing.")
    else:
        st.link_button("Open official source", opportunity.source.url)

missing_profile_fields = tuple(
    field for field in workspace.missing_profile_fields if not fact_is_ready(field)
)
if missing_profile_fields:
    st.warning(
        "Add or confirm these profile details before you continue: "
        + ", ".join(field.value.replace("_", " ") for field in missing_profile_fields)
        + "."
    )
    if st.button("Update profile", key="application_update_profile"):
        st.switch_page("app_pages/profile.py")

def render_checklist_item(
    item: ChecklistItem,
    *,
    show_evidence_inline: bool = False,
) -> ChecklistItemState:
    locked = (
        item.missing_profile_field is not None
        and not fact_is_ready(item.missing_profile_field)
    )
    with st.container(border=True, key=f"checklist_item_{item.id}"):
        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge(STATE_LABELS[item.state], color=state_color(item.state))
            st.markdown(f"**{item.label}**")
        st.markdown(item.description)
        if item.due_at is not None:
            st.caption(f"Due: {format_datetime(item.due_at)}")
        if item.source_excerpt:
            if show_evidence_inline:
                st.caption("What the listing says")
                st.text(item.source_excerpt)
            else:
                with st.expander("What the listing says", icon=":material/description:"):
                    st.text(item.source_excerpt)
        state_key = f"checklist_state_{item.id}"
        snapshot_key = f"checklist_snapshot_{item.id}"
        if st.session_state.get(snapshot_key) != workspace.snapshot_id or state_key not in st.session_state:
            st.session_state[state_key] = item.state
            st.session_state[snapshot_key] = workspace.snapshot_id
        value = st.segmented_control(
            f"Progress for {item.label}",
            tuple(ChecklistItemState),
            default=None,
            format_func=lambda state: STATE_LABELS[state],
            key=f"checklist_state_{item.id}",
            disabled=locked,
            label_visibility="collapsed",
            required=True,
            width="stretch",
        )
        if locked:
            st.warning(
                "Update and verify "
                + item.missing_profile_field.value.replace("_", " ")
                + " in Profile before this task can advance.",
                icon=":material/lock:",
            )
        elif item.missing_profile_field is not None:
            st.caption("Your profile has this detail. Choose its progress above.")
    return value or item.state


st.subheader("Application checklist", anchor=False)
open_items = tuple(
    item for item in workspace.checklist if item.state != ChecklistItemState.COMPLETED
)
completed_items = tuple(
    item for item in workspace.checklist if item.state == ChecklistItemState.COMPLETED
)
if open_items:
    st.caption(
        f"{len(open_items)} task{'s' if len(open_items) != 1 else ''} left. "
        "Update the progress below; nothing is submitted to the provider."
    )
else:
    st.success(
        "Checklist complete. Review your deadline and draft before applying on the provider's site.",
        icon=":material/task_alt:",
    )
selected_states: dict[str, ChecklistItemState] = {}
with st.form(f"application_checklist_{workspace.id}", border=False):
    for item in open_items:
        selected_states[item.id] = render_checklist_item(item)
    if completed_items:
        with st.expander(
            f"Completed tasks ({len(completed_items)})",
            icon=":material/check_circle:",
        ):
            for item in completed_items:
                selected_states[item.id] = render_checklist_item(
                    item,
                    show_evidence_inline=True,
                )
    submitted = st.form_submit_button(
        "Save progress",
        type="primary",
        icon=":material/save:",
        key="application_save_checklist",
        width="stretch",
    )

if submitted:
    try:
        store.update_application_checklist(workspace.id, selected_states, as_of=as_of)
    except (LookupError, ValueError) as error:
        st.error(str(error))
    else:
        st.session_state["flash"] = "Checklist progress saved."
        st.rerun()

st.subheader("Deadline & reminders", anchor=False)
st.caption(
    "Save the deadline to your calendar, then prepare and approve a reminder when you are ready."
)
from opportunity_hunter.presentation.components.worker_status import render_worker_status
render_worker_status(store, now=datetime.now(timezone.utc))
if deadline is None:
    st.info(
        "This listing has no reviewed fixed deadline. Rolling or unknown availability cannot "
        "produce a calendar event or reminder proposal.",
        icon=":material/event_busy:",
    )
else:
    now = datetime.now(timezone.utc)
    remaining_seconds = (deadline.at - now).total_seconds()
    deadline_color: Literal["red", "orange", "blue"]
    if remaining_seconds <= 0:
        deadline_status = "Deadline passed"
        deadline_color = "red"
    elif remaining_seconds < 86_400:
        deadline_status = "Due within 24 hours"
        deadline_color = "orange"
    else:
        days_left = max(1, int((remaining_seconds + 86_399) // 86_400))
        deadline_status = f"{days_left} days left"
        deadline_color = "blue"

    n8n_ready, n8n_message = store.n8n_webhook_status()
    setup_columns = st.columns(2, gap="large")
    with setup_columns[0]:
        with st.container(
            border=True,
            key=f"application_calendar_card_{workspace.id}",
        ):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.badge(deadline_status, color=deadline_color)
                st.markdown("#### Add to calendar")
            st.markdown(f"**{format_datetime(deadline.at)}**")
            st.caption(
                "Download a standard calendar file. No event is created automatically."
            )
            try:
                calendar = store.calendar_file(opportunity.id)
            except (CalendarFileError, LookupError) as error:
                st.info(str(error))
            else:
                st.download_button(
                    "Download calendar file",
                    data=calendar.content,
                    file_name=calendar.file_name,
                    mime="text/calendar",
                    key=f"application_calendar_{workspace.id}",
                    icon=":material/calendar_add_on:",
                    width="stretch",
                    help=(
                        "Downloads an .ics file for Google Calendar, Outlook, or "
                        "Apple Calendar."
                    ),
                )
                with st.expander("Calendar details", icon=":material/info:"):
                    st.caption(f"Stable event ID: {calendar.event_uid}")
                    st.caption(
                        "Downloading the file does not add or update an event automatically."
                    )

    with setup_columns[1]:
        with st.container(
            border=True,
            key=f"application_reminder_setup_{workspace.id}",
        ):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.badge(
                    "Email available" if n8n_ready else "Local approval only",
                    color="green" if n8n_ready else "gray",
                )
                st.markdown("#### Plan a reminder")
            st.caption(
                "Each day means 24 elapsed hours. You will review the exact message and time before approval."
            )
            lead_days = st.segmented_control(
                "Remind me before the deadline",
                (1, 3, 7, 14),
                default=3,
                format_func=lambda days: f"{days}d",
                key=f"application_reminder_lead_{workspace.id}",
                help=(
                    "If the deadline is already inside this window, the reminder becomes "
                    "due now. Nothing is emailed until you explicitly approve delivery."
                ),
                width="stretch",
                required=True,
            )
            if st.button(
                "Prepare reminder for review",
                key=f"application_propose_{workspace.id}",
                icon=":material/notifications_active:",
                width="stretch",
                help=(
                    "Creates a local proposal from this checklist and the reviewed "
                    "deadline. It does not send anything."
                ),
            ):
                try:
                    store.propose_reminder(
                        workspace.id,
                        deadline.id,
                        now=now,
                        lead_time=timedelta(days=lead_days or 3),
                    )
                except (ReminderError, LookupError, ValueError) as error:
                    st.error(str(error))
                else:
                    st.session_state["flash"] = (
                        "Reminder proposal prepared. Review the exact message before "
                        "approving it."
                    )
                    st.rerun()
            with st.expander(
                "How email delivery works",
                icon=":material/outgoing_mail:",
            ):
                st.caption(n8n_message)
                st.caption(
                    "Automatic delivery also requires the reminder worker to be scheduled "
                    "and enabled outside Streamlit. The app does not run a background worker."
                )

    proposals = store.reminder_proposals(workspace.id, now=now)
    st.markdown("#### Reminder proposals")
    if not proposals:
        with st.container(border=True, key=f"reminder_empty_{workspace.id}"):
            st.caption(
                ":material/notifications_none: No reminder has been prepared yet. "
                "Choose a lead time above to create one for review."
            )
    for proposal in proposals:
        with st.container(border=True, key=f"reminder_card_{proposal.id}"):
            title_column, status_column = st.columns(
                [4, 1], vertical_alignment="center",
            )
            with title_column:
                st.markdown(f"#### {proposal.subject}")
                if proposal.remind_at is not None:
                    reminder_time = format_datetime(proposal.remind_at)
                    st.caption(
                        ":material/schedule: "
                        + (
                            "Due now · originally "
                            if proposal.remind_at <= now
                            else "Planned for "
                        )
                        + reminder_time
                    )
            with status_column:
                st.badge(
                    {
                        ReminderStatus.PROPOSED: "Needs review",
                        ReminderStatus.APPROVED: "Approved",
                        ReminderStatus.DENIED: "Denied",
                        ReminderStatus.EXPIRED: "Expired",
                    }[proposal.status],
                    color={
                        ReminderStatus.PROPOSED: "orange",
                        ReminderStatus.APPROVED: "green",
                        ReminderStatus.DENIED: "gray",
                        ReminderStatus.EXPIRED: "red",
                    }[proposal.status],
                )
            st.caption("Message preview")
            st.text(proposal.message)
            if proposal.delivery_claimed:
                st.warning(
                    "Delivery has been claimed. Its outcome is not yet confirmed. "
                    "If the worker stopped, check the n8n execution before recovering this claim."
                )
                reviewed_claim = st.checkbox(
                    "I stopped the sender and confirmed n8n did not accept this exact payload.",
                    key=f"reminder_recover_confirm_{proposal.id}",
                )
                if st.button(
                    "Release interrupted delivery claim", key=f"reminder_recover_{proposal.id}",
                    disabled=not reviewed_claim,
                ):
                    try:
                        store.recover_reminder_claim(
                            proposal.id, now=now, reviewed_not_accepted=reviewed_claim,
                        )
                    except (ReminderError, ValueError) as error:
                        st.error(str(error))
                    else:
                        st.session_state["flash"] = "Interrupted claim released. No message was sent."
                        st.rerun()
            if proposal.delivered_at is not None:
                st.success(
                    f"Accepted by n8n at {format_datetime(proposal.delivered_at)}. Email/calendar delivery is not confirmed.",
                    icon=":material/mark_email_read:",
                )
            elif proposal.delivery_error:
                st.error(
                    f"Last delivery attempt failed: {proposal.delivery_error}",
                    icon=":material/error:",
                )
                if n8n_ready and proposal.status == ReminderStatus.APPROVED and proposal.delivery_attempts < 2:
                    if st.button(
                        "Retry delivery once",
                        key=f"reminder_retry_{proposal.id}",
                        icon=":material/refresh:",
                        help=(
                            "A manual retry sends the same approved payload. There are no "
                            "automatic retries."
                        ),
                    ):
                        try:
                            result = store.retry_reminder_delivery(proposal.id, now=now)
                        except (ReminderError, ValueError) as error:
                            st.error(str(error))
                        else:
                            st.session_state["flash"] = (
                                "Reminder accepted by n8n after the retry; downstream delivery is unconfirmed."
                                if result.delivery_error is None else
                                "Delivery still failed; the reminder remains approved locally."
                            )
                            st.rerun()
            if proposal.status == ReminderStatus.PROPOSED:
                st.markdown("**Approval & delivery**")
                automatic_delivery = st.checkbox(
                    "Automatically email this exact message at the reminder time",
                    value=False, disabled=not n8n_ready,
                    key=f"reminder_send_{proposal.id}",
                    help=(
                        "The scheduled worker makes one signed webhook request when the time "
                        "arrives. It never retries automatically."
                    ),
                )
                if not n8n_ready:
                    st.caption(
                        ":material/lock: Email delivery is not configured. You can still "
                        "approve the reminder locally."
                    )
                with st.container(horizontal=True):
                    approve = st.button(
                        "Approve reminder", type="primary",
                        icon=":material/check:",
                        key=f"reminder_approve_{proposal.id}",
                    )
                    deny = st.button(
                        "Deny", icon=":material/close:",
                        key=f"reminder_deny_{proposal.id}",
                    )
                if approve:
                    try:
                        approved = store.approve_reminder(
                            proposal.id,
                            now=now,
                            automatic_delivery=automatic_delivery,
                        )
                    except (ReminderError, ValueError) as error:
                        st.error(str(error))
                    else:
                        if approved.automatic_delivery:
                            st.session_state["flash"] = (
                                "Reminder approved and scheduled for automatic email delivery."
                            )
                        else:
                            st.session_state["flash"] = (
                                "Reminder approved locally. Nothing was sent externally."
                            )
                        st.rerun()
                if deny:
                    try:
                        store.deny_reminder(proposal.id, now=now)
                    except (ReminderError, ValueError) as error:
                        st.error(str(error))
                    else:
                        st.session_state["flash"] = "Reminder denied. Nothing will be sent."
                        st.rerun()
            elif proposal.status == ReminderStatus.APPROVED:
                if proposal.automatic_delivery and proposal.remind_at is not None:
                    st.info(
                        f"Automatic email armed for {format_datetime(proposal.remind_at)}. "
                        "The reminder worker will make one delivery attempt.",
                        icon=":material/schedule_send:",
                    )
                elif proposal.delivered_at is not None:
                    st.caption("The signed webhook accepted this payload.")
                elif proposal.delivery_error:
                    st.caption("Automatic retry is off; use the manual retry above.")
                else:
                    st.caption("Approved locally. External delivery is a separate explicit action.")
                    if n8n_ready and st.button(
                        "Send now",
                        key=f"reminder_send_now_{proposal.id}",
                        icon=":material/send:",
                        help="Makes one signed delivery attempt now.",
                    ):
                        try:
                            result = store.retry_reminder_delivery(proposal.id, now=now)
                        except (ReminderError, ValueError) as error:
                            st.error(str(error))
                        else:
                            st.session_state["flash"] = (
                                "Reminder accepted by n8n; downstream delivery is unconfirmed."
                                if result.delivery_error is None else
                                "Delivery failed; the approval was kept for manual recovery."
                            )
                            st.rerun()
            elif proposal.status == ReminderStatus.DENIED:
                st.caption("Denied. No message will be sent.")
            else:
                st.caption(proposal.invalidation_reason or "Expired. The deadline passed before delivery.")

            with st.expander("Technical details", icon=":material/fingerprint:"):
                st.caption(f"Deadline: {format_datetime(proposal.deadline_at)}")
                st.caption(f"Payload SHA-256: {proposal.payload_hash}")
                st.caption(f"Idempotency key: {proposal.idempotency_key}")

st.subheader("Write your application draft", anchor=False)
st.caption(
    "Build each section from confirmed profile facts, refine the wording, then approve the version you checked."
)
drafts = store.application_drafts(workspace.id)
latest_draft = drafts[0] if drafts else None

if latest_draft is None:
    draft_consent = None
    with st.container(border=True, key="application_draft_empty"):
        st.markdown("#### Start from what you already know")
        st.caption(
            "We will turn the listing requirements and your confirmed profile details into "
            "an editable first version. Nothing is submitted to the provider."
        )
        create_columns = st.columns(2, gap="medium")
        with create_columns[0]:
            create_local = st.button(
                "Create my first draft",
                type="primary",
                icon=":material/edit_note:",
                key="application_create_draft",
                width="stretch",
            )
            st.caption("Fast, private, and based only on your confirmed facts.")
        with create_columns[1]:
            from opportunity_hunter.application.privacy import ModelConsent, payload_digest
            from opportunity_hunter.infrastructure.config import LLMSettings
            draft_settings, draft_payload, draft_approved = LLMSettings(), "", False
            draft_revision = st.session_state.get("_draft_consent_revision", 0)
            try:
                draft_settings, draft_payload = store.draft_model_preview(workspace.id, as_of=as_of)
            except ValueError:
                st.info("AI settings are unavailable. You can still create a local draft.")
            else:
                with st.expander("Review profile facts shared with Gemini"):
                    st.caption(f"Provider: {draft_settings.provider} · Model: {draft_settings.model}")
                    st.code(draft_payload, language="json")
                    st.markdown("[Google API data terms](https://ai.google.dev/gemini-api/terms)")
                draft_approved = st.checkbox(
                    "I consent to sharing these facts with Gemini to choose draft citations.",
                    key="draft_ai_consent_" + payload_digest(
                        draft_payload + draft_settings.model + draft_settings.provider + str(draft_revision)),
                )
            create_model = st.button(
                "Get AI help choosing facts",
                icon=":material/auto_awesome:",
                key="application_create_model_draft",
                disabled=not draft_approved or not draft_settings.key_configured,
                width="stretch",
                help=(
                    "Gemini suggests which confirmed profile details to include. "
                    "You can review and edit the draft afterward."
                ),
            )
            st.caption("Uses AI to select relevant facts; you still review every claim.")
    if create_local or create_model:
        if create_model and draft_approved is True:
            st.session_state["_draft_consent_revision"] = draft_revision + 1
            draft_consent = ModelConsent.grant(profile_id=store.profile_id, provider=draft_settings.provider,
                model=draft_settings.model, purpose="application_draft", payload=draft_payload)
        try:
            store.generate_application_draft(
                workspace.id, as_of=as_of, use_model=create_model, consent=draft_consent,
            )
        except (LookupError, ValueError, DraftingError) as error:
            st.error(str(error))
        else:
            st.session_state["flash"] = "Application draft created."
            st.rerun()
else:
    verified_facts = store.draft_facts(workspace.id, as_of=as_of)
    facts_by_id = {fact.id: fact for fact in verified_facts}
    requirements_by_id = {item.id: item for item in workspace.checklist}
    supported_sections = sum(section.supported for section in latest_draft.sections)
    total_sections = len(latest_draft.sections)
    selected_facts: dict[str, tuple[str, ...]] = {}
    edited_text: dict[str, str] = {}

    with st.container(border=True, key="application_draft_workspace"):
        heading_column, status_column = st.columns(
            [3, 2], vertical_alignment="center",
        )
        with heading_column:
            st.markdown(f"#### Draft version {latest_draft.revision}")
            st.caption(
                f"Updated {format_datetime(latest_draft.created_at)} · "
                f"Profile version {latest_draft.profile_version}"
            )
        with status_column:
            with st.container(horizontal=True, horizontal_alignment="right"):
                st.badge(
                    "Approved"
                    if latest_draft.status == DraftStatus.APPROVED
                    else "Review needed",
                    color=(
                        "green"
                        if latest_draft.status == DraftStatus.APPROVED
                        else "orange"
                    ),
                )
                st.badge(
                    f"{supported_sections}/{total_sections} supported",
                    color="green" if supported_sections == total_sections else "orange",
                )
        st.progress(
            supported_sections / total_sections if total_sections else 0.0,
            text=(
                f"{supported_sections} of {total_sections} sections are backed by "
                "confirmed profile details"
            ),
        )
        if latest_draft.note and "fallback" in latest_draft.note.lower():
            st.info(
                "AI help was unavailable, so this version was created from your "
                "confirmed profile details."
            )
        if latest_draft.profile_version != profile.version:
            st.warning(
                "Your profile has changed. Save a new draft version before approving it.",
                icon=":material/sync_problem:",
            )

        if any(section.user_edited for section in latest_draft.sections) and st.button(
            "Restore verified fact template", key="application_restore_template",
            help="Creates a new revision using only the selected verified facts.",
        ):
            try:
                store.revise_application_draft(
                    workspace.id,
                    {section.requirement_ids[0]: section.fact_ids for section in latest_draft.sections},
                    as_of=as_of,
                )
            except (LookupError, ValueError, DraftingError) as error:
                st.error(str(error))
            else:
                st.session_state["flash"] = "Verified fact template restored in a new revision."
                st.rerun()
        st.markdown("#### Draft sections")
        st.caption("Edit the response on the left and check its evidence on the right.")
        for section in latest_draft.sections:
            requirement_id = section.requirement_ids[0]
            with st.container(border=True, key=f"draft_section_{section.id}"):
                with st.container(horizontal=True, vertical_alignment="center"):
                    st.badge(
                        "Evidence ready" if section.supported else "Evidence needed",
                        color="green" if section.supported else "red",
                    )
                    st.markdown(f"**{section.heading}**")
                editor_column, evidence_column = st.columns([3, 2], gap="large")
                with editor_column:
                    edited_text[requirement_id] = st.text_area(
                        "Your response",
                        value=section.text,
                        key=f"draft_text_{section.id}",
                        height=180,
                        help=(
                            "Edit this in your own words. Check every claim you add "
                            "before using it."
                        ),
                    )
                    if section.user_edited:
                        st.caption(
                            ":material/edit: You edited this wording. Check every claim "
                            "before approval."
                        )
                with evidence_column:
                    selected = st.multiselect(
                        "Confirmed facts used",
                        tuple(facts_by_id),
                        default=tuple(
                            item for item in section.fact_ids if item in facts_by_id
                        ),
                        format_func=lambda fact_id: (
                            facts_by_id[fact_id].field.value.replace("_", " ")
                            + ": "
                            + display_fact_value(facts_by_id[fact_id].value)
                        ),
                        key=f"draft_facts_{section.id}",
                        help="Only details you confirmed in Profile appear here.",
                    )
                    selected_facts[requirement_id] = tuple(selected)
                    requirement = requirements_by_id.get(requirement_id)
                    if requirement and requirement.source_excerpt:
                        with st.expander(
                            "Listing requirement",
                            icon=":material/description:",
                        ):
                            st.text(requirement.source_excerpt)
                    if section.warning:
                        st.warning(section.warning, icon=":material/person_alert:")
                    elif section.fact_ids:
                        st.caption(
                            ":material/verified_user: Grounded in the confirmed facts above."
                        )

        unsaved_changes = any(
            edited_text[section.requirement_ids[0]] != section.text
            or selected_facts[section.requirement_ids[0]] != section.fact_ids
            for section in latest_draft.sections
        )
        save_revision = st.button(
            "Save as a new version",
            icon=":material/save:",
            key="application_save_draft_revision",
            type="primary" if unsaved_changes else "secondary",
            disabled=not unsaved_changes,
            width="stretch",
            help=(
                "Save your wording and evidence choices before approval."
                if unsaved_changes
                else "Make a change to the wording or confirmed facts first."
            ),
        )

    if save_revision:
        try:
            changed_text = {
                section.requirement_ids[0]: edited_text[section.requirement_ids[0]]
                for section in latest_draft.sections
                if section.user_edited
                or edited_text[section.requirement_ids[0]] != section.text
            }
            store.revise_application_draft(
                workspace.id, selected_facts, as_of=as_of, edits=changed_text,
            )
        except (LookupError, ValueError, DraftingError) as error:
            st.error(str(error))
        else:
            st.session_state["flash"] = "Your draft changes were saved."
            st.rerun()

    if unsaved_changes:
        st.info(
            "You have unsaved changes. Save a new version before approval.",
            icon=":material/pending_actions:",
        )

    reviewed_edits = False
    with st.container(border=True, key="application_draft_approval"):
        approval_text, approval_action = st.columns(
            [3, 2], vertical_alignment="bottom", gap="large",
        )
        with approval_text:
            st.markdown("#### Final review")
            st.caption(
                "Approval verifies the local fact template. Free-form edits remain unverified and cannot be approved. It does not "
                "submit an application."
            )
            if any(section.user_edited for section in latest_draft.sections):
                reviewed_edits = st.checkbox(
                    "I checked my edited wording and confirm its claims are accurate.",
                    key=f"application_review_edits_{latest_draft.id}",
                )
        with approval_action:
            approve = st.button(
                "Approve this draft",
                type="primary",
                icon=":material/verified:",
                key="application_approve_draft",
                width="stretch",
                disabled=(
                    not latest_draft.is_fully_supported
                    or latest_draft.status == DraftStatus.APPROVED
                    or latest_draft.profile_version != profile.version
                    or unsaved_changes
                    or (
                        any(section.user_edited for section in latest_draft.sections)
                        and not reviewed_edits
                    )
                ),
                help=(
                    "This marks the draft reviewed here. You still need to apply on "
                    "the provider's site."
                ),
            )
    if approve:
        try:
            store.approve_application_draft(
                latest_draft.id, as_of=as_of, reviewed_edits=reviewed_edits,
            )
        except (LookupError, ValueError, DraftingError) as error:
            st.error(str(error))
        else:
            st.session_state["flash"] = "Draft marked as reviewed. You have not applied yet."
            st.rerun()

    if len(drafts) > 1:
        with st.expander(
            f"Version history ({len(drafts) - 1} older)",
            icon=":material/history:",
        ):
            for draft in drafts[1:]:
                st.markdown(
                    f"**Version {draft.revision}** · {draft.status.value} · "
                    f"{format_datetime(draft.created_at)}"
                )
                st.caption(
                    f"{sum(section.supported for section in draft.sections)} of "
                    f"{len(draft.sections)} sections have profile details"
                )

st.caption(f"Last updated {format_datetime(workspace.updated_at)}")
