"""Convert special notes into confirmed, editable preferences."""

from datetime import datetime, timezone

import streamlit as st
from opportunity_hunter.presentation.state import format_datetime
from pydantic import ValidationError

from opportunity_hunter.domain.models.opportunity import CommunicationLoad, OpportunityType
from opportunity_hunter.domain.models.preferences import (
    PreferenceDraft,
    WorkModePreference,
)
from opportunity_hunter.domain.services.preferences import PreferenceParser
from opportunity_hunter.presentation.state import current_store, scenario_time
from opportunity_hunter.presentation.view_models.catalog import CATEGORY_LABELS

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
workspace = store.load(as_of=scenario_time())
profile = workspace.profile
saved = workspace.preferences
st.title("Preferences", anchor=False)
st.caption("Set your work mode, weekly hours, and priority categories. Never disqualifies you from eligibility.")
with st.expander("How preferences work"):
    st.markdown(
        "- Preferences and eligibility are separate: a listing can mismatch a preference and still be eligible.\n"
        "- Type natural notes below and click **Suggest structured preferences**, or edit the fields directly.\n"
        "- Missing listing details appear as **Unknown** instead of being guessed."
    )

notes = st.text_area(
    "Your special notes",
    value=saved.raw_notes if saved else "",
    height=140,
    key="preference_notes",
    placeholder="Jobs first. Remote work preferred. 14–21 hours per week. Lower meeting load.",
)
if "pref_priority_widget" not in st.session_state:
    st.session_state["pref_priority_widget"] = list(saved.priority_categories) if saved else []
if "pref_mode_widget" not in st.session_state:
    st.session_state["pref_mode_widget"] = saved.work_mode if saved else WorkModePreference.UNKNOWN
if "pref_load_widget" not in st.session_state:
    st.session_state["pref_load_widget"] = (
        saved.meeting_load if saved else CommunicationLoad.UNSPECIFIED
    )
if "pref_min_widget" not in st.session_state:
    st.session_state["pref_min_widget"] = saved.min_hours_per_week if saved else None
if "pref_max_widget" not in st.session_state:
    st.session_state["pref_max_widget"] = saved.max_hours_per_week if saved else None

if st.button("Suggest structured preferences", key="preference_parse"):
    try:
        draft = PreferenceParser().parse(notes)
    except ValueError as error:
        st.error(str(error))
    else:
        st.session_state["preference_draft"] = draft
        # Update the widgets that already rendered before this rerun, otherwise
        # their older keyed values would hide the newly parsed draft.
        st.session_state["pref_priority_widget"] = list(draft.priority_categories)
        st.session_state["pref_mode_widget"] = draft.work_mode
        st.session_state["pref_load_widget"] = draft.meeting_load
        st.session_state["pref_min_widget"] = draft.min_hours_per_week
        st.session_state["pref_max_widget"] = draft.max_hours_per_week
        st.session_state.pop("pref_confirm", None)
        st.rerun()

draft = st.session_state.get("preference_draft")
if isinstance(draft, PreferenceDraft):
    with st.expander("How the note was read"):
        for note in draft.parser_notes:
            st.markdown(f"- {note}")
        st.caption("Edit anything below before confirming. Nothing is saved yet.")

with st.container(border=True):
    st.subheader("Structured preferences", anchor=False)
    priority = st.multiselect(
        "Category priorities (in order)",
        list(OpportunityType),
        format_func=lambda category: CATEGORY_LABELS[category],
        key="pref_priority_widget",
        help="The first selected category is treated as first choice. This is not an eligibility filter.",
    )
    work_mode = st.selectbox(
        "Work mode",
        list(WorkModePreference),
        format_func=lambda mode: WORK_MODE_LABELS[mode],
        key="pref_mode_widget",
    )
    left, right = st.columns(2)
    with left:
        minimum = st.number_input(
            "Minimum hours per week", min_value=1, max_value=168, step=1,
            placeholder="Not stated", key="pref_min_widget",
        )
    with right:
        maximum = st.number_input(
            "Maximum hours per week", min_value=1, max_value=168, step=1,
            placeholder="Not stated", key="pref_max_widget",
        )
    meeting_load = st.selectbox(
        "Meeting and communication load",
        [CommunicationLoad.LOW, CommunicationLoad.MEDIUM, CommunicationLoad.HIGH, CommunicationLoad.UNSPECIFIED],
        format_func=lambda load: LOAD_LABELS[load],
        key="pref_load_widget",
    )
    confirmed = st.checkbox(
        "I reviewed these preferences and confirm they match my notes.",
        key="pref_confirm",
    )
    submitted = st.button("Save confirmed preferences", type="primary", key="pref_save")

if submitted:
    try:
        updated = store.save_preferences(
            expected_version=saved.version if saved else 0,
            raw_notes=notes,
            priority_categories=tuple(priority),
            work_mode=work_mode,
            min_hours_per_week=int(minimum) if minimum is not None else None,
            max_hours_per_week=int(maximum) if maximum is not None else None,
            meeting_load=meeting_load,
            confirmed=confirmed,
            now=datetime.now(timezone.utc),
        )
    except (LookupError, ValueError, ValidationError) as error:
        st.error(str(error))
    else:
        st.session_state.pop("preference_draft", None)
        st.session_state["flash"] = (
            f"Preference version {updated.version} saved. It will appear beside opportunities; "
            "eligibility remains separate."
        )
        st.rerun()

if saved is not None:
    st.divider()
    st.subheader("Saved preference guidance", anchor=False)
    st.badge(f"Version {saved.version}", color="blue")
    st.caption(f"Confirmed {format_datetime(saved.confirmed_at)}")
    st.caption(
        "These preferences are used as a separate guidance panel on opportunity details. "
        "They are not hard requirements."
    )
    with st.expander("Saved notes"):
        st.text(saved.raw_notes)
else:
    st.caption("No confirmed preferences are saved yet.")
