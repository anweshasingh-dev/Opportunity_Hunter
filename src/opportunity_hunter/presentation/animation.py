"""Render local dotLottie assets with LottieFiles' web component."""

from base64 import b64encode
from typing import Literal

import streamlit as st

from opportunity_hunter.presentation.retro import asset


PLAYER_URL = "https://unpkg.com/@lottiefiles/dotlottie-wc@0.9.28/dist/dotlottie-wc.js"


def _render_animation(
    filename: str, host_id: str, label: str, size: int,
    *, width: int | Literal["stretch", "content"] = "stretch",
) -> None:
    encoded = b64encode(asset(f"animations/{filename}").read_bytes()).decode("ascii")
    st.html(
        f"""
<div id="{host_id}" role="img" aria-label="{label}"
     style="width:min(100%,{size}px);height:{size}px;margin:auto"></div>
<script type="module">
  import '{PLAYER_URL}';
  const host = document.getElementById('{host_id}');
  if (host) {{
    const player = document.createElement('dotlottie-wc');
    player.src = 'data:application/zip;base64,{encoded}';
    player.style.cssText = 'display:block;width:100%;height:100%';
    if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {{
      player.autoplay = true;
      player.loop = true;
    }}
    host.replaceChildren(player);
  }}
</script>
""",
        unsafe_allow_javascript=True,
        width=width,
    )


def render_ghost_animation() -> None:
    _render_animation(
        "Ghostsmart.lottie", "discover-ghost-host",
        "Animated ghost mascot exploring opportunities", 300,
    )


def render_open_mail_animation() -> None:
    _render_animation(
        "open-mail.lottie", "applications-mail-host",
        "Animated open envelope", 160,
    )


def render_compass_animation() -> None:
    _render_animation(
        "Compass.lottie", "sidebar-compass-host",
        "Animated Opportunity Hunter compass", 76, width=76,
    )
