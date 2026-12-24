"""
wwyd_scenarios.py — AI-generated scenarios for What Would You Do.

Builds the per-audience scenario batches in the background, and falls back to
static scenarios when OpenAI is unavailable. The page (Pages/what_would_you_do.py)
renders what this module returns.
"""

import json
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import streamlit as st
from openai import OpenAI


SCENARIO_COUNT = 7


_QUESTION_ANGLES = [
    "Focus on the physical tension in the moment — what the body does before the decision is made.",
    "Focus on the moment right before — the anticipation, not the act.",
    "Focus on what hasn't been said out loud yet but is clearly being thought.",
    "Focus on the honesty required to answer this truthfully.",
    "Focus on what giving in to this would actually feel like.",
    "Focus on the desire itself — specific, embodied, not abstract.",
    "Focus on the secret being kept and what keeping it costs.",
    "Focus on what it would feel like to finally stop pretending this isn't interesting.",
    "Focus on the gap between what was said and what was meant.",
    "Focus on the version of themselves they're not showing their partner.",
    "Focus on what saying yes to this would actually require.",
    "Focus on the arousal that hasn't been admitted to yet.",
]


_SCENARIO_THEMES = [
    # Attraction within existing relationships
    "a slow attraction developing toward someone in their social circle while in a committed relationship — the kind that builds over months before it's undeniable",
    "realising they're physically attracted to their partner's close friend — and noticing the feeling is mutual",
    "discovering their partner has been fantasising about someone specific — and being more turned on than upset",

    # Fantasy and desire
    "a recurring sexual fantasy they've never acted on but can't stop thinking about — specific enough that they know exactly how it would go",
    "wanting to be completely sexually dominated — or to completely dominate someone — and not knowing how to bring it up",
    "a kink they discovered accidentally that they now think about constantly",
    "watching a type of content they'd never admit to and realising it reveals something true about what they actually want",

    # Non-monogamy and openness
    "a couple who keeps having the same hypothetical conversation about opening their relationship — and both of them know it's not really hypothetical anymore",
    "being genuinely excited at the thought of their partner sleeping with someone else — and not knowing what to do with that feeling",
    "wanting to bring a third person into their sex life and not knowing how to start the conversation",
    "an open relationship arrangement that went further than either person expected — and both want it to happen again",

    # Encounters and temptation
    "a near-encounter with someone they'd been attracted to for years — it almost happened, and the fact that it didn't still comes back",
    "meeting someone and immediately, viscerally knowing exactly how this could go if both of them wanted it to",
    "a work trip where something almost happened — the line was never technically crossed but it came closer than they've admitted",
    "running into an ex who clearly still wants them — and realising the feeling isn't entirely gone",

    # Communication and honesty gaps
    "wanting something specific in bed they've never asked for — not because they're ashamed, but because asking would mean admitting how much they want it",
    "the sex life they actually want versus the one they've settled into — and the distance between the two",
    "a boundary that has shifted without either person formally acknowledging it",
    "something they said no to years ago that they'd say yes to now — and haven't told their partner",

    # Group and voyeurism
    "genuinely imagining what sex with multiple people at the same time would feel like — not as an abstract idea but as a specific scenario",
    "being watched during sex — by a third person who's there specifically to watch — and finding the idea more compelling than expected",
    "watching their partner with someone else and being turned on rather than threatened",

    # Identity and self-discovery
    "attraction to someone of a gender they haven't been with before — and not being sure what to do with that",
    "discovering something about their own desires from a single moment of arousal they didn't expect",
    "the version of themselves sexually that their partner has never seen — and whether they want to show it",

    # Specific charged situations
    "a massage that both people let go further than it should have — and neither has mentioned it since",
    "a moment during a group social situation where eye contact with someone said everything that wasn't said out loud",
    "a sexting conversation that escalated faster than intended — and they weren't actually trying to stop it",
]


_SINGLE_THEMES = [
    "a casual link-up who asks, mid-kiss, what they've always wanted to try and never has",
    "a couple they met on a night out inviting them home — both of them, together",
    "a first date that skips dinner entirely because the texts beforehand already said everything",
    "someone across a party who hasn't stopped looking all night finally coming over to whisper exactly what they want",
    "a friend with benefits suggesting a blindfold, and the rules being that they can't ask what comes next",
    "a dating-app match who opens with the most specific, filthy message they've ever received — and it's exactly their type",
]


_PARTNER_WORDS = ("partner", "relationship", "couple who", "settled into", "either person formally")


def _audience(profile: dict | None) -> str:
    """Which scenarios fit: "single", "partnered", or "open" (poly: all of them)."""
    rel = (profile or {}).get("relationship_status", "")
    if rel in ("partnered", "married"):
        return "partnered"
    return "open" if rel == "poly" else "single"


def _themes_for(audience: str) -> list:
    if audience == "single":
        return [t for t in _SCENARIO_THEMES if not any(w in t for w in _PARTNER_WORDS)] + _SINGLE_THEMES
    if audience == "partnered":
        return list(_SCENARIO_THEMES)
    return _SCENARIO_THEMES + _SINGLE_THEMES


_GENDER_NEUTRAL_RULE = """CRITICAL — gender-neutral and orientation-inclusive:
- Use ONLY: 'you', 'your partner', 'someone', 'they', 'them', 'their', 'this person', 'another person'
- NEVER use: he, she, him, her, his, hers, boyfriend, girlfriend, husband, wife, man, woman, guy, girl
- The scenario and question must feel equally personal to ANY reader regardless of their gender, their partner's gender, or their sexual orientation
- Read every sentence back and ask: could a gay person, a straight person, a bisexual person, a non-binary person all see themselves in this equally? If not, rewrite."""


_ANSWER_OPTION_RULE = """ANSWER OPTIONS — sexually honest, not sanitised:
- Each option must feel like a private admission someone would think but never say in public
- The reader should recognise themselves in exactly one option and feel slightly caught out
- Be specific about desire — not 'I'd be open to it' but 'I've already thought about exactly how it would go'
- Use first person: 'I' and 'me'
- Be sexual where the scenario calls for it — don't water it down
- Each option: one sentence, max 22 words
- Scale: pts 0 = firm honest boundary | pts 2 = turned on but holding back | pts 3 = already thinking about the specifics | pts 5 = decided, or has been here before"""


# A slow or stalled API call must not hold a quiz screen for minutes. The SDK default is
# 10 minutes; this gives up after 20 seconds, retries once, then uses the fallback path.
OPENAI_TIMEOUT_SECS = 20


def _openai_client(api_key: str) -> OpenAI:
    return OpenAI(api_key=api_key, timeout=OPENAI_TIMEOUT_SECS, max_retries=1)


def _get_client():
    key = st.secrets.get("OPENAI_API_KEY", "")
    if not key:
        raise RuntimeError("OPENAI_API_KEY not found in Streamlit secrets.")
    return _openai_client(key)


def _safe_json(raw):
    try:
        return json.loads(raw.strip().replace("```json", "").replace("```", "").strip())
    except Exception:
        return None


_prefetch_lock   = threading.Lock()


_prefetch_result = {}  # audience → list[scenario] once done | "loading" | "error"


_AUDIENCES = ("single", "partnered", "open")


_AUDIENCE_PROFILE = {"single": {"relationship_status": "single"},
                     "partnered": {"relationship_status": "partnered"},
                     "open": {"relationship_status": "poly"}}


def _run_prefetch(audience: str):
    try:
        key = st.secrets.get("OPENAI_API_KEY", "")
        if not key:
            with _prefetch_lock:
                _prefetch_result[audience] = "error"
            return
        scenarios = _generate_all_scenarios(key, _AUDIENCE_PROFILE[audience])
        with _prefetch_lock:
            _prefetch_result[audience] = scenarios
    except Exception:
        with _prefetch_lock:
            _prefetch_result[audience] = "error"


def _ensure_prefetch_started(audiences=_AUDIENCES):
    with _prefetch_lock:
        todo = [a for a in audiences if a not in _prefetch_result]
        for a in todo:
            _prefetch_result[a] = "loading"
    for a in todo:
        threading.Thread(target=_run_prefetch, args=(a,), daemon=True).start()


def _generate_one_scenario(theme: str, slot: int, api_key: str, profile: dict = None) -> dict | None:
    """Generate a single scenario + question. Personalized to user profile."""
    if profile is None:
        profile = {}
    
    client = _openai_client(api_key)
    angle  = random.choice(_QUESTION_ANGLES)

    # Build profile context for personalization
    rel_status = profile.get("relationship_status", "")
    rel_length = profile.get("relationship_length", "")
    gender = profile.get("gender_identity", "")
    attraction = profile.get("attraction", "")
    
    profile_context = ""
    if rel_status:
        profile_context += f"- Relationship: {rel_status}"
        if rel_length:
            profile_context += f" ({rel_length})"
        profile_context += "\n"
    if attraction:
        profile_context += f"- Attraction: {attraction}\n"
    
    if profile_context:
        profile_context = f"User context (for personalization):\n{profile_context}\nMake this scenario feel specifically written for someone in this situation."
    else:
        profile_context = "Create a universally resonant scenario."
    if _audience(profile) == "single":
        profile_context += "\nThe reader is SINGLE: never mention their partner, relationship or spouse. Use a link-up, a date, a match, a stranger or a friend instead."

    prompt = f"""You write scenarios for an adult desire quiz on an 18+ platform. No filters.

{profile_context}

Create ONE scenario about: {theme}
Angle: {angle}

TONE: A recognisable real-life moment that crosses a line.
A Tuesday night that went somewhere it shouldn't. Not fantasy. Not fiction.

RULES — non-negotiable:
- EXACTLY 2 sentences. No more.
- Present tense. Second person ("you").
- Explicit. Say what happened or what was wanted. Don't imply, don't euphemise.
- Concrete nouns. Specific actions. Real locations (bedroom, car, office, hotel room, bathroom).
- BANNED WORDS: lingering, breathless, tension, electricity, pulse, warmth, waves, sensation, blur, wonder, dance, thicken
- No metaphors. No em-dashes for drama. No ellipses.
- Stop at the moment of decision — not before, not after.

EXAMPLES OF WHAT YOU'RE WRITING:
- "You've been sleeping with your partner's friend for six weeks and you just got invited to their birthday dinner together."
- "You told them to stop, they slowed down just enough to check your face, and you pulled them back in."
- "Your coworker texts you at midnight asking if you're awake and you know exactly what it means because it's happened before."
- "You're in the bathroom at a party and someone you've wanted for two years knocks and asks if they can come in."

{_GENDER_NEUTRAL_RULE}

{_ANSWER_OPTION_RULE}

Return ONLY valid JSON:
{{"title":"Max 7 words. A statement. Could be a text message subject line.","text":"Exactly 2 sentences. Explicit. Specific. Present tense. Second person.","prompt":"One blunt question. Max 15 words. About what they actually want or did.","opts":[{{"t":"...","pts":0}},{{"t":"...","pts":2}},{{"t":"...","pts":3}},{{"t":"...","pts":5}}]}}"""
    
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        max_tokens=480,
        temperature=0.95,
        messages=[{"role": "user", "content": prompt}],
    )
    raw  = resp.choices[0].message.content.strip()
    data = _safe_json(raw)
    if not isinstance(data, dict) or not data.get("prompt") or len(data.get("opts", [])) < 4:
        return None
    return {
        "title":    data.get("title", "A scenario"),
        "text":     data.get("text", ""),
        "prompt":   data["prompt"],
        "opts":     data["opts"],
        "flair":    "Scenario",
        "avatar":   "V",
        "source":   "ai",
    }


def _generate_all_scenarios(api_key: str, profile: dict = None) -> list:
    """Generate all SCENARIO_COUNT scenarios in parallel."""
    if profile is None:
        profile = {}
    
    pool   = _themes_for(_audience(profile))
    themes = random.sample(pool, min(SCENARIO_COUNT, len(pool)))

    results = [None] * SCENARIO_COUNT

    def _gen(idx, theme):
        try:
            s = _generate_one_scenario(theme, idx, api_key, profile)
            return idx, s
        except Exception:
            return idx, None

    with ThreadPoolExecutor(max_workers=SCENARIO_COUNT) as pool:
        futures = {pool.submit(_gen, i, t): i for i, t in enumerate(themes)}
        try:
            for future in as_completed(futures, timeout=30):
                try:
                    idx, s = future.result()
                    results[idx] = s
                except Exception:
                    pass
        except Exception:
            pass

    # Filter Nones, fill any gaps with a safe fallback
    scenarios = [s for s in results if s]
    scenarios += _fallback_scenarios(SCENARIO_COUNT - len(scenarios),
                                     exclude_titles=[s.get("title") for s in scenarios],
                                     audience=_audience(profile))

    return scenarios[:SCENARIO_COUNT]


_FALLBACK_SCENARIOS = [
    {
        "title": "4am on the couch",
        "text": "You and someone you're close to have been talking until 4am, and their hand has been on your thigh for the last hour. Neither of you has mentioned it, and neither of you has moved.",
        "prompt": "What do you do next?",
        "opts": [
            {"t": "Stand up and say goodnight. Some lines stay uncrossed.", "pts": 0},
            {"t": "Stay exactly where I am and let them decide.", "pts": 2},
            {"t": "Put my hand on theirs so they know I've noticed.", "pts": 3},
            {"t": "Kiss them. I've been waiting an hour for an excuse.", "pts": 5},
        ],
    },
    {
        "title": "The fantasy that keeps coming back",
        "text": "There's a specific scenario you've thought about more than once. It involves a specific type of situation, a specific dynamic. You didn't choose it — it just keeps returning.",
        "prompt": "How far have you actually let yourself go with this in your head?",
        "opts": [
            {"t": "I shut it down when it comes up. It's not something I want to explore.", "pts": 0},
            {"t": "I've thought about it but kept it surface level — never the full scenario.", "pts": 2},
            {"t": "I've played it out in detail. More than once.", "pts": 3},
            {"t": "I've played it out in detail and I'm actively looking for a way to make it real.", "pts": 5},
        ],
    },
    {
        "title": "Someone you probably shouldn't want",
        "text": "There's someone in your life — not a stranger, someone you interact with — that you're more attracted to than you've admitted. You've thought about what it would be like. You haven't done anything about it.",
        "prompt": "What's the most accurate thing about where you actually are with this?",
        "opts": [
            {"t": "I recognise the attraction and I'm not going to act on it. That's settled.", "pts": 0},
            {"t": "I notice it but I'm mostly good at not thinking about it.", "pts": 2},
            {"t": "I think about it more than I should and I'm not really trying to stop.", "pts": 3},
            {"t": "I've already thought through how it could happen. The attraction is mutual and we both know it.", "pts": 5},
        ],
    },

    {
        "title": "The text you almost sent",
        "text": "It's late and you've typed out exactly what you want to say to someone you shouldn't be texting. Your thumb is over send. You've done this before and deleted it every time.",
        "prompt": "What happens this time?",
        "opts": [
            {"t": "I delete it. Some things are better left in drafts.", "pts": 0},
            {"t": "I delete it, then screenshot the draft so I don't lose it.", "pts": 2},
            {"t": "I send something softer and wait to see if they bite.", "pts": 3},
            {"t": "I send it exactly as written. I'm done pretending.", "pts": 5},
        ],
    },
    {
        "title": "Your partner asks what you really want", "who": "partnered",
        "text": "Your partner asks, sincerely, if there's anything you've always wanted to try and never said. They mean it. They're waiting for an answer.",
        "prompt": "What do you actually tell them?",
        "opts": [
            {"t": "Honestly, nothing. What we have is what I want.", "pts": 0},
            {"t": "Something small and safe, and I keep the real answer to myself.", "pts": 2},
            {"t": "A hint of the real thing, to see how they react.", "pts": 3},
            {"t": "The whole thing, in detail. I've been waiting for them to ask.", "pts": 5},
        ],
    },
    {
        "title": "The hotel bar, the last round",
        "text": "You're away for work and someone at the hotel bar has been talking to you for two hours. They mention their room number without being asked.",
        "prompt": "Where's your head when you get in the elevator?",
        "opts": [
            {"t": "On my own floor. It was a nice conversation and that's all.", "pts": 0},
            {"t": "Flattered, and replaying it more than I'd admit.", "pts": 2},
            {"t": "Doing the maths on what I'd say if I knocked.", "pts": 3},
            {"t": "I already pressed their floor.", "pts": 5},
        ],
    },
    {
        "title": "Someone wants to watch", "who": "partnered",
        "text": "Someone you trust tells you they'd love to just watch you with your partner. No touching, no pressure. They'd only be in the room.",
        "prompt": "What's your honest first reaction?",
        "opts": [
            {"t": "A clear no. That's not for me.", "pts": 0},
            {"t": "No, but I noticed I didn't hate the idea.", "pts": 2},
            {"t": "I've already pictured how it would go.", "pts": 3},
            {"t": "I'd want to set a date.", "pts": 5},
        ],
    },
    {
        "title": "The ex who still knows you",
        "text": "An ex messages out of nowhere: they still think about one specific night. You know exactly which one. You think about it too.",
        "prompt": "How do you reply?",
        "opts": [
            {"t": "I don't. That door is closed.", "pts": 0},
            {"t": "Something friendly and vague, and I reread their message twice.", "pts": 2},
            {"t": "I admit I remember it, and let them take the next step.", "pts": 3},
            {"t": "I ask when they're free.", "pts": 5},
        ],
    },
    {
        "title": "Three of you, one night", "who": "partnered",
        "text": "You and your partner have joked about a threesome for months. Tonight a friend you both like stays over, and the joke suddenly isn't one.",
        "prompt": "What do you want to happen?",
        "opts": [
            {"t": "Nothing. The joke was a joke.", "pts": 0},
            {"t": "I'd be curious, but I'd never be the one to start it.", "pts": 2},
            {"t": "I'd give my partner a look that says I'm in if they are.", "pts": 3},
            {"t": "I'd make the first move myself.", "pts": 5},
        ],
    },
    {
        "title": "Handing over control",
        "text": "Someone you're seeing asks if you'd let them take complete control for one night: what you wear, what you do, when you're allowed to finish.",
        "prompt": "What's your answer?",
        "opts": [
            {"t": "No. I don't hand over that kind of control.", "pts": 0},
            {"t": "Maybe, if we talked it through a lot first.", "pts": 2},
            {"t": "Yes, and I'm already thinking about what they'd make me do.", "pts": 3},
            {"t": "Yes. I've wanted someone to ask me that for years.", "pts": 5},
        ],
    },
    {
        "title": "The open-relationship conversation", "who": "partnered",
        "text": "Your partner brings up opening the relationship, very carefully, like they've rehearsed it. They say they'd only do it if you wanted to as well.",
        "prompt": "Where do you land?",
        "opts": [
            {"t": "It's a no. Monogamy matters to me.", "pts": 0},
            {"t": "I say I'll think about it, and I actually do.", "pts": 2},
            {"t": "I'm relieved, because I've been thinking the same thing.", "pts": 3},
            {"t": "I already have someone in mind.", "pts": 5},
        ],
    },
    {
        "title": "Two of them, one invitation", "who": "single",
        "text": "A couple you've been dancing with all night lean in and ask if you want to come home with them. They're both looking at you, and they've clearly talked about this already.",
        "prompt": "What's your honest answer?",
        "opts": [
            {"t": "No thanks. One person at a time is my limit.", "pts": 0},
            {"t": "I say no, but I think about it the whole way home.", "pts": 2},
            {"t": "I ask what exactly they have in mind.", "pts": 3},
            {"t": "I'm already calling the car.", "pts": 5},
        ],
    },
    {
        "title": "The first message", "who": "single",
        "text": "A new match skips hello and tells you, in detail, what they want to do to you on the first date. It's exactly your type of filthy.",
        "prompt": "How do you reply?",
        "opts": [
            {"t": "I unmatch. Say hi first.", "pts": 0},
            {"t": "Something playful that doesn't answer, and I read it twice.", "pts": 2},
            {"t": "I tell them what I'd add to their list.", "pts": 3},
            {"t": "I ask if they're free tonight.", "pts": 5},
        ],
    },
    {
        "title": "Dinner is cancelled", "who": "single",
        "text": "An hour before your first date they text: forget the restaurant, come straight to mine. You both know what that means.",
        "prompt": "What do you do?",
        "opts": [
            {"t": "Insist on the restaurant. I like to meet people first.", "pts": 0},
            {"t": "Go to the restaurant, but I'm not planning to stay long.", "pts": 2},
            {"t": "Go to theirs, and dress for it.", "pts": 3},
            {"t": "Go to theirs. I was going to suggest it myself.", "pts": 5},
        ],
    },
    {
        "title": "The blindfold rule", "who": "single",
        "text": "Your friend with benefits pulls out a blindfold and says tonight you don't get to see or ask what comes next. You only get to say stop.",
        "prompt": "What's your first reaction?",
        "opts": [
            {"t": "No. I need to see what's happening.", "pts": 0},
            {"t": "Nervous, but I let them put it on.", "pts": 2},
            {"t": "Already turned on before it's even tied.", "pts": 3},
            {"t": "I've been hoping someone would ask me this.", "pts": 5},
        ],
    },
    {
        "title": "Across the room", "who": "single",
        "text": "Someone at the party has been watching you all night. They finally walk over, lean in and whisper exactly what they want to do to you in the bathroom.",
        "prompt": "Where does this go?",
        "opts": [
            {"t": "Nowhere. I laugh it off and find my friends.", "pts": 0},
            {"t": "I tell them to get my number first.", "pts": 2},
            {"t": "I tell them to go first and I'll follow in a minute.", "pts": 3},
            {"t": "I take their hand and lead the way.", "pts": 5},
        ],
    },
    {
        "title": "What you watch when you're alone",
        "text": "You catch yourself watching the same kind of thing over and over, something that doesn't match how you'd describe yourself.",
        "prompt": "What do you make of it?",
        "opts": [
            {"t": "Nothing. It's fantasy and it stays fantasy.", "pts": 0},
            {"t": "It's a bit uncomfortable, so I try not to think about it.", "pts": 2},
            {"t": "It's telling me something, and I'm starting to listen.", "pts": 3},
            {"t": "I know exactly what it means, and I want to try it for real.", "pts": 5},
        ],
    },
]


def _fallback_scenarios(n: int, exclude_titles=(), audience: str = "open") -> list:
    """n distinct static scenarios (gender-neutral) that fit this person's situation."""
    pool = [f for f in _FALLBACK_SCENARIOS if f["title"] not in set(exclude_titles)
            and (audience == "open" or f.get("who", audience) == audience)]
    picked = random.sample(pool, min(n, len(pool)))
    return [{k: v for k, v in f.items() if k != "who"} for f in picked]


# How long the quiz's first screen waits for the background batch before it uses
# the built-in scenarios. Generating a batch on the spot can take ~30 seconds.
SCENARIO_WAIT_SECS = 1.5


def get_scenarios() -> list:
    """Prefetched AI scenarios for this person if they're ready in a moment, else built-in ones."""
    profile  = st.session_state.get("wwyd_profile", {})
    audience = _audience(profile)
    deadline = time.time() + SCENARIO_WAIT_SECS
    while time.time() < deadline:
        with _prefetch_lock:
            val = _prefetch_result.get(audience)
        if val not in (None, "loading"):
            break
        time.sleep(0.05)

    with _prefetch_lock:
        val = _prefetch_result.get(audience)
        if val and val not in ("loading", "error"):
            del _prefetch_result[audience]      # each batch is used once
    if val and val not in ("loading", "error"):
        _ensure_prefetch_started((audience,))
        return val

    # Not ready: start another batch for next time and use the built-in scenarios now.
    _ensure_prefetch_started((audience,))
    return _fallback_scenarios(SCENARIO_COUNT, audience=audience)

