# Making Hidden load fast

The app's own query work is cached (see social_db `_memo`). The slowness you
feel is **cold starts**, not the code:

- **Streamlit Community Cloud** sleeps the app after a period of no traffic.
- **TiDB Serverless** suspends the database when idle; the first query resumes it.

The first visit after a quiet spell wakes both, which takes several seconds.
This is why the old stack (always-on Aiven DB) felt faster — it never slept.

## Keep it warm (closest thing to "instant")

1. **GitHub Action** — `.github/workflows/keepalive.yml` pings the app every
   10 minutes. NOTE: scheduled workflows only run from the repository's
   **default branch**. If you develop/deploy from a non-default branch, either
   set that as default or use option 2.
2. **External uptime monitor** (branch-independent, recommended):
   point UptimeRobot, cron-job.org, or BetterStack at
   `https://hiddenneeds.streamlit.app/?keepalive=1` on a 5-minute interval.
   Hitting the URL wakes the app, and the app's startup queries keep TiDB warm.

A ~5-10 min interval keeps both awake during the day. Note Streamlit Cloud
still enforces its own inactivity rules; a monitor greatly reduces, but can't
100% guarantee against, a sleep.

## For true always-on

- Move the database to an **always-on tier** (a paid TiDB cluster, or back to
  an always-on Postgres/MySQL like Aiven).
- Run the app somewhere that doesn't sleep (a small always-on host) instead of
  Community Cloud.

That removes cold starts entirely — then warm-load speed (already cached) is
what everyone sees.
