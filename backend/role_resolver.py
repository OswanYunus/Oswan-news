"""
role_resolver.py

This is the "translation" layer described in the product spec: it takes
whatever a user typed -- correct terminology, slang, abbreviations, or
outright misspellings -- and resolves it to:

  1. a canonical position group (GK / CB / AM / ST for the MVP)
  2. a query intent (goat / stat_lookup / compare / unknown)
  3. an optional specific stat the user explicitly asked about

No LLM call is required for the common cases; this keeps the core "someone
mistypes a position" pathway fast and free. rapidfuzz handles typos and
partial phrasing (e.g. "sentre back", "attaking midfeilder", "AMF").
"""

import re
from rapidfuzz import fuzz, process

# ---------------------------------------------------------------------------
# Position synonym dictionary. Add new phrasings here as you observe them in
# real user queries -- this list is the main lever for "understanding" users.
# ---------------------------------------------------------------------------
POSITION_SYNONYMS = {
    "GK": [
        "goalkeeper", "goal keeper", "keeper", "goalie", "gk",
        "shot stopper", "shotstopper", "netminder", "net minder", "custodian",
    ],
    "CB": [
        "centre back", "center back", "centreback", "centerback", "cb",
        "central defender", "central defence", "central defense",
        "stopper", "sweeper", "cd",
    ],
    "AM": [
        "attacking midfielder", "attacking midfield", "amf", "am", "cam",
        "attacking mid", "number 10", "no 10", "no. 10", "#10", "10",
        "playmaker", "trequartista", "second striker", "shadow striker",
        "creative midfielder", "attacking-midfielder",
    ],
    "ST": [
        "striker", "forward", "centre forward", "center forward", "cf",
        "number 9", "no 9", "no. 9", "#9", "9", "st",
        "target man", "poacher", "centre-forward", "goal scorer", "goalscorer",
    ],
}

# Flatten into (phrase -> group) for fuzzy search
_ALL_PHRASES = []
_PHRASE_TO_GROUP = {}
for group, phrases in POSITION_SYNONYMS.items():
    for p in phrases:
        _ALL_PHRASES.append(p)
        _PHRASE_TO_GROUP[p] = group

# ---------------------------------------------------------------------------
# Specific stat synonyms, for queries like "who has the most assists ever"
# where the user wants a raw stat leaderboard rather than a weighted GOAT
# composite for a position.
# ---------------------------------------------------------------------------
STAT_SYNONYMS = {
    "goals_total": ["goals", "goal scorer", "most goals", "goalscorer"],
    "assists_per90": ["assists", "most assists", "assist king", "playmaking"],
    "xg_per90": ["xg", "expected goals", "x g"],
    "tackles_won": ["tackles", "most tackles", "tackling"],
    "aerial_win_pct": ["aerial duels", "aerial duel wins", "headers won", "aerial dominance"],
    "clean_sheets": ["clean sheets", "shutouts"],
    "dribbles_completed": ["dribbles", "most dribbles", "dribbling", "take-ons"],
    "save_pct": ["save percentage", "saves percentage", "shot stopping"],
}
_ALL_STAT_PHRASES = []
_STAT_PHRASE_TO_KEY = {}
for key, phrases in STAT_SYNONYMS.items():
    for p in phrases:
        _ALL_STAT_PHRASES.append(p)
        _STAT_PHRASE_TO_KEY[p] = key

GOAT_TRIGGERS = ["greatest", "best", "goat", "g.o.a.t", "all time", "all-time", "ever", "history"]
COMPARE_TRIGGERS = [" vs ", " versus ", " or ", " compared to ", " better than "]
ALL_TIME_TRIGGERS = ["all time", "all-time", "ever", "history", "goat", "g.o.a.t"]
DATASET_SCOPE_TRIGGERS = [
    "this tournament", "the tournament", "world cup 2022", "2022 world cup",
    "current dataset", "this dataset", "ingested data", "statsbomb data",
]
SUBJECTIVE_TRIGGERS = ["underrated", "overrated", "clutch", "complete", "prime", "better than"]

POSITION_MATCH_THRESHOLD = 72  # rapidfuzz token_set_ratio, 0-100
STAT_MATCH_THRESHOLD = 78

# Words that carry no position/stat signal. Stripped before fuzzy matching so
# that a long sentence like "who is the goat attaking midfeilder" reduces to
# just "attaking midfeilder" -- this makes the fuzzy score reflect the actual
# position phrase instead of being diluted by filler words.
STOPWORDS = {
    "who", "is", "the", "a", "an", "of", "in", "at", "on", "to", "for",
    "greatest", "best", "goat", "ever", "all", "time", "history",
    "player", "players", "soccer", "football", "world", "footballer",
    "that", "played", "playing", "plays", "was", "were",
    "this", "tournament", "season", "competition", "cup", "event",
    "currently", "right", "now", "today",
}


def _content_words(q: str) -> str:
    tokens = [t for t in q.split() if t not in STOPWORDS]
    return " ".join(tokens) if tokens else q


def _clean(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9#. ]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text


def resolve_position(query: str):
    """
    Returns (group, matched_phrase, score) or (None, None, 0) if nothing
    scores above threshold. Handles typos and abbreviations via fuzzy
    matching rather than exact dictionary lookup.
    """
    q = _clean(query)

    # Fast path: exact / substring hit on a synonym phrase.
    # Short codes (st, am, cb, gk, 9, 10, #9...) must match on WORD BOUNDARIES
    # only, otherwise "st" would false-match inside "best"/"most"/"greatest".
    # Longer multi-word phrases are safe to match as plain substrings.
    for phrase in sorted(_ALL_PHRASES, key=len, reverse=True):
        if " " in phrase and len(phrase) > 3:
            if phrase in q:
                return _PHRASE_TO_GROUP[phrase], phrase, 100
        else:
            if re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", q):
                return _PHRASE_TO_GROUP[phrase], phrase, 100

    # Fuzzy path: handles misspellings like "sentre back", "attaking midfeilder".
    # Strip stopwords first so filler words don't dilute the match score.
    content = _content_words(q)
    best = process.extractOne(content, _ALL_PHRASES, scorer=fuzz.token_set_ratio)
    if best and best[1] >= POSITION_MATCH_THRESHOLD:
        phrase = best[0]
        return _PHRASE_TO_GROUP[phrase], phrase, best[1]

    return None, None, 0


def resolve_stat_focus(query: str):
    """Returns (stat_key, matched_phrase, score) if the user named a specific stat."""
    q = _clean(query)
    for phrase in sorted(_ALL_STAT_PHRASES, key=len, reverse=True):
        if phrase in q:
            return _STAT_PHRASE_TO_KEY[phrase], phrase, 100
    best = process.extractOne(q, _ALL_STAT_PHRASES, scorer=fuzz.token_set_ratio)
    if best and best[1] >= STAT_MATCH_THRESHOLD:
        return _STAT_PHRASE_TO_KEY[best[0]], best[0], best[1]
    return None, None, 0


def classify_intent(query: str) -> str:
    q = _clean(query)
    for trig in COMPARE_TRIGGERS:
        if trig.strip() in q.split() or trig in f" {q} ":
            return "compare"
    if any(trig in q for trig in SUBJECTIVE_TRIGGERS):
        return "subjective"
    for trig in GOAT_TRIGGERS:
        if trig in q:
            return "goat"
    if any(w in q for w in ["who has", "who scored", "who leads", "leaderboard", "most", "highest", "top"]):
        return "stat_lookup"
    return "goat"  # default assumption for an ambiguous "who is the ... player" question


def detect_time_scope(query: str, intent: str) -> str:
    """Return all_time, dataset, or ambiguous.

    The local database currently contains selected StatsBomb Open Data matches,
    not full careers. Treat broad GOAT wording as all-time unless the user
    explicitly narrows the scope to the ingested dataset/tournament.
    """
    q = _clean(query)
    if any(trig in q for trig in DATASET_SCOPE_TRIGGERS):
        return "dataset"
    if any(trig in q for trig in ALL_TIME_TRIGGERS):
        return "all_time"
    if intent == "goat" and any(trig in q for trig in ["greatest", "best"]):
        return "all_time"
    return "ambiguous"


def extract_compare_names(query: str):
    """Best-effort split for prompts like 'Is Kane better than Haaland?'."""
    q = query.strip()

    def clean_name(value: str) -> str:
        value = re.sub(r"^(who\s+is|who's|is)\s+", "", value.strip(), flags=re.IGNORECASE)
        for phrase in DATASET_SCOPE_TRIGGERS + ALL_TIME_TRIGGERS:
            value = re.sub(rf"\b{re.escape(phrase)}\b", "", value, flags=re.IGNORECASE)
        value = re.sub(r"\s+", " ", value)
        return value.strip(" ?.,")

    patterns = [
        r"^\s*is\s+(.+?)\s+better\s+than\s+(.+?)\??\s*$",
        r"^\s*(.+?)\s+vs\.?\s+(.+?)\??\s*$",
        r"^\s*(.+?)\s+versus\s+(.+?)\??\s*$",
        r"^\s*(.+?)\s+or\s+(.+?)\??\s*$",
        r"^\s*(.+?)\s+compared\s+to\s+(.+?)\??\s*$",
    ]
    for pattern in patterns:
        m = re.match(pattern, q, flags=re.IGNORECASE)
        if m:
            left = clean_name(m.group(1))
            right = clean_name(m.group(2))
            return [left, right]
    return []


def resolve_query(query: str) -> dict:
    """
    Main entry point used by the API layer. Combines position + stat + intent
    resolution into a single structured object the aggregation engine can
    consume deterministically.
    """
    position_group, position_phrase, position_score = resolve_position(query)
    stat_key, stat_phrase, stat_score = resolve_stat_focus(query)
    intent = classify_intent(query)
    time_scope = detect_time_scope(query, intent)
    compare_names = extract_compare_names(query) if intent == "compare" else []

    # "greatest soccer player of all time" with no position detected ->
    # explicitly flagged so the API can ask the user to narrow by position,
    # rather than silently guessing.
    needs_clarification = position_group is None and intent in ("goat", "stat_lookup")

    return {
        "raw_query": query,
        "intent": intent,
        "position_group": position_group,
        "position_match": position_phrase,
        "position_confidence": position_score,
        "stat_focus": stat_key,
        "stat_match": stat_phrase,
        "stat_confidence": stat_score,
        "time_scope": time_scope,
        "compare_names": compare_names,
        "needs_clarification": needs_clarification,
    }
