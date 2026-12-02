"""Opportunity cards and detail view shared by Discover and Saved."""

import streamlit as st

from opportunity_hunter.application.catalog import OpportunityMatch
from opportunity_hunter.domain.models.eligibility import EligibilityStatus
from opportunity_hunter.infrastructure.web_store import WebStore
from opportunity_hunter.presentation.view_models.catalog import (
    AVAILABILITY_LABELS, CATEGORY_LABELS, CHECK_LABELS,
    format_datetime, format_value,
)


def eligibility_badge(match: OpportunityMatch) -> None:
    match match.evaluation.status:
        case EligibilityStatus.ELIGIBLE:
            st.badge("Eligible", color="green", icon=":material/check_circle:")
        case EligibilityStatus.INELIGIBLE:
            st.badge("Not eligible", color="red", icon=":material/cancel:")
        case EligibilityStatus.AMBIGUOUS:
            st.badge("Review wording", color="orange", icon=":material/help:")
        case _:
            st.badge("Need information", color="blue", icon=":material/info:")


def bookmark_button(match: OpportunityMatch, store: WebStore, *, prefix: str) -> None:
    label = "Remove from saved" if match.saved else "Save opportunity"
    if st.button(
        label, key=f"{prefix}_save_{match.opportunity.id}",
        icon=":material/bookmark_remove:" if match.saved else ":material/bookmark_add:",
    ):
        store.set_saved(match.opportunity.id, saved=not match.saved)
        st.session_state["flash"] = "Removed from saved." if match.saved else (
            "Opportunity saved. Find it on Saved or in Discover under Saved opportunities."
        )
        st.rerun()


def start_application_button(match: OpportunityMatch, store: WebStore, *, prefix: str) -> None:
    if not match.saved:
        return
    if st.button(
        "Start application", key=f"{prefix}_start_{match.opportunity.id}",
        icon=":material/checklist:",
    ):
        result = store.start_application(
            match.opportunity.id, as_of=match.evaluation.evaluated_at,
        )
        st.session_state["selected_application"] = result.workspace.id
        st.session_state["flash"] = (
            "Application workspace created." if result.created
            else "Opened the existing application workspace."
        )
        st.switch_page("app_pages/applications.py")


def render_cards(
    matches: tuple[OpportunityMatch, ...], store: WebStore, *, origin: str,
) -> None:
    grid = st.grid(2, min_column_width=340, gap="small")
    for match in matches:
        opportunity = match.opportunity
        with grid.cell(), st.container(border=True, height="stretch"):
            st.caption(CATEGORY_LABELS[opportunity.category].upper())
            st.badge(
                "Synthetic listing" if opportunity.is_synthetic else "Reviewed source" if opportunity.source_review else "Source-linked listing",
                color="violet" if opportunity.is_synthetic else "blue",
            )
            st.subheader(opportunity.title, anchor=False)
            st.caption(f"{opportunity.provider} · {opportunity.participation_mode.value.capitalize()}")
            with st.container(horizontal=True):
                eligibility_badge(match)
                st.badge(
                    AVAILABILITY_LABELS[match.evaluation.availability.value], color="gray",
                    icon=":material/schedule:",
                )
                st.badge(
                    f"{match.fit.total} / 100 fit" if match.fit else "Not ranked",
                    color="violet" if match.fit else "gray",
                    icon=":material/target:" if match.fit else ":material/block:",
                )
            deadline = opportunity.primary_deadline
            st.caption(
                f"{deadline.kind.value.replace('_', ' ').capitalize()} closes "
                f"{format_datetime(deadline.at)}" if deadline else
                "Rolling applications" if opportunity.deadline_policy.value == "rolling"
                else "Closing date is unknown"
            )
            st.markdown(match.fit.summary if match.fit else match.evaluation.summary)
            st.space("stretch")
            with st.container(horizontal=True):
                if st.button(
                    "View evidence", key=f"{origin}_view_{opportunity.id}",
                    type="primary", icon=":material/manage_search:",
                ):
                    st.session_state["selected_opportunity"] = opportunity.id
                    st.session_state["detail_origin"] = origin
                    st.rerun()
                bookmark_button(match, store, prefix=origin)
                start_application_button(match, store, prefix=origin)


def render_detail(match: OpportunityMatch, store: WebStore, *, origin: str) -> None:
    opportunity, evaluation = match.opportunity, match.evaluation
    if st.button(
        "Back to opportunities" if origin == "discover" else "Back to saved",
        key=f"{origin}_back", icon=":material/arrow_back:",
    ):
        st.session_state["selected_opportunity"] = None
        st.rerun()
    st.caption(f"{CATEGORY_LABELS[opportunity.category]} · {opportunity.provider}")
    st.header(opportunity.title, anchor=False)
    with st.container(horizontal=True):
        eligibility_badge(match)
        st.badge(AVAILABILITY_LABELS[evaluation.availability.value], color="gray")
        st.badge("Synthetic listing" if opportunity.is_synthetic else "Source-linked listing", color="violet")
    st.markdown(opportunity.description)
    with st.container(horizontal=True):
        bookmark_button(match, store, prefix=f"{origin}_detail")
        start_application_button(match, store, prefix=f"{origin}_detail")
    st.subheader("Fit score", anchor=False)
    if match.fit is None:
        st.warning("This opportunity is not ranked because a hard eligibility requirement fails.")
    else:
        st.metric("Overall fit", f"{match.fit.total} / 100", border=True)
        st.caption(match.fit.summary)
        st.table(
            [
                {
                    "Component": item.component.value.replace("_", " ").capitalize(),
                    "Score": f"{item.score} / {item.weight}",
                    "Explanation": item.reason,
                }
                for item in match.fit.components
            ],
            alt="Fit score components, weights and evidence-based explanations",
        )
    st.subheader("Eligibility evidence", anchor=False)
    st.markdown(evaluation.summary)
    if not evaluation.results and not opportunity.unresolved_requirements:
        st.info(
            "This demo source explicitly permits everyone to participate."
            if opportunity.eligibility_open_to_all
            else "No eligibility rules were supplied. Eligibility remains unknown."
        )
    for result in evaluation.results:
        with st.container(border=True):
            st.markdown(
                f"**{result.field.value.replace('_', ' ').capitalize()}** · "
                f"{CHECK_LABELS[result.status]} · {result.kind.value} requirement"
            )
            left, right = st.columns(2)
            left.caption("Profile value")
            left.text(format_value(result.actual_value))
            right.caption("Required value")
            right.text(format_value(result.expected_value))
            st.markdown(result.reason)
            st.caption("Source evidence")
            st.text(result.source_excerpt)
            st.caption(f"Profile evidence: {result.profile_evidence_ref or 'Missing'}")
    if opportunity.unresolved_requirements:
        st.warning("These source requirements remain unresolved. Eligibility cannot be established from them.")
        for quote in opportunity.unresolved_requirements:
            st.text(quote)
    st.subheader("Dates and participation", anchor=False)
    if opportunity.unresolved_deadlines:
        st.warning("Unresolved deadline wording keeps application status unknown.")
        for quote in opportunity.unresolved_deadlines:
            st.text(quote)
    if opportunity.deadlines:
        st.table(
            [{"Purpose": item.kind.value.replace("_", " ").capitalize(),
              "Deadline": format_datetime(item.at),
              "Used for this listing": "Yes" if item.id == opportunity.primary_deadline_id else "No"}
             for item in opportunity.deadlines],
            alt="Separate participation deadlines and the deadline used to determine availability",
        )
    else:
        st.caption("Rolling applications" if opportunity.deadline_policy.value == "rolling" else "No deadline supplied")
    if opportunity.event_starts_at:
        st.caption(f"Event starts: {format_datetime(opportunity.event_starts_at)}")
    st.caption(f"Location: {opportunity.location or 'Not specified'}")
    st.subheader("Source record", anchor=False)
    st.caption(f"Retrieved: {format_datetime(opportunity.source.retrieved_at)}")
    if opportunity.is_synthetic:
        st.caption("This is a fixture snapshot. The example.org URL is a placeholder.")
        st.text(opportunity.source.url)
    else:
        st.link_button("Open official source", opportunity.source.url, icon=":material/open_in_new:")
    if opportunity.source_review is not None:
        review = opportunity.source_review
        st.caption(
            f"Reviewed locally: {format_datetime(review.reviewed_at)}. "
            "Review does not establish completeness of the source requirements."
        )
        with st.expander("Imported extraction evidence"):
            st.text(f"Title: {review.title_quote}")
            st.text(f"Provider: {review.provider_quote or 'Not stated'}")
            st.text(f"Description: {review.description_quote}")
            for quote in (*review.requirement_quotes, *review.deadline_quotes):
                st.text(quote)
            st.caption(f"Extraction: {review.model_provider} / {review.model}. "
                       f"Prompt {review.prompt_version}; normalization {review.normalization_version}.")
    with st.expander("Read the source excerpt"):
        st.text(opportunity.source.text)
    st.caption(
        f"Profile version {evaluation.profile_version} · Rule version {evaluation.rule_version} · "
        f"Scenario time {format_datetime(evaluation.evaluated_at)}"
    )
    st.download_button(
        "Download eligibility report", evaluation.model_dump_json(indent=2),
        file_name=f"{opportunity.id}-eligibility.json", mime="application/json",
        key=f"{origin}_download_{opportunity.id}", icon=":material/download:",
    )
