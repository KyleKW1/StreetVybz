"""
social_db.py — Storage for link-ups: profiles, link requests, tonight posts,
links (the matches table) and chat, blocks/reports and Tonight check-ins.

Swipes and the blind Q&A columns are from the dating-app era and no longer used.

Uses the shared connection pool from database.py.
"""

import functools
import json
import time
from datetime import datetime, timedelta

import streamlit as st

from database import create_connection
from matching import is_adult

PROFILE_FIELDS = (
    "birthdate", "gender", "show_me", "intent", "bio", "weed", "drink", "party",
    "city", "location_mode", "lat", "lon", "max_km", "age_min", "age_max", "hidden",
    "status", "hosting", "available_on",
)
REQUIRED_FIELDS = ("birthdate", "intent", "city", "weed", "drink", "party")

_DDL = [
    """CREATE TABLE IF NOT EXISTS profiles (
        user_id       INT PRIMARY KEY,
        birthdate     DATE,
        gender        VARCHAR(20),
        show_me       VARCHAR(20)  DEFAULT 'Everyone',
        intent        VARCHAR(10),
        bio           VARCHAR(300),
        weed          TINYINT,
        drink         TINYINT,
        party         TINYINT,
        city          VARCHAR(100),
        location_mode VARCHAR(8)   DEFAULT 'city',
        lat           DOUBLE,
        lon           DOUBLE,
        max_km        SMALLINT     DEFAULT 25,
        age_min       TINYINT UNSIGNED DEFAULT 18,
        age_max       TINYINT UNSIGNED DEFAULT 99,
        hidden        TINYINT(1)   NOT NULL DEFAULT 0,
        updated_at    DATETIME     DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
        INDEX idx_profiles_city (city)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS swipes (
        swiper_id  INT NOT NULL,
        target_id  INT NOT NULL,
        liked      TINYINT(1) NOT NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (swiper_id, target_id),
        INDEX idx_swipes_target (target_id, liked)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS matches (
        id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        user_a      INT NOT NULL,
        user_b      INT NOT NULL,
        created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        a_questions JSON, b_questions JSON,
        a_answers   JSON, b_answers   JSON,
        UNIQUE KEY uq_match_pair (user_a, user_b),
        INDEX idx_match_b (user_b)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS messages (
        id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        match_id   BIGINT UNSIGNED NOT NULL,
        sender_id  INT NOT NULL,
        body       VARCHAR(1000) NOT NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_messages_match (match_id, id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS blocks (
        blocker_id INT NOT NULL,
        blocked_id INT NOT NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (blocker_id, blocked_id),
        INDEX idx_blocks_blocked (blocked_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reports (
        id          BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        reporter_id INT NOT NULL,
        reported_id INT NOT NULL,
        reason      VARCHAR(64) NOT NULL,
        details     VARCHAR(1000),
        created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_reports_reported (reported_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS checkins (
        user_id    INT NOT NULL,
        night      DATE NOT NULL,
        spot       VARCHAR(255) NOT NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (user_id, night),
        INDEX idx_checkins_night (night, spot)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS link_requests (
        id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        sender_id    INT NOT NULL,
        target_id    INT NOT NULL,
        note         VARCHAR(300) NOT NULL,
        post_id      BIGINT UNSIGNED NULL,
        status       VARCHAR(10) NOT NULL DEFAULT 'pending',
        created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        responded_at DATETIME NULL,
        UNIQUE KEY uq_request_pair (sender_id, target_id),
        INDEX idx_requests_target (target_id, status)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS posts (
        id         BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
        user_id    INT NOT NULL,
        night      DATE NOT NULL,
        body       VARCHAR(280) NOT NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_post_night (user_id, night),
        INDEX idx_posts_night (night)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS bans (
        user_id    INT PRIMARY KEY,
        reason     VARCHAR(255),
        banned_by  INT,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]

# Added to tables that already exist on live; each fails harmlessly once applied.
_MIGRATIONS = [
    "ALTER TABLE reports ADD COLUMN evidence JSON",
    "ALTER TABLE reports ADD COLUMN reviewed_at DATETIME DEFAULT NULL",
    # Link-ups (was a dating app)
    "ALTER TABLE profiles ADD COLUMN status VARCHAR(10)",
    "ALTER TABLE profiles ADD COLUMN hosting VARCHAR(10)",
    "ALTER TABLE profiles ADD COLUMN available_on DATE",
    """UPDATE profiles SET intent = CASE intent
         WHEN 'date' THEN 'regular' WHEN 'linkup' THEN 'open' WHEN 'both' THEN 'open'
         ELSE intent END
       WHERE intent IN ('date', 'linkup', 'both')""",
]

# SQL fragment: this user id isn't banned
_NOT_BANNED = "NOT EXISTS (SELECT 1 FROM bans bn WHERE bn.user_id = {})"

# A profile is hidden from Discover and Tonight once this many different people
# have reported it and no admin has reviewed the reports yet.
REPORTS_TO_HIDE = 3
_NOT_REPORTED = ("(SELECT COUNT(DISTINCT rp.reporter_id) FROM reports rp "
                 "WHERE rp.reported_id = {} AND rp.reviewed_at IS NULL) < " + str(REPORTS_TO_HIDE))


# ─── PLUMBING ─────────────────────────────────────────────────────────────────

# Reads are reused for this many seconds, across reruns in one browser session.
# Every write from this session clears them at once (see _forget). Other people's
# writes can take up to this long to show, e.g. a new link request on the Links badge.
_MEMO_TTL = 20


def _memo(key, fn, ttl=_MEMO_TTL):
    """Reuse a read across reruns. Each page switch is a full rerun, so without this
    the same profile, matches and requests are fetched again on every tab tap."""
    try:
        memo = st.session_state.setdefault("_memo", {})
    except Exception:
        return fn()
    now = time.time()
    hit = memo.get(key)
    if hit and now - hit[0] < ttl:
        return hit[1]
    value = fn()
    memo[key] = (now, value)
    return value


def _cached(name):
    """Cache a read keyed by its user id (and any extra arguments)."""
    def wrap(fn):
        @functools.wraps(fn)
        def inner(user_id, *args):
            return _memo((name, user_id, args), lambda: fn(user_id, *args))
        return inner
    return wrap


def _forget():
    try:
        st.session_state["_memo"] = {}
    except Exception:
        pass


def _run(fn, default=None):
    """Open a connection, run fn(conn), always close. Any error → default."""
    conn = create_connection()
    if not conn:
        return default
    try:
        return fn(conn)
    except Exception as e:
        print(f"[social_db] {getattr(fn, '__name__', 'query')}: {e}")
        try:
            conn.rollback()
        except Exception:
            pass
        return default
    finally:
        conn.close()


def _fetchall(sql, params=(), default=None):
    def q(conn):
        cur = conn.cursor(dictionary=True)
        cur.execute(sql, params)
        rows = cur.fetchall()
        cur.close()
        return rows
    return _run(q, [] if default is None else default)


def _fetchone(sql, params=()):
    rows = _fetchall(sql, params)
    return rows[0] if rows else None


def _write(sql, params=()):
    """Execute one write. Returns rowcount (≥0) on success, None on failure."""
    _forget()
    def q(conn):
        cur = conn.cursor()
        cur.execute(sql, params)
        conn.commit()
        n = cur.rowcount
        cur.close()
        return n
    return _run(q, None)


def _json(v, default=None):
    if v is None:
        return default
    if isinstance(v, (list, dict)):
        return v
    try:
        return json.loads(v)
    except Exception:
        return default


# ─── GROUP COMPATIBILITY: pods, pool, reveal (all opt-in, aggregate only) ─────

import secrets as _secrets

import matching

_POD_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

_GROUP_DDL = [
    # A pod is one group comparison. Every member joins by their own action and
    # authorises their own latest quiz result for THIS comparison only.
    """CREATE TABLE IF NOT EXISTS compat_pods (
        id         BIGINT AUTO_INCREMENT PRIMARY KEY,
        code       VARCHAR(8) NOT NULL UNIQUE,
        creator_id INT NOT NULL,
        status     VARCHAR(16) DEFAULT 'open',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        expires_at DATETIME NOT NULL,
        INDEX idx_pod_code (code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS compat_pod_members (
        pod_id        BIGINT NOT NULL,
        user_id       INT NOT NULL,
        quiz_id       BIGINT,
        authorized_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (pod_id, user_id),
        INDEX idx_pod_member_user (user_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    # Voluntary matching pool: a flag you can switch off any time.
    """CREATE TABLE IF NOT EXISTS compat_pool (
        user_id   INT PRIMARY KEY,
        joined_at DATETIME DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]

_group_tables_ready = False


def ensure_group_tables() -> bool:
    global _group_tables_ready
    if _group_tables_ready:
        return True
    def q(conn):
        cur = conn.cursor()
        for ddl in _GROUP_DDL:
            cur.execute(ddl)
        conn.commit()
        cur.close()
        return True
    ok = bool(_run(q, False))
    _group_tables_ready = ok
    return ok


def _latest_quiz_id(user_id: int):
    r = _fetchone(
        """SELECT id FROM quiz_results
           WHERE user_id = %s AND quiz_type LIKE 'rbtl_v4_%%'
           ORDER BY id DESC LIMIT 1""", (user_id,))
    return r["id"] if r else None


def _classify_row(dims: dict, answers: dict) -> dict:
    """One quiz row → {signal: classification} from DIRECT phase-2 answers.

    Prefers the full answer map (keeps curiosity and explicit 'no'); falls back
    to the lossy hd_signals string (yes/strongly only) for older rows.
    """
    phase2 = (answers or {}).get("phase2") if isinstance(answers, dict) else None
    out = {}
    if isinstance(phase2, dict) and phase2:
        for sig, qid in matching.HD_SIGNAL_TO_QID.items():
            if qid in phase2:
                out[sig] = matching.classify_answer(phase2.get(qid))
        if out:
            return out
    raw = (dims or {}).get("hd_signals") or ""
    if raw not in ("", "none"):
        for part in raw.split(","):
            name = part.split(":")[0].strip()
            if name:
                out[name] = matching.INTERESTED
    return out


def group_profiles(members: list[dict]) -> list[dict]:
    """members: [{user_id, quiz_id}]. Returns aggregate-ready profiles; the quiz
    is pinned to the id captured at join, so retaking later can't change a pod."""
    ids = [m["quiz_id"] for m in members if m.get("quiz_id")]
    rows = {}
    if ids:
        marks = ", ".join(["%s"] * len(ids))
        for r in _fetchall(f"SELECT id, dim_scores, answers FROM quiz_results "
                           f"WHERE id IN ({marks})", tuple(ids)):
            rows[r["id"]] = r
    profiles = []
    for m in members:
        r = rows.get(m.get("quiz_id"))
        signals = _classify_row(_json(r.get("dim_scores"), {}),
                                _json(r.get("answers"), {})) if r else {}
        profiles.append({"signals": signals, "has_quiz": bool(signals)})
    return profiles


def create_pod(creator_id: int) -> str | None:
    if not ensure_group_tables():
        return None
    qid = _latest_quiz_id(creator_id)
    for _ in range(10):
        code = "".join(_secrets.choice(_POD_CODE_ALPHABET) for _ in range(6))
        pod_id = _write(
            """INSERT INTO compat_pods (code, creator_id, expires_at)
               VALUES (%s, %s, DATE_ADD(NOW(), INTERVAL 7 DAY))""",
            (code, creator_id))
        if pod_id is not None:
            row = _fetchone("SELECT id FROM compat_pods WHERE code = %s", (code,))
            if row:
                _write("""INSERT INTO compat_pod_members (pod_id, user_id, quiz_id)
                          VALUES (%s, %s, %s)""", (row["id"], creator_id, qid))
                return code
    return None


def get_pod(code: str) -> dict | None:
    if not code:
        return None
    pod = _fetchone(
        """SELECT id, code, creator_id, status, (expires_at > NOW()) AS is_live
           FROM compat_pods WHERE code = %s""", (code.strip().upper(),))
    if not pod:
        return None
    members = _fetchall(
        """SELECT m.user_id, m.quiz_id, u.username
           FROM compat_pod_members m JOIN users u ON u.id = m.user_id
           WHERE m.pod_id = %s ORDER BY m.authorized_at""", (pod["id"],))
    profs = group_profiles(members)
    for mem, p in zip(members, profs):
        mem["has_quiz"] = p["has_quiz"]
    pod["members"] = members
    pod["is_live"] = bool(pod.get("is_live"))
    return pod


def join_pod(code: str, user_id: int) -> tuple[bool, str | None]:
    """Explicitly authorise your own latest quiz for this one comparison."""
    pod = get_pod(code)
    if not pod or not pod["is_live"] or pod["status"] != "open":
        return False, "That code doesn't exist or has expired."
    if any(m["user_id"] == user_id for m in pod["members"]):
        return True, None
    if len(pod["members"]) >= 4:
        return False, "This group is full (4 people)."
    qid = _latest_quiz_id(user_id)
    n = _write("""INSERT IGNORE INTO compat_pod_members (pod_id, user_id, quiz_id)
                  VALUES (%s, %s, %s)""", (pod["id"], user_id, qid))
    return (True, None) if n else (False, "Couldn't join. Try again.")


def leave_pod(code: str, user_id: int) -> bool:
    """Revoke your authorisation. If the creator leaves, the pod is closed."""
    pod = get_pod(code)
    if not pod:
        return False
    _write("DELETE FROM compat_pod_members WHERE pod_id = %s AND user_id = %s",
           (pod["id"], user_id))
    if user_id == pod["creator_id"]:
        _write("UPDATE compat_pods SET status = 'closed' WHERE id = %s", (pod["id"],))
    return True


def pod_result(code: str, viewer_id: int) -> dict | None:
    """Aggregate comparison — only for a member of the pod."""
    pod = get_pod(code)
    if not pod:
        return None
    if not any(m["user_id"] == viewer_id for m in pod["members"]):
        return None                       # not your pod: no access
    result = matching.group_compatibility(group_profiles(pod["members"]))
    result["aliases"] = [m["username"] for m in pod["members"]]
    result["ready"] = result["with_quiz"] >= 2
    return result


# ── Voluntary matching pool ───────────────────────────────────────────────────

def in_pool(user_id: int) -> bool:
    return ensure_group_tables() and bool(
        _fetchone("SELECT 1 AS x FROM compat_pool WHERE user_id = %s", (user_id,)))


def set_pool(user_id: int, joined: bool) -> bool:
    if not ensure_group_tables():
        return False
    if joined:
        return _write("INSERT IGNORE INTO compat_pool (user_id) VALUES (%s)",
                      (user_id,)) is not None
    return _write("DELETE FROM compat_pool WHERE user_id = %s", (user_id,)) is not None


def pool_size() -> int:
    if not ensure_group_tables():
        return 0
    r = _fetchone("SELECT COUNT(*) AS n FROM compat_pool")
    return int(r["n"]) if r else 0


# ── Admin: aggregate only. Never returns an individual's answers. ─────────────

def group_admin_stats() -> dict:
    """Counts and distributions for the admin page. No per-person preferences."""
    if not ensure_group_tables():
        return {}
    def one(sql, p=()):
        r = _fetchone(sql, p)
        return int(next(iter(r.values()))) if r else 0
    pods_open = one("SELECT COUNT(*) AS n FROM compat_pods WHERE status='open' AND expires_at>NOW()")
    pods_total = one("SELECT COUNT(*) AS n FROM compat_pods")
    revealed = one("""SELECT COUNT(*) AS n FROM (
                        SELECT pod_id FROM compat_pod_members
                        GROUP BY pod_id HAVING COUNT(*) >= 2) t""")
    sizes = _fetchall("""SELECT c AS size, COUNT(*) AS pods FROM (
                           SELECT pod_id, COUNT(*) AS c FROM compat_pod_members
                           GROUP BY pod_id) t GROUP BY c ORDER BY c""")
    return {
        "pool_size": pool_size(),
        "pods_open": pods_open,
        "pods_total": pods_total,
        "pods_with_2plus": revealed,
        "size_distribution": [(int(r["size"]), int(r["pods"])) for r in sizes],
    }


ANALYTICS_FLOOR = 20   # don't show a breakdown that could finger a handful of people


def quiz_analytics() -> dict:
    """Aggregate, de-identified quiz stats for the admin page. Never returns a
    user id, a username, or any single person's answers. Breakdowns are
    suppressed below ANALYTICS_FLOOR quiz-takers so a percentage can't be
    traced back to an individual."""
    rows = _fetchall(
        """SELECT q.user_id, q.result_name, q.openness_pct, q.dim_scores, q.answers
           FROM quiz_results q
           JOIN (SELECT user_id, MAX(id) AS mx FROM quiz_results
                 WHERE quiz_type LIKE 'rbtl_v4_%%' GROUP BY user_id) t
             ON t.mx = q.id""")
    takers = len(rows)
    tot = _fetchone("SELECT COUNT(*) AS n FROM users")
    total_users = int(tot["n"]) if tot else 0
    out = {"total_users": total_users, "quiz_takers": takers,
           "completion_rate": round(takers / total_users * 100) if total_users else 0,
           "floor": ANALYTICS_FLOOR, "suppressed": takers < ANALYTICS_FLOOR}
    if out["suppressed"]:
        return out                     # too few people to break down safely

    # Openness histogram, in tens.
    hist = [0] * 10
    opens = []
    for r in rows:
        p = r.get("openness_pct")
        if p is None:
            continue
        opens.append(int(p))
        hist[min(9, int(p) // 10)] += 1
    out["openness_hist"] = hist
    out["openness_median"] = sorted(opens)[len(opens) // 2] if opens else None

    # Archetype breakdown.
    arche = {}
    for r in rows:
        name = r.get("result_name") or "—"
        arche[name] = arche.get(name, 0) + 1
    out["archetypes"] = sorted(arche.items(), key=lambda kv: -kv[1])

    # Preference prevalence per signal: share of takers at each answer level.
    levels = (matching.NOT_INTERESTED, matching.CURIOUS,
              matching.INTERESTED, matching.STRONG, matching.NOT_ASSESSED)
    prev = {sig: dict.fromkeys(levels, 0) for sig in matching.HD_SIGNAL_TO_QID}
    for r in rows:
        classes = _classify_row(_json(r.get("dim_scores"), {}), _json(r.get("answers"), {}))
        for sig in matching.HD_SIGNAL_TO_QID:
            prev[sig][classes.get(sig, matching.NOT_ASSESSED)] += 1
    out["prevalence"] = {
        sig: {lvl: round(cnt / takers * 100) for lvl, cnt in counts.items()}
        for sig, counts in prev.items()}
    return out


def admin_close_pod(code: str) -> bool:
    if not ensure_group_tables():
        return False
    return _write("UPDATE compat_pods SET status='closed' WHERE code=%s",
                  (code.strip().upper(),)) is not None


def ensure_social_tables() -> bool:
    def q(conn):
        cur = conn.cursor()
        for ddl in _DDL:
            cur.execute(ddl)
        conn.commit()
        for sql in _MIGRATIONS:
            try:
                cur.execute(sql)
                conn.commit()
            except Exception:
                conn.rollback()
        cur.close()
        return True
    return bool(_run(q, False))


def tonight() -> str:
    """The current 'night' — a night out runs until 6am the next morning."""
    return (datetime.now() - timedelta(hours=6)).date().isoformat()


# ─── PROFILES ─────────────────────────────────────────────────────────────────

def is_free_tonight(profile: dict | None) -> bool:
    return bool(profile) and str(profile.get("available_on") or "")[:10] == tonight()


def set_free_tonight(user_id: int, free: bool) -> bool:
    """Flag (or unflag) this user as free tonight. Expires on its own at 6am."""
    return save_profile(user_id, {"available_on": tonight() if free else None})


def get_profile(user_id: int) -> dict | None:
    return _memo(("profile", user_id), lambda: _fetchone(
        """SELECT p.*, u.username FROM profiles p JOIN users u ON u.id = p.user_id
           WHERE p.user_id = %s""", (user_id,)))


def profile_complete(profile: dict | None) -> bool:
    return bool(profile) and all(profile.get(f) is not None and profile.get(f) != ""
                                 for f in REQUIRED_FIELDS)


def is_adult_user(user_id: int) -> bool:
    """Server-side age check. The UI checks too, but this is what links and chat rely on."""
    row = _fetchone("SELECT birthdate FROM profiles WHERE user_id = %s", (user_id,)) or {}
    return is_adult(row.get("birthdate"))


def save_profile(user_id: int, fields: dict) -> bool:
    fields = {k: v for k, v in fields.items() if k in PROFILE_FIELDS}
    if "birthdate" in fields:
        # Birthdate is set once and never changes. A new one must be 18+.
        existing = _fetchone("SELECT birthdate FROM profiles WHERE user_id = %s", (user_id,)) or {}
        if existing.get("birthdate"):
            del fields["birthdate"]
        elif not is_adult(fields["birthdate"]):
            return False
    if not fields:
        return True
    cols = ", ".join(fields)
    marks = ", ".join(["%s"] * len(fields))
    updates = ", ".join(f"{k} = VALUES({k})" for k in fields)
    return _write(
        f"INSERT INTO profiles (user_id, {cols}) VALUES (%s, {marks}) "
        f"ON DUPLICATE KEY UPDATE {updates}",
        (user_id, *fields.values()),
    ) is not None


# ─── DISCOVER ────────────────────────────────────────────────────────────────

@_cached("pool")
def load_candidate_pool(user_id: int, limit: int = 500) -> list:
    """Visible profiles this user has no block with (the grid shows everyone who fits)."""
    return _memo(("cand_pool", user_id, limit), lambda: _load_candidate_pool(user_id, limit))


def _load_candidate_pool(user_id: int, limit: int) -> list:
    rows = _fetchall(
        """SELECT p.*, u.username FROM profiles p
           JOIN users u ON u.id = p.user_id
           WHERE p.user_id <> %s AND p.hidden = 0
             AND p.birthdate IS NOT NULL AND p.intent IS NOT NULL AND p.city IS NOT NULL
             AND p.weed IS NOT NULL AND p.drink IS NOT NULL AND p.party IS NOT NULL
             AND NOT EXISTS (SELECT 1 FROM blocks b
                             WHERE (b.blocker_id = %s AND b.blocked_id = p.user_id)
                                OR (b.blocker_id = p.user_id AND b.blocked_id = %s))
             AND """ + _NOT_BANNED.format("p.user_id") + """
             AND """ + _NOT_REPORTED.format("p.user_id") + """
           ORDER BY p.updated_at DESC
           LIMIT %s""",
        (user_id, user_id, user_id, limit),
    )
    quiz = load_quiz_summaries([r["user_id"] for r in rows])
    for r in rows:
        r["quiz"] = quiz.get(r["user_id"])
    return rows


def load_quiz_summaries(user_ids: list) -> dict:
    """Latest Read Between The Lines result per user, reduced to what matching uses."""
    if not user_ids:
        return {}
    return _memo(("quiz_sum", tuple(sorted(set(user_ids)))),
                 lambda: _load_quiz_summaries(sorted(set(user_ids))))


def _load_quiz_summaries(user_ids: list) -> dict:
    marks = ", ".join(["%s"] * len(user_ids))
    rows = _fetchall(
        f"""SELECT q.user_id, q.result_name, q.openness_pct, q.dim_scores
            FROM quiz_results q
            JOIN (SELECT user_id, MAX(id) AS max_id FROM quiz_results
                  WHERE quiz_type LIKE 'rbtl_v4_%%' AND user_id IN ({marks})
                  GROUP BY user_id) latest ON latest.max_id = q.id""",
        tuple(user_ids),
    )
    out = {}
    for r in rows:
        dims = _json(r.get("dim_scores"), {}) or {}
        out[r["user_id"]] = {**_quiz_summary(r, dims), "shared": bool(dims.get(QUIZ_SHARED_KEY))}
    return out


# Set on quiz results saved once the quiz said matches see your result. Older results
# were taken under "never shown to anyone", so they only ever count toward the score.
QUIZ_SHARED_KEY = "shown_to_matches"


def _quiz_summary(r: dict, dims: dict) -> dict:
    raw = dims.get("hd_signals") or ""
    return {
        "result": r.get("result_name") or None,
        "openness": r.get("openness_pct"),
        "signals": [] if raw in ("", "none") else [s.split(":")[0].strip() for s in raw.split(",") if s.strip()],
        "categories": dims.get("selected") or [],
    }


def match_quiz_pair(user_id: int, other_id: int, matched_at) -> tuple:
    """(mine, theirs, mine_is_private) for a match page; a side is None when it has nothing to show.

    Only results saved as shown_to_matches count. Each side is pinned to the result it had
    once both had one, so retaking the quiz after matching can't fish for the other's answers.
    """
    rows = _fetchall(
        """SELECT user_id, id, completed_at, result_name, openness_pct, dim_scores
           FROM quiz_results
           WHERE user_id IN (%s, %s) AND quiz_type LIKE 'rbtl_v4_%%'
           ORDER BY id""",
        (user_id, other_id),
    ) or []
    by, private = {user_id: [], other_id: []}, False
    for r in rows:
        dims = _json(r.get("dim_scores"), {}) or {}
        if dims.get(QUIZ_SHARED_KEY):
            by[r["user_id"]].append((r, dims))
        elif r["user_id"] == user_id:
            private = True
    mine, theirs = by[user_id], by[other_id]
    if not (mine and theirs):
        return (_quiz_summary(*mine[-1]) if mine else None,
                _quiz_summary(*theirs[-1]) if theirs else None,
                private and not mine)
    starts = [t for t in (matched_at, mine[0][0].get("completed_at"), theirs[0][0].get("completed_at")) if t]
    pin = max(starts) if starts else None

    def pinned(side):
        kept = [x for x in side if pin is None or not x[0].get("completed_at") or x[0]["completed_at"] <= pin]
        return _quiz_summary(*(kept[-1] if kept else side[0]))
    return pinned(mine), pinned(theirs), False


def record_swipe(user_id: int, target_id: int, liked: bool) -> int | None:
    """Save a like/pass. Returns the match id when this like makes it mutual."""
    def q(conn):
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO swipes (swiper_id, target_id, liked) VALUES (%s, %s, %s)
               ON DUPLICATE KEY UPDATE liked = VALUES(liked), created_at = NOW()""",
            (user_id, target_id, int(liked)),
        )
        match_id = None
        if liked:
            cur.execute("SELECT 1 FROM swipes WHERE swiper_id = %s AND target_id = %s AND liked = 1",
                        (target_id, user_id))
            if cur.fetchone():
                a, b = sorted((user_id, target_id))
                cur.execute("INSERT IGNORE INTO matches (user_a, user_b) VALUES (%s, %s)", (a, b))
                cur.execute("SELECT id FROM matches WHERE user_a = %s AND user_b = %s", (a, b))
                row = cur.fetchone()
                match_id = row[0] if row else None
        conn.commit()
        cur.close()
        return match_id
    _forget()
    return _run(q, None)


def reset_passes(user_id: int) -> bool:
    """Give passed profiles another chance to appear in Discover."""
    return _write("DELETE FROM swipes WHERE swiper_id = %s AND liked = 0", (user_id,)) is not None


# ─── MATCHES + BLIND Q&A ─────────────────────────────────────────────────────

def _side(row: dict, user_id: int) -> tuple[str, str]:
    return ("a", "b") if row["user_a"] == user_id else ("b", "a")


def qa_stage(row: dict, user_id: int) -> str:
    """Links chat straight away now. (Kept for old dating-era rows; always "open".)"""
    return "open"


def _old_qa_stage(row: dict, user_id: int) -> str:
    me, them = _side(row, user_id)
    if not _json(row.get(f"{me}_questions")):
        return "write"
    if not _json(row.get(f"{them}_questions")):
        return "wait_questions"
    if not _json(row.get(f"{me}_answers")):
        return "answer"
    if not _json(row.get(f"{them}_answers")):
        return "wait_answers"
    return "open"


def match_view(row: dict, user_id: int) -> dict:
    """A match row from this user's point of view."""
    me, them = _side(row, user_id)
    return {
        "id":              row["id"],
        "other_id":        row[f"user_{them}"],
        "other_name":      row.get("other_name", ""),
        "created_at":      row.get("created_at"),
        "stage":           qa_stage(row, user_id),
        "my_questions":    _json(row.get(f"{me}_questions"), []),
        "their_questions": _json(row.get(f"{them}_questions"), []),
        "my_answers":      _json(row.get(f"{me}_answers"), []),
        "their_answers":   _json(row.get(f"{them}_answers"), []),
        "last_message":    row.get("last_message"),
        "last_at":         row.get("last_at"),
        "last_sender":     row.get("last_sender"),
    }


def load_matches(user_id: int) -> list:
    return _memo(("matches", user_id), lambda: _load_matches(user_id))


def _load_matches(user_id: int) -> list:
    rows = _fetchall(
        """SELECT m.*, u.username AS other_name,
                  lm.body AS last_message, lm.created_at AS last_at, lm.sender_id AS last_sender
           FROM matches m
           JOIN users u ON u.id = IF(m.user_a = %s, m.user_b, m.user_a)
           LEFT JOIN messages lm ON lm.id = (SELECT MAX(id) FROM messages WHERE match_id = m.id)
           WHERE (m.user_a = %s OR m.user_b = %s) AND """ + _NOT_BANNED.format("u.id") + """
           ORDER BY COALESCE(lm.created_at, m.created_at) DESC""",
        (user_id, user_id, user_id),
    )
    return [match_view(r, user_id) for r in rows]


def get_match(match_id: int, user_id: int) -> dict | None:
    """A single match — only if this user is part of it."""
    row = _fetchone(
        """SELECT m.*, u.username AS other_name FROM matches m
           JOIN users u ON u.id = IF(m.user_a = %s, m.user_b, m.user_a)
           WHERE m.id = %s AND (m.user_a = %s OR m.user_b = %s) AND """ + _NOT_BANNED.format("u.id"),
        (user_id, match_id, user_id, user_id),
    )
    return match_view(row, user_id) if row else None


@_cached("has_match")
def has_match(user_id: int) -> bool:
    # Hit on every render by the nav bar (Tonight lock); memoize so warm taps
    # don't re-query for users who have no match yet.
    return _memo(("has_match", user_id), lambda: bool(_fetchone(
        "SELECT 1 AS x FROM matches WHERE user_a = %s OR user_b = %s LIMIT 1",
        (user_id, user_id))))


def _save_qa(match_id: int, user_id: int, kind: str, items: list) -> bool:
    """Write my questions/answers once — they can't be changed after."""
    col_a, col_b = f"a_{kind}", f"b_{kind}"
    n = _write(
        f"""UPDATE matches SET
              {col_a} = IF(user_a = %s AND {col_a} IS NULL, %s, {col_a}),
              {col_b} = IF(user_b = %s AND {col_b} IS NULL, %s, {col_b})
            WHERE id = %s AND (user_a = %s OR user_b = %s)""",
        (user_id, json.dumps(items), user_id, json.dumps(items), match_id, user_id, user_id),
    )
    return bool(n)


def save_questions(match_id: int, user_id: int, questions: list) -> bool:
    return _save_qa(match_id, user_id, "questions", questions)


def save_answers(match_id: int, user_id: int, answers: list) -> bool:
    m = get_match(match_id, user_id)
    if not m or m["stage"] != "answer":
        return False
    return _save_qa(match_id, user_id, "answers", answers)


def unmatch(match_id: int, user_id: int) -> bool:
    m = get_match(match_id, user_id)
    if not m:
        return False
    _write("DELETE FROM messages WHERE match_id = %s", (match_id,))
    return bool(_write("DELETE FROM matches WHERE id = %s", (match_id,)))


# ─── LINK REQUESTS ───────────────────────────────────────────────────────────

REQUESTS_PER_DAY = 30


def _blocked_either_way(a: int, b: int) -> bool:
    return bool(_fetchone(
        """SELECT 1 AS x FROM blocks WHERE (blocker_id = %s AND blocked_id = %s)
                                       OR (blocker_id = %s AND blocked_id = %s) LIMIT 1""",
        (a, b, b, a)))


def _make_link(cur, a: int, b: int, first_sender: int, first_note: str) -> int | None:
    """Create the link (a matches row) and post the request note as the first message."""
    lo, hi = sorted((a, b))
    cur.execute("INSERT IGNORE INTO matches (user_a, user_b) VALUES (%s, %s)", (lo, hi))
    fresh = cur.rowcount == 1
    cur.execute("SELECT id FROM matches WHERE user_a = %s AND user_b = %s", (lo, hi))
    row = cur.fetchone()
    match_id = row[0] if row else None
    if match_id and fresh and first_note:
        cur.execute("INSERT INTO messages (match_id, sender_id, body) VALUES (%s, %s, %s)",
                    (match_id, first_sender, first_note[:1000]))
    return match_id


def send_link_request(user_id: int, target_id: int, note: str, post_id: int | None = None) -> tuple:
    """Returns (status, match_id). status: sent | linked | already | limit | blocked | error.

    If they already sent you one, sending back links you straight away.
    """
    note = (note or "").strip()[:300]
    if not note or user_id == target_id:
        return "error", None
    if _blocked_either_way(user_id, target_id) or is_banned(user_id):
        return "blocked", None
    if not (is_adult_user(user_id) and is_adult_user(target_id)):
        return "error", None
    sent_today = _fetchone(
        """SELECT COUNT(*) AS n FROM link_requests
           WHERE sender_id = %s AND created_at >= NOW() - INTERVAL 1 DAY""", (user_id,)) or {}
    if int(sent_today.get("n") or 0) >= REQUESTS_PER_DAY:
        return "limit", None

    def q(conn):
        cur = conn.cursor()
        lo, hi = sorted((user_id, target_id))
        cur.execute("SELECT id FROM matches WHERE user_a = %s AND user_b = %s", (lo, hi))
        row = cur.fetchone()
        if row:
            cur.close()
            return "already", row[0]
        cur.execute("""SELECT id, note FROM link_requests
                       WHERE sender_id = %s AND target_id = %s AND status = 'pending'""",
                    (target_id, user_id))
        theirs = cur.fetchone()
        if theirs:   # they asked first — this is a yes
            cur.execute("""UPDATE link_requests SET status = 'accepted', responded_at = NOW()
                           WHERE id = %s""", (theirs[0],))
            match_id = _make_link(cur, user_id, target_id, target_id, theirs[1])
            cur.execute("INSERT INTO messages (match_id, sender_id, body) VALUES (%s, %s, %s)",
                        (match_id, user_id, note))
            conn.commit()
            cur.close()
            return "linked", match_id
        cur.execute(
            # A request that became a link which has since ended can be sent again;
            # a pending or ignored one stays as it was (ignored is never revealed).
            """INSERT INTO link_requests (sender_id, target_id, note, post_id) VALUES (%s, %s, %s, %s)
               ON DUPLICATE KEY UPDATE
                 note       = IF(status = 'accepted', VALUES(note), note),
                 post_id    = IF(status = 'accepted', VALUES(post_id), post_id),
                 created_at = IF(status = 'accepted', NOW(), created_at),
                 status     = IF(status = 'accepted', 'pending', status)""",
            (user_id, target_id, note, post_id))
        conn.commit()
        cur.close()
        return "sent", None
    _forget()
    return _run(q, ("error", None))


def accept_link_request(user_id: int, request_id: int) -> int | None:
    """Accept a request sent to me. Returns the link (match) id."""
    def q(conn):
        cur = conn.cursor()
        # Both birthdates come with the request, so this check stays on one connection.
        cur.execute("""SELECT lr.sender_id, lr.note, sp.birthdate, tp.birthdate FROM link_requests lr
                       LEFT JOIN profiles sp ON sp.user_id = lr.sender_id
                       LEFT JOIN profiles tp ON tp.user_id = lr.target_id
                       WHERE lr.id = %s AND lr.target_id = %s AND lr.status = 'pending'""",
                    (request_id, user_id))
        row = cur.fetchone()
        if not row or not (is_adult(row[2]) and is_adult(row[3])):
            cur.close()
            return None
        cur.execute("UPDATE link_requests SET status = 'accepted', responded_at = NOW() WHERE id = %s",
                    (request_id,))
        match_id = _make_link(cur, user_id, row[0], row[0], row[1])
        conn.commit()
        cur.close()
        return match_id
    _forget()
    return _run(q, None)


def ignore_link_request(user_id: int, request_id: int) -> bool:
    """Ignore a request. The sender isn't told — it just stays 'requested' for them."""
    _forget()
    return bool(_write("""UPDATE link_requests SET status = 'ignored', responded_at = NOW()
                          WHERE id = %s AND target_id = %s AND status = 'pending'""",
                       (request_id, user_id)))


def load_incoming_requests(user_id: int) -> list:
    """Pending requests to me (newest first), with the sender's profile and any post they replied to."""
    return _memo(("incoming", user_id), lambda: _fetchall(
        """SELECT r.id AS request_id, r.note, r.created_at AS requested_at, r.post_id,
                  po.body AS post_body, p.*, u.username
           FROM link_requests r
           JOIN users u ON u.id = r.sender_id
           JOIN profiles p ON p.user_id = r.sender_id
           LEFT JOIN posts po ON po.id = r.post_id
           WHERE r.target_id = %s AND r.status = 'pending'
             AND NOT EXISTS (SELECT 1 FROM blocks b
                             WHERE (b.blocker_id = %s AND b.blocked_id = r.sender_id)
                                OR (b.blocker_id = r.sender_id AND b.blocked_id = %s))
             AND """ + _NOT_BANNED.format("r.sender_id") + """
           ORDER BY r.id DESC LIMIT 100""",
        (user_id, user_id, user_id)))


def count_incoming_requests(user_id: int) -> int:
    return len(load_incoming_requests(user_id) or [])


@_cached("outgoing")
def load_outgoing_requests(user_id: int) -> list:
    """Requests I've sent that haven't become links (ignored ones still read as waiting)."""
    return _fetchall(
        """SELECT r.id AS request_id, r.target_id AS user_id, r.note, r.created_at AS requested_at,
                  u.username
           FROM link_requests r JOIN users u ON u.id = r.target_id
           WHERE r.sender_id = %s AND r.status IN ('pending', 'ignored')
             AND NOT EXISTS (SELECT 1 FROM blocks b
                             WHERE (b.blocker_id = %s AND b.blocked_id = r.target_id)
                                OR (b.blocker_id = r.target_id AND b.blocked_id = %s))
           ORDER BY r.id DESC LIMIT 100""",
        (user_id, user_id, user_id))


def link_states(user_id: int) -> dict:
    """{other_user_id: ("linked", match_id) | ("sent", None) | ("received", request_id)}"""
    out = {}
    for r in load_outgoing_requests(user_id) or []:
        out[r["user_id"]] = ("sent", None)
    for r in load_incoming_requests(user_id) or []:
        out[r["user_id"]] = ("received", r["request_id"])
    for m in load_matches(user_id) or []:
        out[m["other_id"]] = ("linked", m["id"])
    return out


# ─── TONIGHT POSTS ───────────────────────────────────────────────────────────

def save_post(user_id: int, body: str) -> bool:
    """One post per person per night; posting again replaces it. Gone at 6am."""
    body = (body or "").strip()[:280]
    if not body:
        return False
    _forget()
    return _write(
        """INSERT INTO posts (user_id, night, body) VALUES (%s, %s, %s)
           ON DUPLICATE KEY UPDATE body = VALUES(body), created_at = NOW()""",
        (user_id, tonight(), body)) is not None


def delete_post(user_id: int) -> bool:
    _forget()
    return _write("DELETE FROM posts WHERE user_id = %s AND night = %s",
                  (user_id, tonight())) is not None


def my_post(user_id: int) -> dict | None:
    return _memo(("my_post", user_id), lambda: _fetchone(
        "SELECT id, body, created_at FROM posts WHERE user_id = %s AND night = %s",
        (user_id, tonight())))


@_cached("posts")
def load_posts(user_id: int) -> list:
    """Tonight's posts from other visible people I have no block with (newest first).
    The page filters these down to people who fit, like the grid."""
    return _fetchall(
        """SELECT po.id AS post_id, po.body, po.created_at AS posted_at, p.*, u.username
           FROM posts po
           JOIN profiles p ON p.user_id = po.user_id
           JOIN users u ON u.id = po.user_id
           WHERE po.night = %s AND po.user_id <> %s AND p.hidden = 0
             AND NOT EXISTS (SELECT 1 FROM blocks b
                             WHERE (b.blocker_id = %s AND b.blocked_id = po.user_id)
                                OR (b.blocker_id = po.user_id AND b.blocked_id = %s))
             AND """ + _NOT_BANNED.format("po.user_id") + """
             AND """ + _NOT_REPORTED.format("po.user_id") + """
           ORDER BY po.created_at DESC LIMIT 200""",
        (tonight(), user_id, user_id, user_id))


# ─── CHAT ────────────────────────────────────────────────────────────────────

def load_messages(match_id: int, user_id: int, limit: int = 100) -> list:
    rows = _fetchall(
        """SELECT msg.id, msg.sender_id, msg.body, msg.created_at FROM messages msg
           JOIN matches m ON m.id = msg.match_id
           WHERE msg.match_id = %s AND (m.user_a = %s OR m.user_b = %s)
           ORDER BY msg.id DESC LIMIT %s""",
        (match_id, user_id, user_id, limit),
    )
    return list(reversed(rows))


def send_message(match_id: int, user_id: int, body: str) -> bool:
    body = (body or "").strip()[:1000]
    m = get_match(match_id, user_id)
    if not body or not m or m["stage"] != "open":
        return False
    if not (is_adult_user(user_id) and is_adult_user(m["other_id"])):
        return False
    return bool(_write("INSERT INTO messages (match_id, sender_id, body) VALUES (%s, %s, %s)",
                       (match_id, user_id, body)))


# ─── SAFETY ──────────────────────────────────────────────────────────────────

def block_user(user_id: int, target_id: int) -> bool:
    """Block someone: they vanish from each other's Discover and any match ends."""
    ok = _write("INSERT IGNORE INTO blocks (blocker_id, blocked_id) VALUES (%s, %s)",
                (user_id, target_id)) is not None
    a, b = sorted((user_id, target_id))
    row = _fetchone("SELECT id FROM matches WHERE user_a = %s AND user_b = %s", (a, b))
    if row:
        _write("DELETE FROM messages WHERE match_id = %s", (row["id"],))
        _write("DELETE FROM matches WHERE id = %s", (row["id"],))
    return ok


def unblock_user(user_id: int, target_id: int) -> bool:
    return _write("DELETE FROM blocks WHERE blocker_id = %s AND blocked_id = %s",
                  (user_id, target_id)) is not None


def load_blocked(user_id: int) -> list:
    return _fetchall(
        """SELECT b.blocked_id AS user_id, u.username FROM blocks b
           JOIN users u ON u.id = b.blocked_id WHERE b.blocker_id = %s
           ORDER BY b.created_at DESC""", (user_id,))


def report_user(user_id: int, target_id: int, reason: str, details: str = "") -> bool:
    """Save a report with the pair's recent chat attached, so it can still be reviewed
    after a block deletes the match."""
    a, b = sorted((user_id, target_id))
    msgs = _fetchall(
        """SELECT msg.sender_id, msg.body, msg.created_at FROM messages msg
           JOIN matches m ON m.id = msg.match_id
           WHERE m.user_a = %s AND m.user_b = %s
           ORDER BY msg.id DESC LIMIT 50""", (a, b))
    evidence = [{"from": "reporter" if r["sender_id"] == user_id else "reported",
                 "body": r["body"], "at": str(r["created_at"])} for r in reversed(msgs)]
    return _write(
        """INSERT INTO reports (reporter_id, reported_id, reason, details, evidence)
           VALUES (%s, %s, %s, %s, %s)""",
        (user_id, target_id, reason[:64], (details or "")[:1000],
         json.dumps(evidence) if evidence else None),
    ) is not None


# ─── MODERATION (admins only; see Pages/admin.py) ───────────────────────────

def is_banned(user_id: int) -> bool:
    return bool(_fetchone("SELECT 1 AS x FROM bans WHERE user_id = %s", (user_id,)))


def open_reports() -> list:
    """Unreviewed reports, grouped by the person reported, most-reported first."""
    rows = _fetchall(
        """SELECT r.id, r.reported_id, r.reason, r.details, r.evidence, r.created_at,
                  ru.username AS reporter, tu.username AS reported, tu.created_at AS joined,
                  (SELECT COUNT(*) FROM reports r2 WHERE r2.reported_id = r.reported_id) AS all_time
           FROM reports r
           JOIN users tu ON tu.id = r.reported_id
           LEFT JOIN users ru ON ru.id = r.reporter_id
           WHERE r.reviewed_at IS NULL
             AND """ + _NOT_BANNED.format("r.reported_id") + """
           ORDER BY r.created_at DESC""")
    people = {}
    for r in rows:
        p = people.setdefault(r["reported_id"], {
            "user_id": r["reported_id"], "username": r["reported"], "joined": r["joined"],
            "all_time": int(r["all_time"] or 0), "reports": []})
        p["reports"].append({**r, "evidence": _json(r.get("evidence"), []) or []})
    return sorted(people.values(), key=lambda p: -len(p["reports"]))


def dismiss_reports(reported_id: int) -> bool:
    return _write("UPDATE reports SET reviewed_at = NOW() WHERE reported_id = %s AND reviewed_at IS NULL",
                  (reported_id,)) is not None


def ban_user(user_id: int, admin_id: int, reason: str = "") -> bool:
    """Ban someone: they can't log in and vanish from Discover, matches and Tonight.
    Their data stays, so an unban puts everything back."""
    ok = _write("""INSERT INTO bans (user_id, reason, banned_by) VALUES (%s, %s, %s)
                   ON DUPLICATE KEY UPDATE reason = VALUES(reason)""",
                (user_id, (reason or "")[:255], admin_id)) is not None
    if ok:
        _write("UPDATE session_tokens SET invalidated = 1 WHERE user_id = %s AND invalidated = 0", (user_id,))
        dismiss_reports(user_id)
    return ok


def unban_user(user_id: int) -> bool:
    return _write("DELETE FROM bans WHERE user_id = %s", (user_id,)) is not None


def load_bans() -> list:
    return _fetchall(
        """SELECT b.user_id, b.reason, b.created_at, u.username FROM bans b
           JOIN users u ON u.id = b.user_id ORDER BY b.created_at DESC LIMIT 100""")


# ─── TONIGHT ─────────────────────────────────────────────────────────────────

def check_in(user_id: int, spot: str) -> bool:
    return _write(
        """INSERT INTO checkins (user_id, night, spot) VALUES (%s, %s, %s)
           ON DUPLICATE KEY UPDATE spot = VALUES(spot), created_at = NOW()""",
        (user_id, tonight(), spot[:255]),
    ) is not None


def clear_check_in(user_id: int) -> bool:
    return _write("DELETE FROM checkins WHERE user_id = %s AND night = %s",
                  (user_id, tonight())) is not None


def my_check_in(user_id: int) -> str | None:
    row = _fetchone("SELECT spot FROM checkins WHERE user_id = %s AND night = %s",
                    (user_id, tonight()))
    return row["spot"] if row else None


def tonight_by_spot(user_id: int) -> dict:
    """{spot: {"count": everyone going, "matches": [names of my matches going]}}"""
    rows = _fetchall(
        """SELECT c.spot, c.user_id, u.username,
                  EXISTS (SELECT 1 FROM matches m
                          WHERE (m.user_a = %s AND m.user_b = c.user_id)
                             OR (m.user_b = %s AND m.user_a = c.user_id)) AS is_match
           FROM checkins c JOIN users u ON u.id = c.user_id
           WHERE c.night = %s AND """ + _NOT_BANNED.format("c.user_id"),
        (user_id, user_id, tonight()),
    )
    out = {}
    for r in rows:
        spot = out.setdefault(r["spot"], {"count": 0, "matches": []})
        spot["count"] += 1
        if r["is_match"]:
            spot["matches"].append(r["username"])
    return out


# ─── ACCOUNT ─────────────────────────────────────────────────────────────────

def export_social_data(user_id: int) -> dict:
    profile = get_profile(user_id) or {}
    return {
        "profile": {k: str(v) if v is not None else None for k, v in profile.items()},
        "links": [{k: str(v) for k, v in m.items()} for m in load_matches(user_id)],
        "requests_sent": [{k: str(v) for k, v in r.items()} for r in load_outgoing_requests(user_id)],
        "post_tonight": {k: str(v) for k, v in (my_post(user_id) or {}).items()},
    }


def delete_social_data(user_id: int) -> None:
    rows = _fetchall("SELECT id FROM matches WHERE user_a = %s OR user_b = %s", (user_id, user_id))
    for r in rows:
        _write("DELETE FROM messages WHERE match_id = %s", (r["id"],))
    for sql in (
        "DELETE FROM matches  WHERE user_a = %s OR user_b = %s",
        "DELETE FROM swipes   WHERE swiper_id = %s OR target_id = %s",
        "DELETE FROM link_requests WHERE sender_id = %s OR target_id = %s",
        "DELETE FROM blocks   WHERE blocker_id = %s OR blocked_id = %s",
    ):
        _write(sql, (user_id, user_id))
    _write("DELETE FROM checkins WHERE user_id = %s", (user_id,))
    _write("DELETE FROM posts WHERE user_id = %s", (user_id,))
    _write("DELETE FROM profiles WHERE user_id = %s", (user_id,))


def community_size(user_id: int, city: str) -> dict | None:
    """How many other people have profiles (overall and in this city).
    None when the database can't be reached."""
    row = _fetchone(
        """SELECT COUNT(*) AS total,
                  SUM(LOWER(TRIM(city)) = LOWER(TRIM(%s))) AS in_city
           FROM profiles p WHERE user_id <> %s AND hidden = 0 AND intent IS NOT NULL
             AND """ + _NOT_BANNED.format("p.user_id"),
        (city or "", user_id),
    )
    if row is None:
        return None
    return {k: int(row.get(k) or 0) for k in ("total", "in_city")}
