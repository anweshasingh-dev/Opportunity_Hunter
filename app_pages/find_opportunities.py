"""Thin entry point for explicit bounded discovery and its persistent review queue."""

from opportunity_hunter.presentation.components.live_discovery import render_live_discovery
from opportunity_hunter.presentation.state import current_store

render_live_discovery(current_store())
