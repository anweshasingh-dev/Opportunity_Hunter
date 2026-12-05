"""Shared visual layer; functional controls remain native Streamlit widgets."""

from pathlib import Path

import streamlit as st


ASSETS = Path(__file__).resolve().parents[3] / "assets"


def inject_retro_style() -> None:
    st.html("""<style>
@import url('https://fonts.googleapis.com/css2?family=Caveat:wght@600;700&display=swap');
/* Styling only: the visual artwork is stored as licensed files under assets/. */
:root {
  --retro-ink: #1B1B1B;
  --retro-paper: #FFFDF4;
  --retro-yellow: #FFC72C;
  --retro-secondary: #CFE7E1;
  --retro-secondary-hover: #B8D9D1;
  --retro-secondary-ink: #173C49;
}
h1, h2, h3, h4, h5, h6 { letter-spacing: -0.02em; }
h1 { line-height: 1.1 !important; }
p { line-height: 1.5; }
.st-key-retro_brand { padding: .15rem 0 .35rem; }
.st-key-retro_brand h1 { margin: 0; font-size: 1.55rem; line-height: 1.05; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] { opacity: .8 !important; }
.st-key-retro_hero, .st-key-retro_discover_hero {
  border: 2px solid var(--retro-ink);
  border-radius: 22px;
  box-shadow: 6px 6px 0 var(--retro-ink);
  padding: clamp(1.1rem, 2.5vw, 2rem);
  margin: .3rem .45rem 1.8rem 0;
}
.st-key-retro_hero {
  background: #F8D8A5;
}
.st-key-retro_discover_hero {
  background: radial-gradient(circle at 82% 45%, #376E72 0%, #24525D 45%, #173C49 100%);
}
.st-key-retro_discover_hero h1 { max-width: 18ch; color: #FFF9E9 !important; }
.st-key-retro_discover_hero p { color: #F5E9D7 !important; }
.st-key-retro_discover_hero [data-testid="stCaptionContainer"] p {
  font-family: Caveat, cursive; font-size: 1.35rem; color: #FF7100 !important;
}
[class*="st-key-lane_metric_"] {
  background: var(--lane-bg);
  border: 1.5px solid var(--retro-ink);
  border-top: 5px solid var(--lane-accent);
  border-radius: 16px;
  box-shadow: 3px 4px 0 var(--retro-ink);
  min-height: 7.1rem;
  padding: .85rem 1rem 1rem;
  margin: .15rem .25rem .45rem 0;
}
[class*="st-key-lane_metric_"] [data-testid="stMetric"] * { color: var(--lane-ink) !important; }
.st-key-lane_metric_eligible_open {
  --lane-bg: #DFF1E8; --lane-accent: #2C866A; --lane-ink: #205B4E;
}
.st-key-lane_metric_needs_review {
  --lane-bg: #FFF0C9; --lane-accent: #D99B24; --lane-ink: #835111;
}
.st-key-lane_metric_closed_stale {
  --lane-bg: #E8F0F2; --lane-accent: #688B9A; --lane-ink: #425E69;
}
.st-key-lane_metric_ineligible {
  --lane-bg: #F8E4DF; --lane-accent: #C87561; --lane-ink: #8B4037;
}
[class*="st-key-application_metric_"] {
  background: var(--metric-bg);
  border: 1.5px solid var(--retro-ink);
  border-top: 5px solid var(--metric-accent);
  border-radius: 16px;
  box-shadow: 3px 4px 0 var(--retro-ink);
  min-height: 7.1rem;
  padding: .85rem 1rem 1rem;
  margin: .15rem .25rem .45rem 0;
}
[class*="st-key-application_metric_"] [data-testid="stMetric"] * { color: var(--metric-ink) !important; }
.st-key-application_metric_missing {
  --metric-bg: #F8E4DF; --metric-accent: #C87561; --metric-ink: #8B4037;
}
.st-key-application_metric_ready {
  --metric-bg: #FFF0C9; --metric-accent: #D99B24; --metric-ink: #835111;
}
.st-key-application_metric_completed {
  --metric-bg: #DFF1E8; --metric-accent: #2C866A; --metric-ink: #205B4E;
}
[class*="st-key-agent_run_"] {
  background: var(--run-bg);
  border: 1.5px solid var(--retro-ink);
  border-top: 5px solid var(--run-accent);
  border-radius: 17px;
  box-shadow: 3px 4px 0 var(--retro-ink);
  padding: 1.15rem 1.3rem 1.25rem;
  margin: .2rem .3rem .7rem 0;
}
[class*="st-key-agent_run_succeeded_"] {
  --run-bg: #DFF1E8; --run-accent: #2C866A;
}
[class*="st-key-agent_run_partial_"], [class*="st-key-agent_run_stopped_"] {
  --run-bg: #FFF0C9; --run-accent: #D99B24;
}
[class*="st-key-agent_run_failed_"] {
  --run-bg: #F8E4DF; --run-accent: #C87561;
}
[class*="st-key-retro_card_"], [class*="st-key-checklist_item_"], .st-key-profile_editor, [class*="st-key-activity_card_"] {
  background: var(--retro-paper);
  border: 1.5px solid var(--retro-ink);
  border-radius: 17px;
  box-shadow: 3px 4px 0 var(--retro-ink);
  padding: 1.15rem 1.3rem 1.25rem;
  margin: .2rem .3rem .5rem 0;
}
[class*="st-key-retro_card_"] h3 { line-height: 1.2; }
[class*="st-key-retro_card_"] button {
  min-height: 2.75rem;
  padding: .55rem 1rem;
  border: 1.5px solid var(--retro-ink);
  font-weight: 700;
  transition: transform .14s ease, box-shadow .14s ease, background-color .14s ease;
}
[class*="st-key-retro_card_"] button[data-testid="stBaseButton-primary"],
[class*="st-key-retro_card_"] button[data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--retro-yellow) !important;
  color: var(--retro-ink) !important;
  box-shadow: 3px 3px 0 var(--retro-ink);
}
[class*="st-key-retro_card_"] button[data-testid="stBaseButton-primary"] *,
[class*="st-key-retro_card_"] button[data-testid="stBaseButton-primaryFormSubmit"] * { color: var(--retro-ink) !important; }
[class*="st-key-retro_card_"] button[data-testid="stBaseButton-secondary"] {
  background: var(--retro-secondary);
  color: var(--retro-secondary-ink);
  box-shadow: 2px 2px 0 var(--retro-ink);
}
[class*="st-key-retro_card_"] button[data-testid="stBaseButton-secondary"]:hover {
  background: var(--retro-secondary-hover);
}
[class*="st-key-retro_card_"] button:focus-visible { outline: 3px solid #A05A1A; outline-offset: 3px; }
.st-key-retro_note {
  border-left: 5px solid var(--retro-yellow);
  background: #FFF0CF;
  border-radius: 12px;
  padding: .65rem 1rem;
  margin-bottom: 1rem;
}
.st-key-profile_header {
  margin: .2rem 0 1rem;
}
.st-key-profile_avatar_frame [data-testid="stImage"] img {
  width: 132px !important;
  height: 132px !important;
  aspect-ratio: 1 / 1;
  object-fit: cover;
  border: 2px solid var(--retro-ink);
  border-radius: 22px;
  box-shadow: 4px 4px 0 var(--retro-ink);
  background: #EBF3F6;
  display: block;
}
[class*="st-key-avatar_choice_"] [data-testid="stImage"] img {
  width: 100% !important;
  aspect-ratio: 1 / 1;
  object-fit: cover;
  border: 1.5px solid var(--retro-ink);
  border-radius: 12px;
  background: #EBF3F6;
  display: block;
}
button[data-testid="stBaseButton-primary"],
button[data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--retro-yellow) !important;
  border-color: var(--retro-ink) !important;
  color: var(--retro-ink) !important;
  box-shadow: 3px 3px 0 var(--retro-ink);
  font-weight: 700;
}
button[data-testid="stBaseButton-primary"] *,
button[data-testid="stBaseButton-primaryFormSubmit"] * { color: var(--retro-ink) !important; }
button[data-testid="stBaseButton-primary"]:hover,
button[data-testid="stBaseButton-primaryFormSubmit"]:hover { background: #FFD95D !important; transform: translate(-1px,-1px); box-shadow: 4px 4px 0 var(--retro-ink); }
button[data-testid="stBaseButton-primary"]:active,
button[data-testid="stBaseButton-primaryFormSubmit"]:active { transform: translate(2px,2px); box-shadow: 1px 1px 0 var(--retro-ink); }
button[data-testid="stBaseButton-secondary"],
button[data-testid="stBaseButton-secondaryFormSubmit"],
a[data-testid="stBaseLinkButton-secondary"] {
  background: var(--retro-secondary) !important;
  border-color: var(--retro-ink) !important;
  color: var(--retro-secondary-ink) !important;
  box-shadow: 2px 2px 0 var(--retro-ink);
  font-weight: 700;
  transition: transform .14s ease, box-shadow .14s ease, background-color .14s ease;
}
button[data-testid="stBaseButton-secondary"] *,
button[data-testid="stBaseButton-secondaryFormSubmit"] *,
a[data-testid="stBaseLinkButton-secondary"] * {
  color: var(--retro-secondary-ink) !important;
}
button[data-testid="stBaseButton-secondary"]:not(:disabled):hover,
button[data-testid="stBaseButton-secondaryFormSubmit"]:not(:disabled):hover,
a[data-testid="stBaseLinkButton-secondary"]:hover {
  background: var(--retro-secondary-hover) !important;
  transform: translate(-1px,-1px);
  box-shadow: 3px 3px 0 var(--retro-ink);
}
button[data-testid="stBaseButton-secondary"]:not(:disabled):active,
button[data-testid="stBaseButton-secondaryFormSubmit"]:not(:disabled):active,
a[data-testid="stBaseLinkButton-secondary"]:active {
  transform: translate(1px,1px);
  box-shadow: 1px 1px 0 var(--retro-ink);
}
button[data-testid="stBaseButton-secondary"]:disabled,
button[data-testid="stBaseButton-secondaryFormSubmit"]:disabled {
  background: #E6ECE9 !important;
  color: #696F6C !important;
  box-shadow: none;
}
@media (max-width: 700px) {
  .st-key-retro_hero, .st-key-retro_discover_hero {
    box-shadow: 3px 3px 0 var(--retro-ink); padding: 1rem;
  }
  .st-key-retro_discover_hero h1 { font-size: 2rem; }
  [class*="st-key-retro_card_"] { padding: .9rem 1rem 1.05rem; }
}
</style>""")


def asset(relative: str) -> Path:
    path = ASSETS / relative
    if not path.is_file():
        raise FileNotFoundError(f"Visual asset missing: {path}")
    return path
