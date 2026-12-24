# Read Between The Lines — scoring & data-integrity review

Audit done before building the group-compatibility feature. No historical
`quiz_results` rows are modified by this work; every change is in scoring/
classification code that runs at read time. If we later decide to rewrite
stored rows, that is a separate, explicit migration — not done here.

## The finding that shapes everything

**The quiz measures fantasy and arousal, not willingness to act — and
certainly not willingness to act with a specific group.**

Every hidden-desire question is phrased as arousal or fantasy:
"…turns you on", "You've fantasised about…", "You've pictured…",
"Your deepest fantasy is already fully written…". None of them ask
"would you actually do this", and none mention doing it with the people
you're being compared to.

Consequence for the group feature: a "yes" on `group_sex` means *this
person has fantasised about group sex*, **not** *this person is willing to
have group sex with you two*. Presenting it as the latter is exactly the
fantasy→willingness conflation the spec says to avoid. So the comparison
classifies these as curiosity/fantasy signals, and treats **expressed
willingness for a specific encounter as "not assessed"** by the quiz —
something the participants must establish in conversation, not something
the app infers.

## Verdicts on the database-review items (1–5)

Searched every `.py` in the tree and all of git history. The only quiz
version ever written is `rbtl_v4_*`. Openness is
`round(total_pts / max_pts * 100)` where each answer contributes a fixed
`pts` of 0/2/3/5. A saved `dim_scores` is exactly
`{ranked_cats, top25, selected, hd_signals, insight, shown_to_matches}`.

| # | Claim | Verdict |
|---|---|---|
| 1 | Voyeurism feeds exhibitionism scores | **Confirmed** (see D1). Real and fixed. |
| 2 | Historical vs newer versions use inconsistent dimension-weight arrays | **Cannot reproduce.** There is no dimension-weight array in this codebase, in any version, ever. No `weights`, no per-dimension structure. Only one version (`rbtl_v4`) has ever been written. |
| 3 | User 18: stored 18% vs 60% normalised | **Cannot reproduce from code.** There is no second normalisation path to disagree with the stored value, and I can't read user 18's actual row from this environment. Needs the real stored row to explain (see below). |
| 4 | All ten questions' primary dimension = `dynamic` | **Not applicable.** Questions carry no "primary dimension" field at all. Hidden-desire questions carry a `signal`; scenario questions carry only `pts`. There is no per-question dimension to be wrong. |
| 5 | Control/verbal scores zero despite positive answers | **Not applicable.** There are no "control"/"verbal" score dimensions in the engine. (`verbal_arousal` exists only as one hidden-desire *signal name*, not a scored dimension.) |

**Bottom line:** items 2, 4 and 5 describe a dimension-weighted scoring
engine that this codebase does not contain and never has. Item 3 can't be
checked without user 18's actual stored `dim_scores` / `answers` JSON,
which isn't reachable from this environment. I did **not** fabricate a
matching engine or "confirm" defects I couldn't reproduce, and I changed
no historical rows. If those findings came from a real stored row, the
most likely sources are a *different* deployment/schema than this repo, or
a misread of the JSON — both resolvable by pasting the row.

## Defects found (in this codebase)

### D1 — Exhibitionism miscategorised as voyeurism (the spec's item 1)
`Pages/what_would_you_do.py` `_SIGNAL_CATEGORY_MAP` routes
`exhib_active` (being *watched*) to the porn category **"Voyeur"**
(watching *others*). Being watched and watching are opposites; this
inflates "Voyeur" recommendations for exhibitionists.
**Fix:** drop "Voyeur" from the `exhib_active` mapping. (Applied.)

### D2 — No voyeurism signal existed → RESOLVED
There was a `exhib_active` signal (being watched) but **no voyeurism
signal** (wanting to watch), so the watch↔be-watched complement couldn't be
evaluated.
**Fix:** added question `hd_13` (signal `voyeur_active`) mapped to the
`Voyeur` category, plus a `(exhib_active, voyeur_active)` complement. The
group comparison now assesses voyeurism directly and surfaces a
"watch ↔ be watched" complement (3+ pods only, aggregate, no attribution).
Users whose latest result predates `hd_13` still read *not assessed* for
voyeurism — never inferred.

### D3 — Answer strength is thrown away before comparison
`Pages/what_would_you_do.py::_hd_signal_str` stores signals as
`signal:strong` / `signal:yes`, but `social_db::_quiz_summary` splits on
`:` and keeps only the name, collapsing "yes" and "strongly" and dropping
"maybe" (curious) entirely. The curiosity-vs-stronger distinction the spec
needs is lost.
**Fix:** `_quiz_summary` now preserves per-signal strength
(`curious` / `into` / `strong`) in a new `strengths` map, while keeping the
old `signals` list unchanged so existing matching math is untouched.
(Applied.)

### D4 — "maybe" (curious) is never persisted
`_hd_signal_str` only emits "yes"/"strongly" answers, so a "maybe"
(curious) answer is indistinguishable from "not asked" in storage.
**Status:** documented, not retro-fixed (would need rewriting history /
a quiz-version bump). The group feature therefore surfaces curiosity only
where it was recorded, and otherwise reports *Not assessed* rather than
*Not interested* — honouring "distinguish unavailable from negative".

### D5 — Version coverage
`load_quiz_summaries` matches `quiz_type LIKE 'rbtl_v4_%'` only. Results
from older quiz versions are treated as absent. This is deliberate (v4
changed the questions, so cross-version signal names aren't comparable),
but it means a user whose only result is pre-v4 reads as *Not assessed*,
not *Not interested*. The group feature preserves that distinction.

### D6 — Direct answers vs calculated archetype
The openness archetype ("Already Decided", etc.) is a *calculated* label
from scenario points, separate from the *direct* hidden-desire answers.
Per the spec, the group comparison classifies **only from direct answers**
and never from the archetype or the openness percentage.

## What the comparison can and cannot say (from quiz data alone)

| Category | Source | Result |
|---|---|---|
| Group sex / threesomes | `group_sex` direct answer | assessable (as fantasy) |
| Exhibitionism | `exhib_active` direct answer | assessable (as fantasy) |
| Control / role (take vs give up) | `dom_active`/`sub_active` | assessable; complementary |
| Voyeurism | — | **Not assessed** (D2) |
| Partner sharing | — | Not assessed |
| Participation vs observation | partial (dom/sub only) | mostly Not assessed |
| Group configuration (MFM/FMF) | — | Not assessed |
| Expressed willingness | — | **Not assessed** (by design) |
| Boundaries / conflict | "nope" answers | assessable |

This is intentionally conservative: the feature shows genuine fantasy
overlap and flags everything else as a conversation to have, rather than
manufacturing compatibility the data doesn't support.
