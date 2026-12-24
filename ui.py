"""
ui.py — Shared look & components for the Hidden app shell.

Everything user-provided goes through esc() before it reaches st.html.

The one visual idea: a person is a backlit silhouette in front of night lights,
out of focus until you're linked, then sharp. The wordmark drifts out of focus the
same way. Colour means state: guava = press this, gold = tonight, rose = the quiz.
"""

import random
from html import escape

import streamlit as st

from matching import LIFESTYLE, INTENTS, STATUSES, HOSTING

_APP_CSS = """
<style>
/* No sidebar — navigation lives in the top bar */
section[data-testid="stSidebar"], div[data-testid="stSidebarCollapsedControl"],
button[data-testid="stExpandSidebarButton"] { display:none !important; }
section.main .block-container, div[data-testid="stMainBlockContainer"] {
  max-width: 560px !important; padding: 1rem 1.1rem 7.5rem !important;
}
/* Discover's grid uses the whole screen on a computer */
div[data-testid="stMainBlockContainer"]:has(.st-key-people) { max-width: 1060px !important; }
div[data-testid="stVerticalBlock"] { gap: .7rem !important; }
/* The transparent Streamlit header overlaps the top of the page (thanks to the
   short padding above), so let clicks fall through it to our own buttons.
   Its own toolbar controls stay clickable. */
header[data-testid="stHeader"], header[data-testid="stHeader"] div { pointer-events: none; }
header[data-testid="stHeader"] :is(button, a, [role="button"], [data-testid="stMainMenu"],
  [data-testid="stToolbarActions"] *, [data-testid="stAppDeployButton"] *) { pointer-events: auto; }

.hd { font-family:var(--font); color:var(--ink); }
.hd-num { font-variant-numeric: tabular-nums; }

/* ── Wordmark: sharp at the start, out of focus by the end ───── */
.hd-brand { display:inline-flex; font-family:var(--font); font-weight:800; font-size:25px; letter-spacing:-0.045em;
  line-height:1.15; color:var(--ink); }
.hd-brand span:nth-child(3) { filter:blur(.018em); } .hd-brand span:nth-child(4) { filter:blur(.04em); opacity:.95; }
.hd-brand span:nth-child(5) { filter:blur(.07em); opacity:.9; } .hd-brand span:nth-child(6) { filter:blur(.105em); opacity:.85; }
.hd-brand.xl { font-size:58px; }

/* ── Type ─────────────────────────────────────────────────────── */
.hd-title { font-family:var(--font); font-weight:800; font-size:var(--t-title);
  letter-spacing:-0.035em; line-height:1.1; color:var(--ink); margin:0 0 8px; }
.hd-sub   { font-family:var(--font); font-size:var(--t-body); color:var(--smoke); line-height:1.55; }
.hd-h3    { font-family:var(--font); font-weight:700; font-size:18px; letter-spacing:-0.015em;
  color:var(--ink); margin:22px 0 4px; }
.hd-h3 b  { color:var(--smoke); font-weight:600; margin-left:6px; }
.hd-note  { font-family:var(--font); font-size:13px; color:var(--dim); line-height:1.45; }
/* old class name, now a plain small label */
.hd-kicker { font-family:var(--font); font-size:13px; font-weight:500; color:var(--dim); }

/* ── A person: silhouette + night lights, out of focus until linked ── */
.hd-veil, .hd-avatar { position:relative; overflow:hidden; background:var(--p-bg); container-type:inline-size; isolation:isolate; }
.hd-veil { border-radius:var(--radius); aspect-ratio:4/5; }
.hd-veil.wide { aspect-ratio:1/1; max-height:440px; width:100%; }
.hd-avatar { flex-shrink:0; width:58px; height:58px; border-radius:50%; }
.hd-avatar.sm { width:50px; height:50px; }
.hd-scene { position:absolute; inset:-6%; filter:blur(4.6cqw); }
.lifted .hd-scene { filter:none; }
.lifting .hd-scene { animation:hd-focus 1.1s cubic-bezier(.3,0,.2,1) .25s both; }
@keyframes hd-focus { from { filter:blur(4.6cqw); } to { filter:blur(0); } }
.hd-scene i { position:absolute; display:block; }
.hd-lights { inset:0; background-image:var(--p-lights); }
.hd-body, .hd-head, .hd-hair { background:linear-gradient(100deg, var(--p-ink) 62%, var(--p-rim) 130%); }
.hd-body { left:12%; right:12%; bottom:-6%; height:40%; border-radius:48% 48% 0 0 / 72% 72% 0 0; }
.hd-head { left:36%; width:28%; bottom:29%; height:32%; border-radius:48% 48% 50% 50% / 44% 44% 56% 56%; }
.hd-hair { display:none; }
.a1 .hd-hair { display:block; left:28%; width:44%; bottom:37%; height:33%; border-radius:50%; }
.a2 .hd-hair { display:block; left:43%; width:14%; bottom:58%; height:11%; border-radius:50%; }
.a0 .hd-scene { transform:translateX(-7%) rotate(-2deg); } .a2 .hd-scene { transform:translateX(6%) rotate(2deg); }
.hd-veil.wide .hd-body { left:20%; right:20%; } .hd-veil.wide .hd-head { left:39%; width:22%; }
.hd-veil.wide.a1 .hd-hair { left:33%; width:34%; }
.hd-over { position:absolute; left:0; right:0; bottom:0; z-index:2; padding:48px 14px 13px; font-family:var(--font); color:#fff;
  background:linear-gradient(to top, rgba(14,7,16,.86) 18%, rgba(14,7,16,.55) 55%, transparent); }
.hd-tag { position:absolute; z-index:2; left:10px; top:10px; font-family:var(--font); font-size:12px; font-weight:700;
  padding:4px 10px; border-radius:99px; background:rgba(14,7,16,.72); color:#fff; line-height:1.3; }
.hd-tag.sodium { background:var(--sodium); color:var(--on-gold); }
.hd-tag.line { background:var(--guava); color:var(--on-guava); }

/* ── Grid tiles ───────────────────────────────────────────────── */
.hd-tile-name { font-family:var(--font); font-weight:700; font-size:17px; letter-spacing:-.01em; color:#fff;
  overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.hd-tile-name span { font-weight:500; margin-left:6px; opacity:.85; }
.hd-tile-meta { font-family:var(--font); font-size:13px; color:rgba(255,255,255,.82); display:flex;
  justify-content:space-between; gap:8px; font-variant-numeric:tabular-nums; white-space:nowrap; }
.hd-tile-meta b { color:#fff; font-weight:700; }
div.st-key-people { display:grid !important; grid-template-columns:repeat(auto-fill, minmax(min(158px, 44vw), 1fr)); gap:12px !important; }
div.st-key-people > div { width:auto !important; min-width:0; }

/* Tap targets: the real st.button lies invisibly over the whole tile or row */
div[class*="st-key-tap_"] { position:relative; }
div[class*="st-key-tap_"] div[data-testid="stElementContainer"]:has(> .stButton) {
  position:absolute !important; inset:0; margin:0 !important; width:auto !important; height:auto !important; z-index:3; }
div[class*="st-key-tap_"] .stButton, div[class*="st-key-tap_"] .stButton button {
  width:100% !important; height:100% !important; min-height:0 !important; }
div[class*="st-key-tap_"] .stButton button { background:transparent !important; border:0 !important; border-radius:var(--radius) !important; }
div[class*="st-key-tap_"] .stButton button * { opacity:0; }
div[class*="st-key-tap_"] .hd-veil, div[class*="st-key-tap_"] .hd-row { transition:transform .18s, background-color .18s; }
div[class*="st-key-tap_"]:active .hd-veil { transform:scale(.97); }
div[class*="st-key-tap_"]:hover .hd-row { background:var(--card); }

/* ── Chips ────────────────────────────────────────────────────── */
.hd-chips { display:flex; flex-wrap:wrap; gap:7px; margin:12px 0 4px; }
.hd-chip { font-family:var(--font); font-size:14px; font-weight:500; padding:6px 13px; border-radius:99px;
  background:var(--raised); color:var(--ink); white-space:nowrap; line-height:1.3; }
.hd-chip.sodium { background:var(--sodium); color:var(--on-gold); font-weight:700; }
.hd-chip.bulb { background:rgba(255,92,138,.18); color:var(--rose-ink); }
.hd-chip.quiet { background:var(--card); color:var(--smoke); }

/* ── Person header (profile view, requests) ───────────────────── */
.hd-who { display:flex; align-items:baseline; gap:9px; min-width:0; }
.hd-who .hd-title { margin:0; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; }
.hd-who .age { font-family:var(--font); font-size:24px; font-weight:500; opacity:.85; flex-shrink:0; }
.hd-meta { display:flex; flex-wrap:wrap; gap:4px 14px; font-family:var(--font); font-size:14px; color:var(--smoke);
  margin-top:4px; font-variant-numeric:tabular-nums; }
.hd-meta b, .hd-num b { color:var(--ink); font-weight:600; }
.hd-bio { font-family:var(--font); font-size:19px; font-weight:500; line-height:1.4; letter-spacing:-.01em; color:var(--ink); margin:16px 0 0; }
.hd-why { margin-top:18px; background:var(--card); border-radius:var(--radius); padding:16px 18px; }
.hd-why h4 { font-family:var(--font); font-size:13px; font-weight:600; color:var(--dim); margin:0 0 6px; }
.hd-why div { font-family:var(--font); font-size:15px; color:var(--ink); padding:3px 0; line-height:1.4; }

/* A note someone wrote you (requests, posts): it looks like the message it is */
.hd-post-quote { display:inline-block; max-width:100%; margin:4px 0; padding:11px 16px; background:var(--raised);
  border-radius:6px 20px 20px 20px; font-family:var(--font); font-size:17px; color:var(--ink); line-height:1.4; }
.hd-post-quote .hd-kicker { display:block; margin-bottom:2px; }

/* ── Entry screens (login, sign-up, intro): one calm column with a clear hero ── */
.hd-hero { margin:0 0 6px; }
.hd-crowd { position:relative; height:196px; margin:-1rem -1.1rem 0; overflow:hidden; container-type:inline-size;
  -webkit-mask-image:linear-gradient(#000 55%, transparent); mask-image:linear-gradient(#000 55%, transparent); }
.hd-crowd .hd-veil { position:absolute; width:46%; aspect-ratio:auto; height:112%; border-radius:0; top:0; background:none; overflow:visible; }
.hd-crowd .hd-veil:nth-child(1) { left:-6%; } .hd-crowd .hd-veil:nth-child(2) { left:27%; } .hd-crowd .hd-veil:nth-child(3) { right:-6%; }
.hd-crowd + .hd-brand { margin-top:-34px; position:relative; }
.hd-hero-line { font-family:var(--font); font-weight:700; font-size:var(--t-hero);
  letter-spacing:-0.035em; line-height:1.06; color:var(--ink); margin:10px 0 10px; }
.hd-hero-line em { font-style:normal; color:var(--guava); }
.hd-hero .hd-chips { margin:18px 0 0; }
.hd-step { font-family:var(--font); font-size:var(--t-small); font-weight:600; color:var(--smoke); margin-bottom:4px; }
.hd-divider { display:flex; align-items:center; gap:12px; margin:18px 0; font-family:var(--font);
  font-size:var(--t-small); color:var(--dim); }
.hd-divider::before, .hd-divider::after { content:""; flex:1; height:1px; background:var(--line); }

/* Dropdowns match the text fields */
div[data-baseweb="select"] > div { background:var(--field) !important; border:0 !important;
  border-radius:var(--radius-sm) !important; min-height:50px; box-shadow:none !important; }
div[data-baseweb="select"] > div:focus-within { border-color:var(--guava) !important; box-shadow:var(--focus) !important; }
div[data-baseweb="select"] span, div[data-baseweb="select"] div { color:var(--ink) !important; }
div[data-baseweb="popover"] ul { background:var(--raised) !important; border:1px solid var(--line) !important;
  border-radius:var(--radius-sm) !important; }
div[data-baseweb="popover"] li { font-family:var(--font) !important; font-size:15px !important; }
div[data-baseweb="popover"] li[aria-selected="true"], div[data-baseweb="popover"] li:hover { background:var(--card) !important; }

/* Primary actions get a little more presence */
.stButton button[kind="primary"] { min-height:52px !important; font-size:16px !important; }
.stButton button[kind="secondary"] { min-height:50px !important; }

.hd-row { display:flex; align-items:center; gap:14px; min-width:0; }
.hd-row .hd-title { font-size:18px; letter-spacing:-.015em; font-weight:700; margin:0; }
div[class*="st-key-tap_c"] .hd-row { padding:9px 10px; margin:0 -10px; border-radius:var(--radius); }
.hd-line { font-family:var(--font); font-size:15px; color:var(--smoke); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.hd-line.new { color:var(--ink); font-weight:600; }
.hd-dot { width:10px; height:10px; border-radius:50%; background:var(--guava); margin-left:auto; flex:none; }
.hd-rule { height:1px; background:var(--line); margin:4px 0; }
.hd-panel { background:var(--card); border-radius:var(--radius); padding:20px; }
.hd-panel.hot { background:color-mix(in srgb, var(--sodium) 16%, var(--card)); }
/* Cards that hold real buttons: a request, a post, a spot */
div[class*="st-key-card_"] { background:var(--card); border-radius:24px; padding:18px !important; }
/* The "free tonight" switch: turns gold when it's on */
div.st-key-freebar { background:var(--card); border-radius:var(--radius); padding:14px 16px !important; transition:background-color .25s; }
div.st-key-freebar label { width:100%; justify-content:space-between; flex-direction:row-reverse; }
div.st-key-freebar label p { font-size:16px !important; font-weight:600 !important; color:var(--ink) !important; }
div.st-key-freebar:has(input:checked) { background:var(--sodium); }
div.st-key-freebar:has(input:checked) :is(p, svg) { color:var(--on-gold) !important; }
div.st-key-freebar:has(input:checked) label > div:first-child { background:var(--on-gold) !important; }

/* Chat */
.hd-bubble { max-width:80%; padding:10px 15px; border-radius:20px; margin:3px 0;
  font-family:var(--font); font-size:16px; line-height:1.4; word-wrap:break-word; }
.hd-bubble.me   { margin-left:auto; background:var(--guava); color:var(--on-guava); border-bottom-right-radius:6px; }
.hd-bubble.them { margin-right:auto; background:var(--raised); color:var(--ink); border-bottom-left-radius:5px; }
.hd-bubble small { display:block; font-size:12px; opacity:.72; margin-top:1px; font-variant-numeric:tabular-nums; }

.hd-dots span { display:inline-block; width:6px; height:6px; margin:0 2px; border-radius:50%;
  background:var(--smoke); animation:hd-dot 1.4s infinite ease-in-out; }
.hd-dots span:nth-child(2){animation-delay:.2s} .hd-dots span:nth-child(3){animation-delay:.4s}
@keyframes hd-dot { 0%,80%,100%{opacity:.2} 40%{opacity:1} }

/* Side-by-side button rows that stay side by side on phones */
div.st-key-swipe div[data-testid="stHorizontalBlock"],
div[class*="st-key-mrow_"] div[data-testid="stHorizontalBlock"],
div[class*="st-key-qrow_"] div[data-testid="stHorizontalBlock"] { flex-wrap:nowrap !important; gap:8px !important; }
div[class*="st-key-qrow_"] div[data-testid="stColumn"] { min-width:0 !important; }
div[class*="st-key-qrow_"] div[data-testid="stColumn"]:last-child { flex:0 0 52px !important; }
div[class*="st-key-mrow_"] div[data-testid="stColumn"] { min-width:0 !important; }

/* Quiz nudge on Discover */
div.st-key-qnudge { background:rgba(255,92,138,.14); border-radius:var(--radius); padding:12px 12px 12px 16px !important; }
div.st-key-qnudge div[data-testid="stHorizontalBlock"] { flex-wrap:nowrap !important; gap:10px !important; }
div.st-key-qnudge div[data-testid="stColumn"] { min-width:0 !important; }
div.st-key-qnudge div[data-testid="stColumn"]:last-child { flex:0 0 112px !important; }
/* Two form fields side by side on phones too */
div[class*="st-key-pair_"] div[data-testid="stHorizontalBlock"] { flex-wrap:nowrap !important; gap:10px !important; }
div[class*="st-key-pair_"] div[data-testid="stColumn"] { min-width:0 !important; flex:1 1 0 !important; }

/* ── Tab bar: fixed to the bottom, like an app ────────────────── */
div.st-key-nav { position:fixed !important; z-index:9990; left:0; right:0; bottom:0; width:100% !important; margin:0 !important;
  background:rgba(27,20,32,.94); -webkit-backdrop-filter:blur(16px); backdrop-filter:blur(16px);
  padding:6px 10px calc(6px + env(safe-area-inset-bottom)); border-top:1px solid var(--line); }
div.st-key-nav div[data-testid="stButtonGroup"] { width:100% !important; max-width:520px; margin:0 auto; }
div.st-key-nav div[data-testid="stButtonGroup"] > div { display:flex !important; flex-wrap:nowrap !important; width:100% !important; gap:0; }
div.st-key-nav div[data-testid="stButtonGroup"] button { flex:1 1 0 !important; min-width:0 !important; min-height:54px !important;
  padding:4px 2px !important; border:0 !important; border-radius:16px !important; background:transparent !important;
  color:var(--dim) !important; box-shadow:none !important; }
div.st-key-nav button p { position:relative; display:flex !important; flex-direction:column; align-items:center; gap:3px;
  font-size:12px !important; line-height:1.2 !important; font-weight:600 !important; color:inherit !important; }
div.st-key-nav button p span[data-testid="stIconMaterial"] { font-size:25px !important; line-height:1 !important; }
div.st-key-nav div[data-testid="stButtonGroup"] button[aria-checked="true"],
div.st-key-nav div[data-testid="stButtonGroup"] button[aria-checked="true"] * { color:var(--guava) !important; background:transparent !important; }
@media (min-width:700px) {
  div.st-key-nav { left:50%; right:auto; transform:translateX(-50%); bottom:18px; width:440px !important; border:0; border-radius:26px;
    padding:6px 10px; box-shadow:0 18px 50px -12px rgba(0,0,0,.7); }
}

/* Other segmented controls: one soft track, the chosen part lit */
div[data-testid="stButtonGroup"]:not(.st-key-nav *) > div { background:var(--card); border-radius:99px; padding:4px; gap:2px !important; }
div[data-testid="stButtonGroup"]:not(.st-key-nav *) button { border-radius:99px !important; min-height:42px !important; }
.st-key-disc_mode button { font-size:15px !important; }
div[data-testid="stButtonGroup"] button { font-weight:600 !important; background:transparent !important;
  color:var(--smoke) !important; border-color:transparent !important; }
div[data-testid="stButtonGroup"] button * { color:inherit !important; }
div[data-testid="stButtonGroup"] button[kind="segmented_controlActive"],
div[data-testid="stButtonGroup"] button[aria-checked="true"] {
  background:var(--ink) !important; color:var(--night) !important; border-color:transparent !important; }

/* Tertiary buttons read as quiet text links */
.stButton button[kind="tertiary"] {
  background:transparent !important; border:0 !important; box-shadow:none !important; min-height:0 !important;
  color:var(--ink) !important; font-size:15px !important; font-weight:600 !important; padding:4px 0 !important; }
.stButton button[kind="tertiary"] * { color:var(--ink) !important; }
.stButton button[kind="tertiary"]:hover { text-decoration:underline; }

/* Discover: the quiet report link sits under the card */
div.st-key-disc_report .stButton button[kind="tertiary"],
div.st-key-disc_report .stButton button[kind="tertiary"] * { color:var(--dim) !important; font-size:14px !important;
  font-weight:500 !important; }

.hd-name { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; min-width:0; }

/* Tabs (Me): the lit tab is ink, like the nav, not amber */
div[data-baseweb="tab-highlight"] { background:var(--ink) !important; }
button[role="tab"] p { font-weight:600 !important; color:var(--smoke) !important; }
button[role="tab"][aria-selected="true"] p { color:var(--ink) !important; }
</style>
"""

# Night lights per person: (background, silhouette, light 1, light 2)
_TINTS = [
    ("#101722", "#04070c", "#38e0ff", "#ff3d8b"),   # cyan + magenta
    ("#1a1020", "#0a050e", "#a66bff", "#38e0ff"),   # violet + cyan
    ("#1c0f17", "#0c0509", "#ff3d8b", "#a66bff"),   # magenta + violet
    ("#0c1a1a", "#030d0d", "#2ff0d0", "#38e0ff"),   # aqua + cyan
    ("#101522", "#04060c", "#5b8cff", "#ff3d8b"),   # blue + magenta
    ("#1a111c", "#0a050b", "#c86bff", "#ff5ca0"),   # purple + pink
]


def esc(v) -> str:
    return escape("" if v is None else str(v))


def inject_app_css():
    """Call once per run, from app.main()."""
    st.html(_APP_CSS)


def _tint(uid) -> str:
    """This person's colours and scattered lights. Same id, same picture, every time."""
    n = int(uid or 0)
    bg, dark, l1, l2 = _TINTS[n % len(_TINTS)]
    rng = random.Random(n * 7919 + 13)
    discs = []
    for k in range(9):
        x, y, r = rng.randint(2, 98), rng.randint(2, 72), rng.randint(5, 15)
        alpha = rng.choice(["55", "80", "b0", "e0"])
        colour = (l1 if k % 3 else l2) + alpha
        discs.append(f"radial-gradient(circle at {x}% {y}%, {colour} 0 {r}cqw, transparent {r + .6:.1f}cqw)")
    return f"--p-bg:{bg};--p-ink:{dark};--p-rim:{l1};--p-lights:{','.join(discs)};"


_SCENE = ('<div class="hd-scene"><i class="hd-lights"></i><i class="hd-hair"></i><i class="hd-head"></i>'
          '<i class="hd-body"></i></div>')


def veil(name: str, uid: int = 0, *, lifted: bool = False, lifting: bool = False, hot: bool = False,
         tag: str = "", tag_kind: str = "", wide: bool = False, over: str = "") -> str:
    """A person's picture, out of focus until you're linked. `over` is trusted HTML laid over the bottom."""
    cls = f"hd-veil a{int(uid or 0) % 3}" + (" wide" if wide else "") + (" lifted" if lifted else "") \
        + (" lifting" if lifting else "")
    tag_html = f'<span class="hd-tag {tag_kind}">{esc(tag)}</span>' if tag else ""
    over_html = f'<div class="hd-over">{over}</div>' if over else ""
    return f'<div class="{cls}" style="{_tint(uid)}">{_SCENE}{tag_html}{over_html}</div>'


def tile_text(name: str, age, where: str, score) -> str:
    return (f'<div class="hd-tile-name">{esc(name)}<span>{esc(age)}</span></div>'
            f'<div class="hd-tile-meta"><span>{esc(where)}</span><b>{int(score)}%</b></div>')


def avatar(name: str, uid: int = 0, small: bool = False, lifted: bool = False, lifting: bool = False) -> str:
    cls = f"hd-avatar a{int(uid or 0) % 3}" + (" sm" if small else "") + (" lifted" if lifted else "") \
        + (" lifting" if lifting else "")
    return f'<div class="{cls}" style="{_tint(uid)}" aria-hidden="true">{_SCENE}</div>'


def crowd() -> str:
    """The entry screens' picture: three people, all still out of focus."""
    return f'<div class="hd-crowd" aria-hidden="true">{veil("", 3)}{veil("", 7)}{veil("", 5)}</div>'


def wordmark(xl: bool = False, word: str = "hidden") -> str:
    letters = "".join(f"<span>{esc(ch)}</span>" for ch in word)
    return f'<div class="hd-brand{" xl" if xl else ""}" role="img" aria-label="{esc(word.title())}">{letters}</div>'


def header(kicker: str, title: str, sub: str = ""):
    """Page title. `kicker` is kept for old callers but no longer shown."""
    st.html(f'<div style="margin:2px 0 4px;"><div class="hd-title">{esc(title)}</div>'
            + (f'<div class="hd-sub">{esc(sub)}</div>' if sub else "") + "</div>")


def section(title: str, count: int | None = None):
    st.html(f'<div class="hd-h3">{esc(title)}{f"<b>{int(count)}</b>" if count else ""}</div>')


def empty_state(icon: str, title: str, sub: str = ""):
    """`icon` is kept for old callers but no longer shown."""
    st.html(f'<div style="padding:14px 0 6px;">'
            f'<div class="hd-title" style="font-size:24px;">{esc(title)}</div>'
            f'<div class="hd-sub">{esc(sub)}</div></div>')


def waiting(text: str):
    st.html(f'<div style="padding:28px 0;">'
            f'<div class="hd-dots" style="margin-bottom:10px;"><span></span><span></span><span></span></div>'
            f'<div class="hd-sub">{esc(text)}</div></div>')


def intent_chips(intents) -> str:
    return "".join(f'<span class="hd-chip">{esc(INTENTS[i])}</span>' for i in intents if i in INTENTS)


def setup_chips(profile: dict, free_tonight: bool = False) -> str:
    """Free tonight / single-couple-open / host-travel chips."""
    out = []
    if free_tonight:
        out.append('<span class="hd-chip sodium">Free tonight</span>')
    if profile.get("status") in STATUSES:
        out.append(f'<span class="hd-chip">{esc(STATUSES[profile["status"]])}</span>')
    if profile.get("hosting") in HOSTING:
        out.append(f'<span class="hd-chip">{esc(HOSTING[profile["hosting"]])}</span>')
    return "".join(out)


def lifestyle_chips(profile: dict) -> str:
    out = []
    for key, (label, opts) in LIFESTYLE.items():
        v = profile.get(key)
        if v is None:
            continue
        out.append(f'<span class="hd-chip quiet">{esc(label)}: {esc(opts[int(v)].lower())}</span>')
    return "".join(out)


def score_ring(score: int) -> str:
    """Heat as plain words. (Was a ring; the name stays for old callers.)"""
    return f'<span class="hd-num"><b>{int(score)}%</b> heat</span>'


def open_quiz(return_to: str):
    """Jump to the full-screen quiz; its exit button brings you back here."""
    st.session_state._quiz_return = return_to
    st.session_state.tab = "quiz"
    st.rerun()


def invite_link() -> str:
    from config import APP_URL
    return APP_URL
