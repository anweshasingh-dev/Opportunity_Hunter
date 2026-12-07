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
from opportunity_hunter.presentation.view_models.catalog import format_datetime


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
        value = st.segmented_control(
            f"Progress for {item.label}",
            tuple(ChecklistItemState),
            default=item.state,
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

st.subheader("Deadline calendar and reminders", anchor=False)
st.caption(
    "A calendar file is a download only. Reminder approvals use the current time, not the "
    "scenario date. Choose when the email should go, then approve the exact message."
)
if deadline is None:
    st.info(
        "This listing has no reviewed fixed deadline. Rolling or unknown availability cannot "
        "produce a calendar event or reminder proposal."
    )
else:
    try:
        calendar = store.calendar_file(opportunity.id)
    except (CalendarFileError, LookupError) as error:
        st.info(str(error))
    else:
        st.download_button(
            "Download calendar file (.ics)", data=calendar.content,
            file_name=calendar.file_name, mime="text/calendar",
            key=f"application_calendar_{workspace.id}",
            help="This downloads a standard calendar file. It does not create a Google Calendar event.",
        )
        st.caption(
            f"Stable event ID: {calendar.event_uid} · No calendar event is created automatically."
        )

    now = datetime.now(timezone.utc)
    n8n_ready, n8n_message = store.n8n_webhook_status()
    if n8n_ready:
        st.caption(n8n_message)
    else:
        st.info(n8n_message)
    st.caption(
        "Automatic delivery also requires the reminder worker to be scheduled and enabled "
        "outside Streamlit. The app itself does not run a background worker."
    )
    proposals = store.reminder_proposals(workspace.id, now=now)
    lead_days = st.selectbox(
        "Send the reminder",
        (1, 3, 7, 14),
        index=1,
        format_func=lambda days: f"{days} day{'s' if days != 1 else ''} before the deadline",
        key=f"application_reminder_lead_{workspace.id}",
        help=(
            "If the deadline is already inside this window, the reminder becomes due now. "
            "The worker still sends it only after approval."
        ),
    )
    if st.button(
        "Prepare reminder proposal", key=f"application_propose_{workspace.id}",
        help="Creates a local proposal from this checklist and the reviewed deadline. It does not send anything.",
    ):
        try:
            store.propose_reminder(
                workspace.id,
                deadline.id,
                now=now,
                lead_time=timedelta(days=lead_days),
            )
        except (ReminderError, LookupError, ValueError) as error:
            st.error(str(error))
        else:
            st.session_state["flash"] = "Reminder proposal prepared. Review the exact message before approving it."
            st.rerun()

    if not proposals:
        st.caption("No reminder proposal exists for this application yet.")
    for proposal in proposals:
        with st.container(border=True, key=f"reminder_card_{proposal.id}"):
            with st.container(horizontal=True):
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
                st.caption(f"Deadline {format_datetime(proposal.deadline_at)}")
            st.markdown(f"**{proposal.subject}**")
            st.text(proposal.message)
            st.caption(
                f"Payload SHA-256 {proposal.payload_hash[:16]}… · "
                f"Idempotency {proposal.idempotency_key}"
            )
            if proposal.remind_at is not None:
                reminder_time = format_datetime(proposal.remind_at)
                st.caption(
                    f"Reminder time: {'Due now · target was ' if proposal.remind_at <= now else ''}"
                    f"{reminder_time}"
                )
            if proposal.delivered_at is not None:
                st.success(f"Delivered to n8n at {format_datetime(proposal.delivered_at)}.")
            elif proposal.delivery_error:
                st.error(f"Last delivery attempt failed: {proposal.delivery_error}")
                if n8n_ready and proposal.status == ReminderStatus.APPROVED:
                    if st.button(
                        "Retry delivery once", key=f"reminder_retry_{proposal.id}",
                        help="A manual retry sends the same approved payload. There are no automatic retries.",
                    ):
                        try:
                            result = store.retry_reminder_delivery(proposal.id, now=now)
                        except (ReminderError, ValueError) as error:
                            st.error(str(error))
                        else:
                            st.session_state["flash"] = (
                                "Reminder delivered after the manual retry."
                                if result.delivery_error is None else
                                "Delivery still failed; the reminder remains approved locally."
                            )
                            st.rerun()
            if proposal.status == ReminderStatus.PROPOSED:
                automatic_delivery = st.checkbox(
                    "Automatically email this exact message at the reminder time",
                    value=False, disabled=not n8n_ready,
                    key=f"reminder_send_{proposal.id}",
                    help=(
                        "The scheduled worker makes one signed webhook request when the time "
                        "arrives. It never retries automatically."
                    ),
                )
                with st.container(horizontal=True):
                    approve = st.button(
                        "Approve this reminder", type="primary",
                        key=f"reminder_approve_{proposal.id}",
                    )
                    deny = st.button(
                        "Deny", key=f"reminder_deny_{proposal.id}",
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
                        "The reminder worker will make one delivery attempt."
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
                        help="Makes one signed delivery attempt now.",
                    ):
                        try:
                            result = store.retry_reminder_delivery(proposal.id, now=now)
                        except (ReminderError, ValueError) as error:
                            st.error(str(error))
                        else:
                            st.session_state["flash"] = (
                                "Reminder delivered to n8n."
                                if result.delivery_error is None else
                                "Delivery failed; the approval was kept for manual recovery."
                            )
                            st.rerun()
            elif proposal.status == ReminderStatus.DENIED:
                st.caption("Denied. No message will be sent.")
            else:
                st.caption("Expired. The deadline passed before this reminder was delivered.")

st.subheader("Write your application draft", anchor=False)
st.caption(
    "Start with facts you confirmed in your profile. You can edit the wording and save each version."
)
drafts = store.application_drafts(workspace.id)
latest_draft = drafts[0] if drafts else None

if latest_draft is None:
    st.info(
        "Create a starting draft. If a required detail is missing, we will show where to add it."
    )
    with st.container(horizontal=True):
        create_local = st.button(
            "Create a draft", type="primary", icon=":material/edit_note:",
            key="application_create_draft",
        )
        create_model = st.button(
            "Get AI help choosing facts", icon=":material/auto_awesome:",
            key="application_create_model_draft",
            help=(
                "Gemini suggests which confirmed profile details to include. "
                "You can review and edit the draft afterward."
            ),
        )
    if create_local or create_model:
        try:
            store.generate_application_draft(
                workspace.id, as_of=as_of, use_model=create_model,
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
    with st.container(horizontal=True):
        st.badge(f"Version {latest_draft.revision}", color="blue")
        st.badge(
            "Approved" if latest_draft.status == DraftStatus.APPROVED else "Review needed",
            color="green" if latest_draft.status == DraftStatus.APPROVED else "orange",
        )
        st.caption("Made from your confirmed profile details")
    if latest_draft.note and "fallback" in latest_draft.note.lower():
        st.info("AI help was unavailable, so we created a draft from your confirmed profile details.")
    if latest_draft.profile_version != profile.version:
        st.warning(
            "Your profile has changed. Save a new version of this draft before approving it."
        )

    selected_facts: dict[str, tuple[str, ...]] = {}
    edited_text: dict[str, str] = {}
    with st.container(border=False):
        for section in latest_draft.sections:
            requirement_id = section.requirement_ids[0]
            with st.container(border=True, key=f"draft_section_{section.id}"):
                with st.container(horizontal=True):
                    st.badge(
                        "Profile detail found" if section.supported else "Needs a profile detail",
                        color="green" if section.supported else "red",
                    )
                    st.markdown(f"**{section.heading}**")
                edited_text[requirement_id] = st.text_area(
                    "Your wording", value=section.text,
                    key=f"draft_text_{section.id}", height=120,
                    help="Edit this in your own words. Check any claims you add before using it.",
                )
                selected = st.multiselect(
                    "Profile details used",
                    tuple(facts_by_id),
                    default=tuple(item for item in section.fact_ids if item in facts_by_id),
                    format_func=lambda fact_id: (
                        facts_by_id[fact_id].field.value.replace("_", " ")
                        + ": " + display_fact_value(facts_by_id[fact_id].value)
                    ),
                    key=f"draft_facts_{section.id}",
                    help="Only details you confirmed in Profile appear here.",
                )
                selected_facts[requirement_id] = tuple(selected)
                requirement = requirements_by_id.get(requirement_id)
                if requirement and requirement.source_excerpt:
                    with st.expander("What the listing says"):
                        st.text(requirement.source_excerpt)
                if section.warning:
                    st.warning("Add a relevant confirmed detail in Profile before approving this draft.")
                elif section.fact_ids:
                    st.caption("Based on your confirmed profile details above.")
                if section.user_edited:
                    st.caption("You edited this wording. Please check that every claim is accurate.")
        save_revision = st.button(
            "Save changes", icon=":material/save:",
            key="application_save_draft_revision",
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

    unsaved_changes = any(
        edited_text[section.requirement_ids[0]] != section.text
        or selected_facts[section.requirement_ids[0]] != section.fact_ids
        for section in latest_draft.sections
    )
    if unsaved_changes:
        st.info("You have unsaved changes. Save them before approving this draft.")

    reviewed_edits = False
    if any(section.user_edited for section in latest_draft.sections):
        reviewed_edits = st.checkbox(
            "I checked my edited wording and confirm that its claims are accurate.",
            key=f"application_review_edits_{latest_draft.id}",
        )
    approve = st.button(
        "Approve this draft", type="primary", icon=":material/verified:",
        key="application_approve_draft",
        disabled=(
            not latest_draft.is_fully_supported
            or latest_draft.status == DraftStatus.APPROVED
            or latest_draft.profile_version != profile.version
            or unsaved_changes
            or (any(section.user_edited for section in latest_draft.sections) and not reviewed_edits)
        ),
        help="This marks the draft reviewed here. You still need to apply on the provider's site.",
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
        with st.expander(f"Older versions ({len(drafts)})"):
            for draft in drafts:
                st.markdown(
                    f"**Version {draft.revision}** · {draft.status.value} · "
                    f"{format_datetime(draft.created_at)}"
                )
                st.caption(
                    f"{sum(section.supported for section in draft.sections)} of "
                    f"{len(draft.sections)} sections have profile details"
                )

st.caption(f"Last updated {format_datetime(workspace.updated_at)}")
