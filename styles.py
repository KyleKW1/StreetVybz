# styles.py — Hidden base styles
# CSS is injected at most once per Streamlit rerun.
# Call apply_custom_styles() / inject_page_css() as many times as you like —
# only the first call in each render cycle actually writes to the DOM.
#
# Most widget styling (colours, radius, font) now comes from the theme in
# .streamlit/config.toml. This file only covers what the theme can't.

import streamlit as st

_BASE_CSS = """
<style>
@import url("https://fonts.googleapis.com/css2?family=Rethink+Sans:ital,wght@0,400..800;1,400..800&display=swap");
:root {
  /* Hidden: a warm night, not a black screen. Guava = the thing to press,
     gold = tonight, rose = the quiz and what you're into. */
  --night:#070709; --surface:#0e1016; --card:#12141c; --raised:#1b1e28; --line:#262a36;
  --ink:#eef0f5; --smoke:#9aa3b4; --dim:#7e8596;
  --guava:#38e0ff; --guava-hi:#6ae9ff; --on-guava:#042027;
  --sodium:#ff3d8b; --on-gold:#2a0714; --bulb:#a66bff; --rose-ink:#c9a6ff;
  --font:'Rethink Sans', system-ui, -apple-system, 'Segoe UI', sans-serif;

  /* Old names, still used by inline styles across the pages */
  --bg:var(--night); --border:var(--line); --text:var(--ink); --soft:var(--smoke); --muted:var(--dim);
  --lime:var(--sodium); --amber:var(--sodium); --magenta:var(--bulb); --cyan:var(--smoke);

  --radius: 20px;
  --radius-sm: 14px;
  --radius-lg: 24px;
  --field: #221a27;          /* inputs sit a step above the page */
  --focus: 0 0 0 3px rgba(255,107,87,.28);
  --shadow: 0 1px 0 rgba(255,255,255,.04) inset, 0 12px 32px -18px rgba(0,0,0,.9);
  /* type scale */
  --t-hero: clamp(34px, 9vw, 46px);
  --t-title: 30px;
  --t-body: 15px;
  --t-small: 13px;
}

* { box-sizing: border-box; }

.stApp, .stApp button, .stApp input, .stApp textarea, .stMarkdown, .stMarkdown p {
  font-family: var(--font) !important;
}
.stApp { background: var(--night) !important; color: var(--ink) !important; }
section.main .block-container { padding-bottom: 3rem !important; }

/* ── Buttons: sentence case, no glow ───────────────────────────── */
.stButton button, .stDownloadButton button, .stFormSubmitButton button {
  font-weight: 600 !important; font-size: 15px !important; letter-spacing: 0 !important;
  text-transform: none !important; box-shadow: none !important;
  min-height: 46px; transition: background-color .15s, border-color .15s, color .15s !important;
}
.stButton button[kind="secondary"], .stDownloadButton button, .stFormSubmitButton button {
  background: var(--raised) !important; color: var(--ink) !important; border: 1px solid transparent !important;
}
.stButton button[kind="secondary"] *, .stDownloadButton button *, .stFormSubmitButton button * {
  color: inherit !important;
}
.stButton button[kind="secondary"]:hover, .stDownloadButton button:hover,
.stFormSubmitButton button:hover { border-color: var(--smoke) !important; color: var(--ink) !important; }
.stButton button[kind="primary"] {
  background: var(--guava) !important; border-color: var(--guava) !important; color: var(--on-guava) !important;
}
.stButton button[kind="primary"] * { color: var(--on-guava) !important; font-weight: 700 !important; }
.stButton button[kind="primary"]:hover { background: var(--guava-hi) !important; border-color: var(--guava-hi) !important; }
.stButton button:disabled { opacity: .5 !important; }
.stButton button[kind="primary"]:disabled { opacity: 1 !important; background: var(--raised) !important;
  border-color: var(--raised) !important; }
.stButton button[kind="primary"]:disabled * { color: var(--dim) !important; }
.stButton button:focus-visible { outline: 2px solid var(--ink) !important; outline-offset: 2px !important; }

/* ── Inputs ───────────────────────────────────────────────────── */
.stTextInput input, .stTextArea textarea, .stNumberInput input {
  font-size: 16px !important;   /* 16px stops iOS zooming into the field */
  background: var(--field) !important; border-radius: var(--radius-sm) !important;
  border: 0 !important; padding: 13px 15px !important;
  transition: border-color .15s, box-shadow .15s !important;
}
.stTextInput input:focus, .stTextArea textarea:focus, .stNumberInput input:focus {
  border-color: var(--guava) !important; box-shadow: var(--focus) !important; outline: none !important;
}
.stTextInput input::placeholder, .stTextArea textarea::placeholder { color: var(--dim) !important; opacity: 1; }
[data-testid="stWidgetLabel"] p { font-size: 14px !important; color: var(--smoke) !important; font-weight: 500 !important; }

/* ── Markdown / captions ──────────────────────────────────────── */
.stMarkdown p, div[data-testid="stMarkdownContainer"] p { color: var(--smoke); }
div[data-testid="stCaptionContainer"], .stCaption { color: var(--dim) !important; font-size: 13px !important; }

/* ── Alerts: quiet, no coloured slabs ─────────────────────────── */
div[data-testid="stAlert"] > div { background: var(--card) !important; border: 1px solid var(--line) !important; }
div[data-testid="stAlert"] p { color: var(--ink) !important; }

/* ── Toast ────────────────────────────────────────────────────── */
div[data-testid="stToast"] { background: var(--raised) !important; border: 1px solid var(--line) !important;
  color: var(--ink) !important; font-size: 14px !important; }

/* ── Expander ─────────────────────────────────────────────────── */
div[data-testid="stExpander"] details { border-color: var(--line) !important; }
div[data-testid="stExpander"] summary p { color: var(--smoke) !important; font-size: 14px !important; }

/* ── Scrollbar ────────────────────────────────────────────────── */
::-webkit-scrollbar { width: 5px; }
::-webkit-scrollbar-track { background: var(--night); }
::-webkit-scrollbar-thumb { background: var(--line); border-radius: 99px; }

/* ── Hide Streamlit chrome ────────────────────────────────────── */
#MainMenu { visibility: hidden; }
footer    { visibility: hidden; }
header[data-testid="stHeader"] { background: transparent !important; }

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; }
}
</style>
"""


def apply_custom_styles():
    """
    Inject base CSS. Safe to call multiple times per render —
    only actually writes to the DOM once per Streamlit rerun.
    """
    if not st.session_state.get("_vv_css_injected"):
        st.session_state["_vv_css_injected"] = True
        st.html(_BASE_CSS)


def inject_page_css():
    """Alias used by individual pages — same deduplication guard applies."""
    apply_custom_styles()


def reset_css_flag():
    """
    Call this at the very top of main() so CSS re-injects on every full rerun.
    Without this, navigating between pages would skip the CSS after the first render.
    """
    st.session_state["_vv_css_injected"] = False
