"""
Pages/admin.py — Reports and bans (shown inside the Me tab, only to admins).

Admins are the usernames listed in the ADMIN_USERS secret, comma-separated:
    ADMIN_USERS = "your_username"
"""

import streamlit as st

import matching
import social_db
from ui import esc


def _bar_row(label: str, pct: int, color: str = "var(--guava)") -> str:
    return (f'<div style="display:flex;align-items:center;gap:10px;margin:3px 0;font-family:var(--font);">'
            f'<div style="flex:0 0 150px;font-size:13px;color:var(--smoke);overflow:hidden;'
            f'text-overflow:ellipsis;white-space:nowrap;">{esc(label)}</div>'
            f'<div style="flex:1;height:10px;border-radius:6px;background:var(--raised);overflow:hidden;">'
            f'<div style="width:{max(0,min(100,pct))}%;height:100%;background:{color};"></div></div>'
            f'<div style="flex:0 0 38px;text-align:right;font-size:13px;color:var(--ink);'
            f'font-variant-numeric:tabular-nums;">{int(pct)}%</div></div>')


# Warm → cool, mapping each answer level. Watching/being-watched language stays
# aggregate: these are shares of all quiz-takers, never a list of people.
_LEVEL_LABELS = [
    (matching.STRONG,         "Strong",        "var(--guava)"),
    (matching.INTERESTED,     "Into it",       "var(--guava-hi)"),
    (matching.CURIOUS,        "Curious",       "var(--sodium)"),
    (matching.NOT_INTERESTED, "Not for me",    "var(--dim)"),
    (matching.NOT_ASSESSED,   "Didn't answer", "var(--line)"),
]


def analytics_page():
    a = social_db.quiz_analytics()
    st.html('<div class="hd-sub" style="margin-bottom:12px;">Aggregate, anonymous. '
            'No names, no individual answers — just how your whole user base trends. '
            f'Breakdowns stay hidden until at least {a.get("floor", 20)} people have '
            'taken the quiz, so a percentage can never point at one person.</div>')

    c1, c2, c3 = st.columns(3)
    c1.metric("Users", a.get("total_users", 0))
    c2.metric("Quiz takers", a.get("quiz_takers", 0))
    c3.metric("Completion", f'{a.get("completion_rate", 0)}%')

    if a.get("suppressed"):
        st.info(f"Fewer than {a.get('floor', 20)} people have taken the quiz, so "
                "detailed breakdowns are hidden to protect individuals. They'll "
                "appear automatically once there's enough data.")
        return

    # Archetypes
    st.html('<div class="hd-h3">Openness archetypes</div>')
    takers = max(1, a.get("quiz_takers", 1))
    for name, cnt in a.get("archetypes", []):
        st.html(_bar_row(name, round(cnt / takers * 100), "var(--sodium)"))

    # Openness histogram
    st.html('<div class="hd-h3">Openness spread</div>')
    hist = a.get("openness_hist", [])
    mx = max(hist) if hist else 0
    for i, cnt in enumerate(hist):
        st.html(_bar_row(f"{i*10}–{i*10+9}%", round(cnt / mx * 100) if mx else 0, "var(--guava)"))
    if a.get("openness_median") is not None:
        st.caption(f"Median openness: {a['openness_median']}%")

    # Preference prevalence
    st.html('<div class="hd-h3">What your users are into</div>'
            '<div class="hd-sub" style="margin-bottom:8px;">Share of all quiz-takers at '
            'each answer level, per hidden-desire signal. Fantasy, not willingness.</div>')
    prev = a.get("prevalence", {})
    for sig, label in matching.DESIRE_LABELS.items():
        if sig not in prev:
            continue
        counts = prev[sig]
        st.html(f'<div style="font-family:var(--font);font-weight:700;font-size:15px;'
                f'color:var(--ink);margin:14px 0 4px;">{esc(label)}</div>')
        for lvl, lvl_label, color in _LEVEL_LABELS:
            if lvl in counts:
                st.html(_bar_row(lvl_label, counts[lvl], color))


def is_admin(user: dict | None) -> bool:
    try:
        raw = st.secrets.get("ADMIN_USERS", "")
    except Exception:
        raw = ""
    names = {n.strip().lower() for n in str(raw).split(",") if n.strip()}
    return bool(user) and (user.get("username") or "").lower() in names


def _when(v) -> str:
    return str(v)[:16] if v else ""


def _evidence(chat: list, reported: str):
    lines = "".join(
        f'<div class="hd-bubble {"them" if msg.get("from") == "reported" else "me"}">{esc(msg.get("body"))}'
        f'<small>{esc(reported if msg.get("from") == "reported" else "reporter")} · {esc(_when(msg.get("at")))}'
        f'</small></div>' for msg in chat)
    st.html(f'<div style="display:flex;flex-direction:column;max-height:320px;overflow-y:auto;">{lines}</div>')


def _person(uid: int, p: dict):
    n = len(p["reports"])
    extra = f" · {p['all_time']} all time" if p["all_time"] > n else ""
    with st.container(border=True):
        st.html(f'<div class="hd-title" style="font-size:26px;margin:0;">{esc(p["username"])}</div>'
                f'<div class="hd-kicker">{n} open report{"s" if n != 1 else ""}{extra} · '
                f'joined {esc(_when(p["joined"])[:10])}</div>')
        for r in p["reports"]:
            st.html(f'<div class="hd-sub" style="margin-top:10px;"><b style="color:var(--text);">'
                    f'{esc(r["reason"])}</b> · from {esc(r["reporter"] or "a deleted account")} · '
                    f'{esc(_when(r["created_at"]))}</div>'
                    + (f'<div class="hd-sub" style="color:var(--text);">“{esc(r["details"])}”</div>'
                       if r.get("details") else ""))
            if r["evidence"]:
                with st.expander(f"Their chat ({len(r['evidence'])} messages)"):
                    _evidence(r["evidence"], p["username"])
        c1, c2 = st.columns(2)
        with c1:
            if st.button("Ban", type="primary", use_container_width=True, key=f"ban_{p['user_id']}"):
                reasons = ", ".join(sorted({r["reason"] for r in p["reports"]}))
                if social_db.ban_user(p["user_id"], uid, reasons):
                    st.toast(f"Banned {p['username']}")
                    st.rerun()
                else:
                    st.error("Couldn't ban. Try again.")
        with c2:
            if st.button("Dismiss", use_container_width=True, key=f"dismiss_{p['user_id']}"):
                social_db.dismiss_reports(p["user_id"])
                st.rerun()


def admin_page(uid: int):
    people = social_db.open_reports()
    st.html('<div class="hd-sub" style="margin-bottom:10px;">Reports from Discover and matches. '
            'Banning someone logs them out, stops them logging in, and hides them from everyone. '
            'Dismiss clears the reports and leaves them as they are.</div>')
    if not people:
        st.caption("No open reports.")
    for p in people:
        _person(uid, p)

    bans = social_db.load_bans()
    st.html('<div class="hd-h3">Banned</div>')
    if not bans:
        st.caption("Nobody is banned.")
    for b in bans:
        c1, c2 = st.columns([4, 1.4], vertical_alignment="center")
        with c1:
            st.html(f'<div class="hd-sub" style="color:var(--text);">{esc(b["username"])}</div>'
                    f'<div class="hd-kicker">{esc(b["reason"] or "")} · {esc(_when(b["created_at"])[:10])}</div>')
        with c2:
            if st.button("Unban", use_container_width=True, key=f"unban_{b['user_id']}"):
                social_db.unban_user(b["user_id"])
                st.rerun()
