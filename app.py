"""
app.py — Hidden main entry point.

Link-ups, not dating. Four tabs: Discover (grid + tonight posts) · Links
(requests + chats) · Tonight (secret — unlocks at your first link) · Me.
New accounts see a short "How Hidden works" walkthrough (Pages/intro.py) before setup.
"""

from datetime import date

import streamlit as st

st.set_page_config(
    page_title="Hidden",
    page_icon=":material/visibility_off:",
    layout="centered",
    initial_sidebar_state="collapsed",
)

import social_db
from matching import is_adult
from styles import apply_custom_styles, inject_page_css, reset_css_flag
from ui import inject_app_css

reset_css_flag()
apply_custom_styles()
inject_app_css()


def is_authenticated() -> bool:
    return bool(st.session_state.get("authenticated") and st.session_state.get("user"))


# ─── NAVIGATION ──────────────────────────────────────────────────────────────

TABS = ["discover", "matches", "tonight", "me"]


def _on_nav():
    st.session_state.tab = st.session_state.nav
    if st.session_state.nav != "matches":
        st.session_state.pop("open_match", None)


def _nav(uid: int) -> str:
    """Wordmark + pill bar. Returns the selected tab."""
    from Pages.matches import needs_action
    from Pages.tonight import is_unlocked
    from ui import wordmark

    todo = needs_action(uid)
    unlocked = is_unlocked(uid)
    labels = {"discover": "Discover", "matches": "Links", "tonight": "Tonight", "me": "Me"}

    def _label(tab: str) -> str:
        if tab == "tonight" and not unlocked:
            return "🔒 Tonight"
        return labels[tab]

    current = st.session_state.get("tab", "discover")
    if current not in TABS:
        current = "discover"
    # Clicks update `tab` via _on_nav before this runs; anything still out of sync
    # is a programmatic change (e.g. "Open chat"), so move the pill to match.
    if st.session_state.get("nav") != current:
        st.session_state.nav = current

    # Requests waiting on you: a sodium count on Links. Locked Tonight: the label sits behind the tint.
    extra = ""
    if todo:
        extra += ('div.st-key-nav button:nth-child(2) p::after { content:"%d"; display:inline-block; margin-left:6px;'
                  ' min-width:18px; padding:0 5px; border-radius:99px; background:var(--sodium); color:#000;'
                  ' font-size:12px; line-height:18px; font-weight:700; }' % int(todo))
    st.html(f'<div style="margin:2px 0 12px;">{wordmark()}</div>' + (f"<style>{extra}</style>" if extra else ""))
    st.segmented_control("Navigate", TABS, format_func=_label, key="nav", on_change=_on_nav,
                         label_visibility="collapsed", required=True, width="stretch")
    st.html("<div style='height:4px'></div>")
    return current


def _render_tab(tab: str):
    if tab == "matches":
        from Pages.matches import matches_page; matches_page()
    elif tab == "tonight":
        from Pages.tonight import tonight_page; tonight_page()
    elif tab == "me":
        from Pages.me import me_page; me_page()
    else:
        from Pages.discover import discover_page; discover_page()


# ─── AUTH PAGES ──────────────────────────────────────────────────────────────

def _render_auth():
    inject_page_css()
    # Handle reset token in URL before rendering auth pages
    try:
        from password_reset import handle_reset_token_from_url
        handle_reset_token_from_url()
    except Exception:
        pass

    page = st.session_state.get("page", "login")
    if page == "login":
        _login_page()
    elif page == "register":
        _register_page()
    elif page == "forgot":
        _forgot_page()
    elif page == "intro":
        from Pages.intro import intro_page
        intro_page(logged_in=False)
    elif page == "reset_password":
        try:
            from password_reset import reset_password_page
            reset_password_page()
        except Exception as e:
            st.error(f"Reset page error: {e}")
            st.session_state.page = "login"
            st.rerun()


def _login_page():
    from ui import wordmark
    st.html(f"""
<div class="hd-hero">
  {wordmark(xl=True)}
  <div class="hd-hero-line">Meet up tonight with people who <em>want the same.</em></div>
  <div class="hd-sub">Say what you're after. Link only when you both say yes.</div>
  <div class="hd-chips"><span class="hd-chip">18+ only</span><span class="hd-chip">Nearby</span><span class="hd-chip">Mutual yes</span></div>
</div>
""")
    _, c, _ = st.columns([1, 2, 1])
    with c:
        st.html('<div class="hd-divider" style="margin-top:28px;">Log in</div>')
        username = st.text_input("Username or email", key="login_username", placeholder="your_username")
        password = st.text_input("Password", type="password", key="login_password")
        st.html("<div style='height:6px'></div>")
        if st.button("Log in", type="primary", use_container_width=True, key="login_btn"):
            if not username or not password:
                st.error("Enter username and password.")
            else:
                try:
                    from auth import authenticate_user
                    success, user = authenticate_user(username.strip(), password)
                    if success and user:
                        st.session_state.authenticated = True
                        st.session_state.user          = user
                        st.session_state.tab           = "discover"
                        from auth import remember_session
                        remember_session()
                        st.rerun()
                    elif user == "locked":
                        st.error("Too many failed attempts. Try again in 10 minutes.")
                    elif user == "banned":
                        st.error("This account has been suspended for breaking Hidden's rules.")
                    else:
                        st.error("Wrong username or password.")
                except Exception as e:
                    st.error(f"Login error: {e}")
        st.html('<div class="hd-divider">New here?</div>')
        if st.button("Create an account", use_container_width=True, key="go_register"):
            st.session_state.page = "register"; st.rerun()
        if st.button("Forgot your password?", key="go_forgot", type="tertiary"):
            st.session_state.page = "forgot"; st.rerun()
        if st.button("How Hidden works", key="go_intro", type="tertiary"):
            from Pages.intro import open_intro
            open_intro("login", logged_in=False)


def _register_page():
    from ui import wordmark
    st.html(f"""
<div class="hd-hero" style="margin-top:20px;">
  {wordmark()}
  <div class="hd-step" style="margin-top:28px;">Step 1 of 2</div>
  <div class="hd-title">Create your account</div>
  <div class="hd-sub">Your username is the only thing people see until you link.</div>
</div>
""")
    _, c, _ = st.columns([1, 2, 1])
    with c:
        username = st.text_input("Username",         key="reg_username")
        email    = st.text_input("Email",            key="reg_email")
        pw       = st.text_input("Password",         type="password", key="reg_pw")
        pw2      = st.text_input("Confirm password", type="password", key="reg_pw2")
        birthday = st.date_input("Birthday", value=None, key="reg_bd", format="DD/MM/YYYY",
                                 min_value=date(date.today().year - 100, 1, 1), max_value=date.today(),
                                 help="Hidden is 18+ only.")
        if st.button("Create account", type="primary", use_container_width=True, key="reg_btn"):
            from auth import validate_password, validate_username, validate_email as _ve, hash_password
            import database as db
            import secrets as _secrets

            ok_pw, pw_msg = validate_password(pw)
            if not username.strip():
                st.error("Enter a username.")
            elif not validate_username(username):
                st.error("Usernames are 3–32 letters, numbers or underscores (no spaces).")
            elif not _ve(email.strip()):
                st.error("That email doesn't look right.")
            elif not ok_pw:
                st.error(pw_msg)
            elif pw != pw2:
                st.error("Passwords don't match.")
            elif not birthday:
                st.error("Add your birthday.")
            elif not is_adult(birthday):
                st.error("Hidden is for people 18 and over.")
            else:
                try:
                    # create_user now returns (uid, status_code)
                    uid, status = db.create_user(
                        username.strip(), email.strip(), hash_password(pw)
                    )
                    if status == db.CREATE_USER_OK:
                        user  = db.get_user_by_id(uid)
                        token = _secrets.token_urlsafe(32)
                        try:
                            created = db.create_session_token(uid, token)
                        except Exception:
                            created = False
                        if not created:
                            social_db.save_profile(uid, {"birthdate": birthday})
                            st.success("Account created. Log in to continue.")
                            st.stop()
                        social_db.save_profile(uid, {"birthdate": birthday})
                        st.session_state.session_token = token
                        st.session_state.authenticated = True
                        st.session_state.user          = user
                        st.session_state.tab           = "intro"      # walkthrough, then setup
                        st.session_state._intro_return = "setup"
                        from auth import remember_session
                        remember_session()
                        st.rerun()
                    elif status == db.CREATE_USER_DUP_USERNAME:
                        st.error("That username is taken. Try another.")
                    elif status == db.CREATE_USER_DUP_EMAIL:
                        st.error("An account with that email already exists. Try logging in.")
                    else:
                        st.error("Couldn't create your account. Try again.")
                except Exception as e:
                    st.error(f"Registration error: {e}")

        if st.button("Back to log in", key="reg_back", type="tertiary"):
            st.session_state.page = "login"; st.rerun()


def _forgot_page():
    inject_page_css()
    # Delegate entirely to password_reset.py which has the real implementation
    try:
        from password_reset import forgot_password_page
        forgot_password_page()
    except Exception as e:
        st.error(f"Password reset error: {e}")
        if st.button("Back to log in"):
            st.session_state.page = "login"
            st.rerun()


@st.cache_resource(show_spinner=False)
def _schema_ready() -> bool:
    """Create missing tables once per server process, not once per visitor.

    Raises while the database is unreachable so the failure isn't cached and
    the next run tries again.
    """
    import database as db
    probe = db.create_connection()
    if not probe:
        raise RuntimeError("database unreachable")
    probe.close()
    db.ensure_tables()
    _ensure_password_resets_table()
    social_db.ensure_social_tables()
    return True


def _bootstrap_db():
    try:
        _schema_ready()
    except Exception:
        pass


def _ensure_password_resets_table():
    """Create password_resets table if it doesn't exist yet."""
    try:
        import database as db
        conn = db.create_connection()
        if not conn:
            return
        try:
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS password_resets (
                    email      VARCHAR(255) NOT NULL PRIMARY KEY,
                    token      VARCHAR(128) NOT NULL UNIQUE,
                    expires_at DATETIME     NOT NULL,
                    created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """)
            conn.commit()
            cur.close()
        finally:
            conn.close()
    except Exception:
        pass


def main():
    _bootstrap_db()

    from auth import restore_session, flush_session_cookie
    if not is_authenticated():
        restore_session()        # stay logged in across refreshes
    _main()
    flush_session_cookie()       # skipped when _main() reruns, so it waits for a run that renders


def _main():
    from auth import forget_session
    if not is_authenticated():
        _render_auth()
        return

    import time as _t
    _now = _t.time()
    if _now - st.session_state.get("_session_checked_at", 0) > 300:
        try:
            from auth import check_session_valid
            if not check_session_valid():
                for k in list(st.session_state.keys()):
                    del st.session_state[k]
                st.session_state["_restore_tried"] = True
                forget_session()
                st.warning("Your session has ended. Please log in again.")
                _render_auth()
                return
            st.session_state["_session_checked_at"] = _now
        except Exception:
            pass

    uid = st.session_state.user["id"]

    # The quiz is a full-screen flow (from setup, Discover or Me)
    if st.session_state.get("tab") == "quiz":
        done = st.session_state.get("wwyd_phase") == "result"
        if st.button("See who's up for it" if done else "Back to Hidden",
                     key="hd_quiz_exit", type="primary" if done else "tertiary",
                     icon=None if done else ":material/arrow_back:"):
            st.session_state.tab = st.session_state.pop("_quiz_return", "discover")
            st.session_state.pop("disc_people", None)   # re-rank with the new answers
            st.session_state.pop("my_quiz", None)
            st.session_state.pop("hd_drop", None)     # old drop code points at the old result
            st.rerun()
        from Pages.what_would_you_do import what_would_you_do_page
        what_would_you_do_page()
        return

    if st.session_state.get("tab") == "intro":
        from Pages.intro import intro_page
        intro_page()
        return

    if st.session_state.get("tab") == "quiz_offer":
        from Pages.profile_form import quiz_offer_page
        quiz_offer_page()
        return

    # No complete profile yet (new user, or existing user from before matching) → setup
    profile = social_db.get_profile(uid)
    if not social_db.profile_complete(profile):
        from ui import wordmark
        st.html(f'<div style="margin:2px 0 6px;">{wordmark()}</div>')
        from Pages.profile_form import setup_page
        setup_page()
        return
    if not is_adult(profile["birthdate"]):
        st.error("Hidden is for people 18 and over.")
        return

    _render_tab(_nav(uid))


if __name__ == "__main__":
    main()
