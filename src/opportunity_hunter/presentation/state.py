"""One initialization point for transient UI state."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo
from opportunity_hunter.domain.services.timekeeping import utc_now

import streamlit as st

if TYPE_CHECKING:
    from opportunity_hunter.infrastructure.web_store import WebStore


def initialize() -> WebStore:
    store = current_store()
    defaults = {
        "scenario_date": date(2026, 11, 28) if store.account and store.account.is_demo else utc_now().date(),
        "selected_opportunity": None,
        "selected_application": None,
        "discover_view": "all",
        "detail_origin": "discover",
        "flash": None,
        "editor_loaded": False,
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)
    settings = store.settings
    identity = (str(settings.database_path.resolve()), str(settings.fixture_path.resolve()), store.schema_version)
    if st.session_state.get("initialized_store") != identity:
        store.initialize()
        st.session_state["initialized_store"] = identity
        st.session_state["display_timezone"] = store.display_timezone()
    return store


def current_store() -> WebStore:
    # Resolve at call time so a backend reload cannot leave an old class alias here.
    from opportunity_hunter.infrastructure.web_store import WebSettings, WebStore

    from opportunity_hunter.presentation.auth import bind_identity, require_identity
    identity = require_identity()
    bind_identity(identity)
    return WebStore(WebSettings.from_environment(), account=identity)


def scenario_time() -> datetime:
    # The scenario selector is confined to synthetic demo accounts.
    from opportunity_hunter.presentation.auth import require_identity
    if not require_identity().is_demo:
        return utc_now()
    return datetime.combine(
        st.session_state["scenario_date"], time(20, 30), tzinfo=ZoneInfo("Asia/Kolkata")
    )


def flash_message() -> None:
    message = st.session_state.pop("flash", None)
    if message:
        st.success(message)


def clear_discover_filters() -> None:
    """Run before widgets render, or as a widget callback."""
    st.session_state["discover_query"] = ""
    st.session_state["discover_categories"] = []
    st.session_state["discover_eligibility"] = "all"
    st.session_state["discover_availability"] = "all"


def focus_discover(*, view: str, opportunity_id: str | None = None) -> None:
    """Make an explicit catalog destination independent of old browsing filters."""
    clear_discover_filters()
    st.session_state["discover_view"] = view
    st.session_state["discover_limit"] = "all"
    st.session_state["selected_opportunity"] = opportunity_id
    st.session_state["detail_origin"] = "discover"

def format_datetime(value: datetime) -> str:
    from opportunity_hunter.presentation.view_models.catalog import format_datetime as render_time
    return render_time(value, st.session_state.get("display_timezone", "Asia/Kolkata"))
