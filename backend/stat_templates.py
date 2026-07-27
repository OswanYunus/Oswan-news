"""
stat_templates.py

Defines, per position group, which statistics are considered when computing
an OBJECTIVE "greatest of" ranking.

Design rule (per product spec): only use stats that are directly measured
from match data (duels, passes, shots, xG, etc.) plus achievements that are
themselves derived purely from the numbers (e.g. "top scorer of the
tournament" -- computed straight from goal counts). We deliberately exclude
panel-voted honours (Ballon d'Or, FIFA Best, team-of-the-tournament, etc.)
because those are subjective inputs, not objective performance data.

Each stat entry:
    key            -> column name in the aggregated player_totals table
    label          -> human readable label for the UI
    per90          -> if True, value is normalised to per-90-minutes before scoring
    weight         -> importance in the composite "greatest of" score
    higher_is_better -> True for almost everything; False for e.g. goals conceded
    display        -> "count" | "percent" | "decimal"
    headline       -> if True, shown on the compact player card (not just the drawer)
"""

POSITION_GROUPS = ["GK", "CB", "AM", "ST"]

POSITION_LABELS = {
    "GK": "Goalkeeper",
    "CB": "Centre Back",
    "AM": "Attacking Midfielder",
    "ST": "Striker",
}

# Maps raw StatsBomb / general position strings to our 4 MVP groups.
# Extend this as more granular templates (FB, WM, DM, CM, W) are added later.
RAW_POSITION_TO_GROUP = {
    "Goalkeeper": "GK",

    "Center Back": "CB",
    "Left Center Back": "CB",
    "Right Center Back": "CB",

    "Center Attacking Midfield": "AM",
    "Left Attacking Midfield": "AM",
    "Right Attacking Midfield": "AM",

    "Center Forward": "ST",
    "Left Center Forward": "ST",
    "Right Center Forward": "ST",
    "Striker": "ST",
    "Secondary Striker": "ST",
}

MIN_MINUTES_BY_GROUP = {
    "GK": 180,
    "CB": 180,
    "AM": 150,
    "ST": 150,
}

# Minutes at which a player's sample is treated as "fully reliable" (no
# shrinkage applied). Below this, composite scores are discounted so a
# short standout cameo can't outrank a full tournament of consistency on
# per-90 rate stats alone. Roughly ~5-6 full matches.
RELIABLE_MINUTES_BY_GROUP = {
    "GK": 540,
    "CB": 540,
    "AM": 450,
    "ST": 450,
}

STAT_TEMPLATES = {
    "GK": [
        dict(key="saves", label="Saves / 90", per90=True, weight=1.2, higher_is_better=True, display="count", headline=True),
        dict(key="save_pct", label="Save %", per90=False, weight=1.5, higher_is_better=True, display="percent", headline=True),
        dict(key="clean_sheets", label="Clean Sheets", per90=False, weight=1.3, higher_is_better=True, display="count", headline=True),
        dict(key="goals_conceded_per90", label="Goals Conceded / 90", per90=False, weight=1.0, higher_is_better=False, display="decimal", headline=True),
        dict(key="claims", label="Crosses/Claims Won / 90", per90=True, weight=0.6, higher_is_better=True, display="count", headline=False),
        dict(key="pass_completion_pct", label="Pass Completion %", per90=False, weight=0.4, higher_is_better=True, display="percent", headline=False),
    ],
    "CB": [
        dict(key="tackles_won", label="Tackles Won / 90", per90=True, weight=1.0, higher_is_better=True, display="count", headline=True),
        dict(key="aerial_win_pct", label="Aerial Duel Win %", per90=False, weight=1.3, higher_is_better=True, display="percent", headline=True),
        dict(key="interceptions_won", label="Interceptions / 90", per90=True, weight=1.0, higher_is_better=True, display="count", headline=True),
        dict(key="clearances", label="Clearances / 90", per90=True, weight=0.7, higher_is_better=True, display="count", headline=True),
        dict(key="clean_sheets", label="Clean Sheets", per90=False, weight=1.1, higher_is_better=True, display="count", headline=False),
        dict(key="pass_completion_pct", label="Pass Completion %", per90=False, weight=0.6, higher_is_better=True, display="percent", headline=False),
        dict(key="duel_win_pct", label="Overall Duel Win %", per90=False, weight=0.9, higher_is_better=True, display="percent", headline=False),
    ],
    "AM": [
        dict(key="goals_per90", label="Goals / 90", per90=False, weight=1.1, higher_is_better=True, display="decimal", headline=True),
        dict(key="assists_per90", label="Assists / 90", per90=False, weight=1.2, higher_is_better=True, display="decimal", headline=True),
        dict(key="key_passes", label="Key Passes / 90", per90=True, weight=1.1, higher_is_better=True, display="count", headline=True),
        dict(key="xg_per90", label="xG / 90", per90=False, weight=0.9, higher_is_better=True, display="decimal", headline=True),
        dict(key="dribbles_completed", label="Dribbles Completed / 90", per90=True, weight=0.9, higher_is_better=True, display="count", headline=False),
        dict(key="dribble_success_pct", label="Dribble Success %", per90=False, weight=0.5, higher_is_better=True, display="percent", headline=False),
        dict(key="pass_completion_pct", label="Pass Completion %", per90=False, weight=0.4, higher_is_better=True, display="percent", headline=False),
    ],
    "ST": [
        dict(key="goals_per90", label="Goals / 90", per90=False, weight=1.5, higher_is_better=True, display="decimal", headline=True),
        dict(key="xg_per90", label="xG / 90", per90=False, weight=1.1, higher_is_better=True, display="decimal", headline=True),
        dict(key="shot_conversion_pct", label="Shot Conversion %", per90=False, weight=1.0, higher_is_better=True, display="percent", headline=True),
        dict(key="assists_per90", label="Assists / 90", per90=False, weight=0.7, higher_is_better=True, display="decimal", headline=True),
        dict(key="dribbles_completed", label="Dribbles Completed / 90", per90=True, weight=0.5, higher_is_better=True, display="count", headline=False),
        dict(key="goals_total", label="Total Goals (tournament)", per90=False, weight=0.4, higher_is_better=True, display="count", headline=False),
    ],
}

# Objective, data-derived "achievements" -- NOT panel-voted awards.
# Computed straight from the ingested numbers at query time.
OBJECTIVE_ACHIEVEMENTS = {
    "top_scorer": "Most goals in the dataset (Golden Boot equivalent, derived from goal counts)",
    "top_assister": "Most assists in the dataset",
    "best_gk_save_pct": "Highest save percentage among qualifying goalkeepers",
}