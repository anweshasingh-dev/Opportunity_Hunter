"""Application readiness workspace with a persisted evidence checklist."""

import streamlit as st
from typing import Literal

from opportunity_hunter.domain.models.application import ChecklistItemState
from opportunity_hunter.domain.models.profile import ProfileField, VerificationState
from opportunity_hunter.presentation.animation import render_open_mail_animation
from opportunity_hunter.presentation.state import current_store, scenario_time
from opportunity_hunter.presentation.view_models.catalog import format_datetime


STATE_LABELS = {
    ChecklistItemState.MISSING: "Missing",
    ChecklistItemState.READY: "Ready",
    ChecklistItemState.COMPLETED: "Completed",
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
st.title("Move from saved to submitted", anchor=False)
st.caption("Turn source requirements, deadlines and unresolved evidence into a concrete checklist.")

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
requested = st.session_state.get("selected_application")
if requested in application_ids and st.session_state.get("application_selector") != requested:
    st.session_state["application_selector"] = requested

selected_id = st.selectbox(
    "Application",
    application_ids,
    format_func=lambda workspace_id: opportunities[next(
        item.opportunity_id for item in applications if item.id == workspace_id
    )].title,
    key="application_selector",
)
st.session_state["selected_application"] = selected_id
workspace = next(item for item in applications if item.id == selected_id)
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

st.header(opportunity.title, anchor=False)
st.caption(
    f"{opportunity.provider} · Profile version {workspace.profile_version} · "
    f"Started {format_datetime(workspace.created_at)}"
)
if opportunity.is_synthetic:
    st.caption("This demo listing uses a synthetic source snapshot.")
else:
    st.link_button(
        "Open official source", opportunity.source.url,
    )

missing, ready, completed = st.columns(3)
missing.metric("Missing", workspace.count(ChecklistItemState.MISSING), border=True)
ready.metric("Ready", workspace.count(ChecklistItemState.READY), border=True)
completed.metric("Completed", workspace.count(ChecklistItemState.COMPLETED), border=True)

missing_profile_fields = tuple(
    field for field in workspace.missing_profile_fields if not fact_is_ready(field)
)
if missing_profile_fields:
    st.warning(
        "These profile facts are missing or were not verified when this application started: "
        + ", ".join(field.value.replace("_", " ") for field in missing_profile_fields)
        + "."
    )
    if st.button("Update profile", key="application_update_profile"):
        st.switch_page("app_pages/profile.py")

st.subheader("Application checklist", anchor=False)
st.caption("Checklist changes are local and never submit an application to the provider.")
selected_states: dict[str, ChecklistItemState] = {}
with st.form(f"application_checklist_{workspace.id}", border=False):
    for item in workspace.checklist:
        with st.container(border=True, key=f"checklist_item_{item.id}"):
            with st.container(horizontal=True):
                st.badge(
                    STATE_LABELS[item.state], color=state_color(item.state),
                )
                st.markdown(f"**{item.label}**")
            st.markdown(item.description)
            if item.due_at is not None:
                st.caption(f"Due: {format_datetime(item.due_at)}")
            if item.source_excerpt:
                with st.expander("Source evidence"):
                    st.text(item.source_excerpt)
            locked = (
                item.missing_profile_field is not None
                and not fact_is_ready(item.missing_profile_field)
            )
            value = st.segmented_control(
                "State",
                tuple(ChecklistItemState),
                default=item.state,
                format_func=lambda state: STATE_LABELS[state],
                key=f"checklist_state_{item.id}",
                disabled=locked,
            )
            selected_states[item.id] = value or item.state
            if locked:
                st.caption(
                    "Update and verify "
                    + item.missing_profile_field.value.replace("_", " ")
                    + " in Profile before this item can advance."
                )
            elif item.missing_profile_field is not None:
                st.caption("The required profile fact is now verified; choose the current state.")
    submitted = st.form_submit_button(
        "Save checklist", type="primary",
        key="application_save_checklist",
    )

if submitted:
    try:
        store.update_application_checklist(workspace.id, selected_states, as_of=as_of)
    except (LookupError, ValueError) as error:
        st.error(str(error))
    else:
        st.session_state["flash"] = "Application checklist saved."
        st.rerun()

st.caption(
    f"Source snapshot {workspace.snapshot_id} · Last updated {format_datetime(workspace.updated_at)}"
)
