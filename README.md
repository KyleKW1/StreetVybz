# Hidden

Hidden is an adults-only (18+) app for meeting up for a night out. You say
what you're looking for, see who's nearby and up for it, and link only when
you both say yes. Chat opens after a link is accepted. You can end a link,
block, or report someone at any time.

It has four tabs:

- **Discover:** a grid of people and "tonight" posts.
- **Links:** requests, chats, and reports.
- **Tonight:** nightlife spots, unlocked after your first link.
- **Me:** profile, quiz results, and settings.

Age is checked in the UI at sign-up and profile setup, and again on the server
before any link, request, or chat message (`social_db.is_adult_user`). Birthdate
is fixed once set. Profiles with three or more unreviewed reports from different
people are hidden until an admin reviews them (`social_db.REPORTS_TO_HIDE`).

## Project layout

| File / folder | What it does |
| --- | --- |
| `app.py` | Entry point: navigation, auth gate, tabs |
| `auth.py` | Sign-up, login (bcrypt, rate limiting), session tokens |
| `password_reset.py` | Password reset emails and tokens |
| `config.py` | Reads database, email, and app URL settings from secrets |
| `database.py` | MySQL access: users, profiles, sessions, quiz results |
| `social_db.py` | Links, chats, reports, bans |
| `matching.py` | Pure matching rules: age, distance, intent, quiz scores |
| `Pages/` | One file per screen |
| `Pages/what_would_you_do.py` | The "Read Between The Lines" quiz UI |
| `wwyd_scenarios.py` | OpenAI scenario generation and static fallbacks for that quiz |
| `tests/` | Unit tests (`pytest`) |

## Setup

Requires Python 3.11 or newer and a MySQL database.

```bash
pip install -r requirements-dev.txt
```

Create `.streamlit/secrets.toml` (it is git-ignored). Never commit it.

```toml
DB_HOST = "your-mysql-host"
DB_PORT = "3306"
DB_USER = "..."
DB_PASSWORD = "..."
DB_NAME = "..."

EMAIL_USER = "sender@gmail.com"      # Gmail SMTP account for invites and resets
EMAIL_PASSWORD = "app-password"

OPENAI_API_KEY = "..."               # What Would You Do scenarios. Optional: fallbacks are used without it.
GOOGLE_PLACES_KEY = "..."            # Places results on Tonight. Optional: curated spots only without it.
APP_URL = "http://localhost:8501"    # Optional. Base URL for invite and reset links.
ADMIN_USERS = "alice,bob"            # Optional. Comma-separated usernames with admin access.
```

Run the app:

```bash
streamlit run app.py
```

## Tests

```bash
pytest
```

The tests cover password hashing and validation, age and distance rules, and
the fallback scenarios. They don't need a database or network access.

## Dependencies

`requirements.txt` pins the runtime packages. `requirements-dev.txt` adds
`pytest`. To upgrade, change the pins deliberately and rerun the tests.
