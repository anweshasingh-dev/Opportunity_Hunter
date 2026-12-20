"""Session drafts with an explicit save, preserving edits between pages."""

import streamlit as st
from pydantic import ValidationError

from opportunity_hunter.presentation.retro import asset
from opportunity_hunter.presentation.state import current_store, scenario_time
from opportunity_hunter.presentation.view_models.catalog import format_value
from opportunity_hunter.presentation.view_models.profile import (
    DECIMAL_INPUTS, INTEGER_INPUTS, LIST_INPUTS, TEXT_INPUTS,
    editor_defaults, editor_values, split_list,
)

store = current_store()
profile = store.load(as_of=scenario_time()).profile

AVATAR_PRESETS = {
    "girl": ("Girl", str(asset("avatars/avatar_girl.png"))),
    "boy": ("Boy", str(asset("avatars/avatar_boy.png"))),
}
st.session_state.setdefault("profile_avatar_choice", "girl")
custom_avatar = st.session_state.get("profile_avatar_custom")
choice = st.session_state.get("profile_avatar_choice", "girl")

with st.container(key="profile_header"):
    avatar_col, info_col = st.columns([1, 4.5], vertical_alignment="center", gap="medium")
    with avatar_col:
        with st.container(key="profile_avatar_frame"):
            if choice == "custom" and custom_avatar is not None:
                st.image(custom_avatar, width=132)
            else:
                preset_key = choice if choice in AVATAR_PRESETS else "girl"
                st.image(AVATAR_PRESETS[preset_key][1], width=132)
    with info_col:
        st.title(profile.display_name, anchor=False)
        st.caption("Edit your facts and verification status. Changes immediately update your matches.")
        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge(f"{'Synthetic profile' if profile.is_synthetic else 'Your profile'} · Version {profile.version}",
                     color="orange" if profile.is_synthetic else "green")
            with st.popover("Change photo"):
                preset_cols = st.columns(2, gap="small")
                for col, (key, (label, path)) in zip(preset_cols, AVATAR_PRESETS.items()):
                    with col, st.container(key=f"avatar_choice_{key}"):
                        st.image(path, width=96)
                        is_selected = choice == key
                        if st.button(
                            "Selected" if is_selected else label,
                            key=f"avatar_select_{key}",
                            type="primary" if is_selected else "secondary",
                            width="stretch",
                        ):
                            st.session_state["profile_avatar_choice"] = key
                            st.rerun()
                uploaded_avatar = st.file_uploader(
                    "Upload custom photo",
                    type=["png", "jpg", "jpeg", "webp"],
                    key="profile_avatar_upload",
                    help="PNG, JPG, or WebP. Kept in memory for this session only.",
                )
                if uploaded_avatar is not None:
                    avatar_bytes = uploaded_avatar.getvalue()
                    if avatar_bytes and st.session_state.get("profile_avatar_custom_name") != (uploaded_avatar.name, len(avatar_bytes)):
                        st.session_state["profile_avatar_custom"] = avatar_bytes
                        st.session_state["profile_avatar_custom_name"] = (uploaded_avatar.name, len(avatar_bytes))
                        st.session_state["profile_avatar_choice"] = "custom"
                        st.rerun()
            if st.button("Populate from Documents", key="profile_goto_docs"):
                st.switch_page("app_pages/documents.py")

if not st.session_state["editor_loaded"]:
    for key, value in editor_defaults(profile).items():
        st.session_state[key] = value
    st.session_state["editor_base_version"] = profile.version
    st.session_state["editor_loaded"] = True

if st.session_state["editor_base_version"] != profile.version:
    st.warning("A newer version was saved in another session. Your draft is still here; reload before saving.")
    if st.button("Reload saved profile", key="profile_reload"):
        st.session_state["editor_loaded"] = False
        st.rerun()

# Input changes update only the session draft. A native form would discard its
# unsent client-only values on navigation; database writes still require Save.
with st.container(border=True, key="profile_editor"):
    st.subheader("Basic details", anchor=False)
    name_col, goals_col = st.columns(2)
    with name_col:
        st.text_input("Demo display name", key="profile_name", persist_state="session")
    with goals_col:
        st.text_input(
            "Opportunity interests", key="profile_goals", persist_state="session",
            help="Comma-separated goals, such as internships, research conferences, learning, jobs.",
        )
    st.subheader("Education and experience", anchor=False)
    left, right = st.columns(2)
    for index, (field, label) in enumerate(TEXT_INPUTS.items()):
        with (left if index % 2 == 0 else right):
            st.text_input(label, key=f"profile_{field.value}", persist_state="session")
    with right:
        st.selectbox(
            "Student status", ["Student", "Not student", "Not provided"],
            key="profile_student", persist_state="session",
        )
    left, right = st.columns(2)
    for index, (field, (label, minimum, maximum)) in enumerate(INTEGER_INPUTS.items()):
        with (left if index % 2 == 0 else right):
            st.number_input(
                label, min_value=minimum, max_value=maximum, value=None, step=1,
                key=f"profile_{field.value}", persist_state="session",
                placeholder="Not provided",
            )
    for index, (field, (label, maximum)) in enumerate(DECIMAL_INPUTS.items()):
        with (left if index % 2 == 0 else right):
            st.number_input(
                label, min_value=0.0, max_value=maximum, value=None, step=1.0,
                key=f"profile_{field.value}", persist_state="session",
                placeholder="Not provided",
            )
    st.subheader("Skills and research", anchor=False)
    left, right = st.columns(2)
    for index, (field, label) in enumerate(LIST_INPUTS.items()):
        with (left if index % 2 == 0 else right):
            st.text_input(
                label,
                key=f"profile_{field.value}",
                persist_state="session",
                help="Separate entries with commas. Leave blank if unknown.",
            )
    st.checkbox(
        "Confirm these demo facts for eligibility checks",
        key="profile_confirm", persist_state="session",
        help="Changed facts remain unverified unless you confirm them. Existing verified facts retain their evidence.",
    )
    submitted = st.button(
        "Save profile", key="profile_save", type="primary",
    )

if submitted:
    try:
        updated = store.update_profile(
            expected_version=st.session_state["editor_base_version"],
            display_name=st.session_state["profile_name"],
            goals=split_list(st.session_state["profile_goals"]),
            values=editor_values(st.session_state),
            confirm_changed_facts=st.session_state["profile_confirm"],
            as_of=scenario_time(),
        )
    except ValidationError as error:
        st.error("Check the profile fields: " + "; ".join(item["msg"] for item in error.errors()[:3]))
    except ValueError as error:
        st.error(str(error))
    else:
        st.session_state["editor_loaded"] = False
        st.session_state["flash"] = f"Profile version {updated.version} saved. Your matches now use these facts."
        st.rerun()

with st.expander("Saved evidence & verification state"):
    st.caption("Reflects the saved profile. Unsubmitted edits remain in the form above.")
    st.dataframe(
        [{"Fact": fact.field.value.replace("_", " ").capitalize(),
          "Value": format_value(fact.value), "Verification": fact.verification.value.capitalize(),
          "Evidence": fact.evidence_type.value.replace("_", " ").capitalize(),
          "Quote": fact.evidence_quote or "Not retained in legacy evidence",
          "Document": fact.evidence_file or "",
          "Page": fact.evidence_page}
         for fact in profile.facts],
        hide_index=True, alt="Saved synthetic profile facts and their verification states",
    )
