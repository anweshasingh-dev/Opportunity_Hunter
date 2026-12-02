"""Native Streamlit rendering for concise, persisted agent audit traces."""

import streamlit as st

from opportunity_hunter.application.discovery_agent import AgentTrace
from opportunity_hunter.domain.models.agent import AgentDatum, AgentRunStatus
from opportunity_hunter.presentation.view_models.catalog import format_datetime


def _format_data(values: tuple[AgentDatum, ...]) -> str:
    return " · ".join(f"{item.key}: {item.value}" for item in values) or "None"


def render_agent_runs(traces: tuple[AgentTrace, ...]) -> None:
    st.subheader("Discovery runs", anchor=False)
    if not traces:
        st.info("No discovery refresh has run yet.")
        return

    for trace in traces:
        run = trace.run
        with st.container(border=True, key=f"agent_run_{run.status.value}_{run.id}"):
            color = "green" if run.status == AgentRunStatus.SUCCEEDED else "orange" if run.status in {AgentRunStatus.PARTIAL, AgentRunStatus.STOPPED} else "red"
            st.badge(run.status.value.title(), color=color)
            st.markdown(f"**{run.summary}**")
            st.caption(
                f"{format_datetime(run.finished_at)} · {run.source_name} · "
                f"{run.steps_completed}/{run.max_steps} steps · "
                f"{run.tool_calls}/{run.max_tool_calls} tool calls · ${run.cost_usd:.2f}"
            )
            with st.expander("Inspect run steps"):
                for step in trace.steps:
                    tool = step.tool_name or "controller"
                    risk = f" · {step.tool_risk.value}" if step.tool_risk else ""
                    st.markdown(
                        f"**{step.sequence}. {step.phase.value.replace('_', ' ').title()}** "
                        f"— `{tool}`{risk}"
                    )
                    st.caption(f"Input: {_format_data(step.input_data)}")
                    if step.error:
                        st.error(step.error)
                    else:
                        st.caption(f"Output: {_format_data(step.output_data)}")
