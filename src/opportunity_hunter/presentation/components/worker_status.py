"""Explain worker freshness separately from provider acceptance."""
from datetime import timedelta
import streamlit as st
from opportunity_hunter.presentation.state import format_datetime
from opportunity_hunter.domain.services.timekeeping import utc_datetime

def render_worker_status(store, *, now):
    enabled, message = store.n8n_webhook_status()
    with st.expander("Reminder delivery status"):
        st.caption(message)
        if not enabled:
            st.caption("Automatic delivery is off for this workspace. Local reminder approvals remain available.")
            return
        status = store.reminder_worker_status(now=now)
        st.write(f"Armed: {status.armed} · Due: {status.due}")
        run = status.last_run
        if run is None:
            st.info("No worker check has been recorded. Check the host scheduler.")
            return
        st.caption(f"Last worker check: {format_datetime(run.started_at)} · {run.status}")
        if utc_datetime(now) - utc_datetime(run.finished_at or run.started_at) > timedelta(minutes=10):
            st.warning("The last worker check is over 10 minutes old. Check the host scheduler.")
        st.caption(f"Last run: {run.accepted_by_n8n} accepted by n8n, {run.failed} failed, {run.expired} expired.")
        st.caption(f"Longest delay before dispatch: {run.max_dispatch_delay_seconds:.1f} seconds. "
                   "This excludes downstream Gmail or Calendar delivery time.")
        st.caption("Webhook acceptance does not confirm that an email arrived or a calendar event was created.")
