"""
aggregation_engine.py

Turns the raw per-player totals in soccergpt.db into an OBJECTIVE ranking for
a given position group (or a single named stat). No subjective inputs
(awards panels, "trophies won", reputation) enter this calculation --
only measured performance numbers, normalised so metrics with different
scales (a percentage vs. a per-90 count) can be combined fairly.

Method:
  1. Filter to players in the position group who cleared a minimum-minutes
     threshold (avoids one great cameo appearance topping the charts).
  2. Compute each template stat, per-90 where relevant.
  3. Z-score normalise each stat across the qualifying pool.
  4. Weighted sum of z-scores (weights from stat_templates.py) = composite score.
  5. Rank descending. Return the winner plus the full breakdown so the
     reasoning is auditable, not a black box.
"""

import sqlite3
from pathlib import Path

import pandas as pd

from rapidfuzz import process, fuzz

from stat_templates import STAT_TEMPLATES, MIN_MINUTES_BY_GROUP, RELIABLE_MINUTES_BY_GROUP, POSITION_LABELS

DB_PATH = Path(__file__).parent / "soccergpt.db"


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def load_pool(position_group: str) -> pd.DataFrame:
    conn = _connect()
    query = """
        SELECT p.player_id AS player_id, p.name, p.team, p.position_group, p.primary_position,
               t.minutes_total, t.matches_played, t.goals_total, t.assists_total, t.key_passes,
               t.xg_total, t.shots_total, t.dribbles_attempted, t.dribbles_completed,
               t.tackles_won, t.tackles_attempted, t.aerials_won, t.aerials_attempted,
               t.interceptions_won, t.interceptions_attempted, t.clearances,
               t.passes_completed, t.passes_attempted, t.saves, t.shots_faced,
               t.goals_conceded, t.claims, t.clean_sheets, t.duels_won, t.duels_attempted
        FROM players p
        JOIN player_totals t ON p.player_id = t.player_id
        WHERE p.position_group = ?
    """
    df = pd.read_sql_query(query, conn, params=(position_group,))
    conn.close()
    return df


def load_all_players() -> pd.DataFrame:
    conn = _connect()
    query = """
        SELECT p.player_id AS player_id, p.name, p.team, p.position_group, p.primary_position,
               t.minutes_total, t.matches_played, t.goals_total, t.assists_total, t.key_passes,
               t.xg_total, t.shots_total, t.dribbles_attempted, t.dribbles_completed,
               t.tackles_won, t.tackles_attempted, t.aerials_won, t.aerials_attempted,
               t.interceptions_won, t.interceptions_attempted, t.clearances,
               t.passes_completed, t.passes_attempted, t.saves, t.shots_faced,
               t.goals_conceded, t.claims, t.clean_sheets, t.duels_won, t.duels_attempted
        FROM players p
        JOIN player_totals t ON p.player_id = t.player_id
    """
    df = pd.read_sql_query(query, conn)
    conn.close()
    return df


def _derive_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    minutes = df["minutes_total"].replace(0, pd.NA)
    per90_factor = 90.0 / minutes

    df["goals_per90"] = df["goals_total"] * per90_factor
    df["assists_per90"] = df["assists_total"] * per90_factor
    df["xg_per90"] = df["xg_total"] * per90_factor
    df["key_passes_per90"] = df["key_passes"] * per90_factor
    df["dribbles_completed_per90"] = df["dribbles_completed"] * per90_factor
    df["tackles_won_per90"] = df["tackles_won"] * per90_factor
    df["interceptions_won_per90"] = df["interceptions_won"] * per90_factor
    df["clearances_per90"] = df["clearances"] * per90_factor
    df["saves_per90"] = df["saves"] * per90_factor
    df["claims_per90"] = df["claims"] * per90_factor

    df["pass_completion_pct"] = (df["passes_completed"] / df["passes_attempted"].replace(0, pd.NA)) * 100
    df["dribble_success_pct"] = (df["dribbles_completed"] / df["dribbles_attempted"].replace(0, pd.NA)) * 100
    df["shot_conversion_pct"] = (df["goals_total"] / df["shots_total"].replace(0, pd.NA)) * 100
    df["duel_win_pct"] = (df["duels_won"] / df["duels_attempted"].replace(0, pd.NA)) * 100
    # Aerial win % is NOT reliably computable from StatsBomb open-data event
    # tagging alone (the "winner" side of a 50/50 aerial duel isn't always
    # logged symmetrically). Left as NA for MVP rather than guessed -- an
    # honest gap, not a silent approximation. A licensed Opta feed would
    # close this gap directly.
    df["aerial_win_pct"] = pd.NA

    df["save_pct"] = (df["saves"] / df["shots_faced"].replace(0, pd.NA)) * 100
    df["goals_conceded_per90"] = df["goals_conceded"] * per90_factor

    # Map "per90" template keys onto the *_per90 columns where they exist
    rename_map = {
        "tackles_won": "tackles_won_per90",
        "aerial_win_pct": "aerial_win_pct",
        "interceptions_won": "interceptions_won_per90",
        "clearances": "clearances_per90",
        "saves": "saves_per90",
        "claims": "claims_per90",
        "key_passes": "key_passes_per90",
        "dribbles_completed": "dribbles_completed_per90",
    }
    for template_key, col in rename_map.items():
        df[f"__{template_key}"] = df[col]

    return df


def _get_stat_value(df: pd.DataFrame, stat_key: str) -> pd.Series:
    per90_alias = f"__{stat_key}"
    if per90_alias in df.columns:
        return df[per90_alias]
    if stat_key in df.columns:
        return df[stat_key]
    raise KeyError(f"Unknown stat key: {stat_key}")


def rank_position(position_group: str, stat_focus: str = None, top_n: int = 25) -> dict:
    if position_group not in STAT_TEMPLATES:
        raise ValueError(f"No stat template for position group '{position_group}' yet.")

    df = load_pool(position_group)
    if df.empty:
        return {"position_group": position_group, "qualified": [], "message": "No data ingested for this position yet."}

    df = _derive_columns(df)
    min_minutes = MIN_MINUTES_BY_GROUP.get(position_group, 90)
    qualified = df[df["minutes_total"] >= min_minutes].copy()

    if qualified.empty:
        # relax threshold rather than returning nothing, but flag it
        qualified = df.copy()
        relaxed = True
    else:
        relaxed = False

    template = STAT_TEMPLATES[position_group]

    # If the user asked about one specific stat (e.g. "who has the most goals"),
    # rank purely by that stat instead of the full weighted composite.
    if stat_focus:
        try:
            values = _get_stat_value(qualified, stat_focus)
            qualified["_focus_value"] = values
            qualified = qualified.sort_values("_focus_value", ascending=False)
            total_qualified = len(qualified)
            ranked = qualified.head(top_n)
            return _format_result(position_group, ranked, template, min_minutes, relaxed, focus_stat=stat_focus, total_qualified=total_qualified)
        except KeyError:
            pass  # fall through to composite scoring

    z_cols = []
    for stat in template:
        key = stat["key"]
        col_name = f"z_{key}"
        values = pd.to_numeric(_get_stat_value(qualified, key), errors="coerce")
        mean = values.mean(skipna=True)
        std = values.std(skipna=True)
        if not std or pd.isna(std) or std == 0:
            z = values * 0
        else:
            z = (values - mean) / std
        if not stat["higher_is_better"]:
            z = -z
        qualified[col_name] = z.fillna(0) * stat["weight"]
        z_cols.append(col_name)

    qualified["raw_composite_score"] = qualified[z_cols].sum(axis=1)

    # Shrinkage: discount players whose sample size is well below a "full
    # tournament run" for the position, so a great 2-match cameo doesn't
    # outrank sustained performance over the whole tournament. sqrt() keeps
    # the penalty gentle for players close to the reliable threshold while
    # still meaningfully punishing very small samples.
    reliable_minutes = RELIABLE_MINUTES_BY_GROUP.get(position_group, 450)
    confidence = (qualified["minutes_total"] / reliable_minutes).clip(upper=1.0) ** 0.5
    qualified["sample_confidence"] = confidence
    qualified["composite_score"] = qualified["raw_composite_score"] * confidence

    total_qualified = len(qualified)
    ranked = qualified.sort_values("composite_score", ascending=False).head(top_n)

    return _format_result(position_group, ranked, template, min_minutes, relaxed, total_qualified=total_qualified)


def _format_result(position_group, ranked_df, template, min_minutes, relaxed, focus_stat=None, total_qualified=None):
    players = []
    for _, row in ranked_df.iterrows():
        stats_out = {}
        for stat in template:
            val = _get_stat_value(ranked_df.loc[[row.name]], stat["key"]).iloc[0]
            stats_out[stat["key"]] = {
                "label": stat["label"],
                "value": None if pd.isna(val) else round(float(val), 2),
                "display": stat["display"],
                "headline": stat["headline"],
            }
        players.append({
            "player_id": int(row["player_id"]),
            "name": row["name"],
            "team": row["team"],
            "minutes_total": round(float(row["minutes_total"]), 1),
            "matches_played": int(row["matches_played"]),
            "composite_score": round(float(row.get("composite_score", row.get("_focus_value", 0))), 3),
            "sample_confidence": round(float(row["sample_confidence"]), 2) if "sample_confidence" in row and pd.notna(row["sample_confidence"]) else None,
            "stats": stats_out,
        })

    return {
        "position_group": position_group,
        "position_label": POSITION_LABELS.get(position_group, position_group),
        "min_minutes_threshold": min_minutes,
        "threshold_relaxed": relaxed,
        "ranking_method": f"single stat: {focus_stat}" if focus_stat else "weighted composite z-score across template stats",
        "qualified_count": total_qualified if total_qualified is not None else len(ranked_df),
        "players": players,
    }


def _match_player(df: pd.DataFrame, name: str) -> tuple[pd.Series | None, int]:
    choices = df["name"].dropna().tolist()
    best = process.extractOne(name, choices, scorer=fuzz.token_set_ratio)
    if not best:
        return None, 0
    matched_name, score, _ = best
    if score < 70:
        return None, int(score)
    return df[df["name"] == matched_name].iloc[0], int(score)


def compare_players(names: list[str]) -> dict:
    df = _derive_columns(load_all_players())
    if len(names) != 2 or df.empty:
        return {"players": [], "missing": names, "message": "I could not identify two players to compare."}

    found = []
    missing = []
    for name in names:
        row, score = _match_player(df, name)
        if row is None:
            missing.append({"query": name, "match_confidence": score})
            continue
        template = STAT_TEMPLATES.get(row["position_group"], [])
        stats_out = {}
        for stat in template:
            val = _get_stat_value(df.loc[[row.name]], stat["key"]).iloc[0]
            stats_out[stat["key"]] = {
                "label": stat["label"],
                "value": None if pd.isna(val) else round(float(val), 2),
                "display": stat["display"],
            }
        found.append({
            "player_id": int(row["player_id"]),
            "name": row["name"],
            "team": row["team"],
            "position_group": row["position_group"],
            "position_label": POSITION_LABELS.get(row["position_group"], row["position_group"] or "Unknown"),
            "minutes_total": round(float(row["minutes_total"]), 1),
            "matches_played": int(row["matches_played"]),
            "match_confidence": score,
            "stats": stats_out,
        })

    message = None
    if missing:
        missing_names = ", ".join(m["query"] for m in missing)
        message = (
            f"I could not compare this precisely because {missing_names} is not present in the current "
            "StatsBomb World Cup 2022 dataset."
        )

    return {
        "players": found,
        "missing": missing,
        "message": message,
        "comparison_scope": "current bundled StatsBomb Open Data only",
    }


def get_player_full_stats(player_id: int) -> dict:
    conn = _connect()
    row = conn.execute(
        """SELECT p.*, t.* FROM players p JOIN player_totals t ON p.player_id = t.player_id
           WHERE p.player_id = ?""",
        (player_id,),
    ).fetchone()
    conn.close()
    if not row:
        return None
    d = dict(row)
    minutes = d.get("minutes_total") or 0
    per90 = (90.0 / minutes) if minutes else 0
    d["goals_per90"] = round(d["goals_total"] * per90, 2)
    d["assists_per90"] = round(d["assists_total"] * per90, 2)
    d["xg_per90"] = round(d["xg_total"] * per90, 2)
    d["pass_completion_pct"] = round((d["passes_completed"] / d["passes_attempted"] * 100), 1) if d["passes_attempted"] else None
    d["dribble_success_pct"] = round((d["dribbles_completed"] / d["dribbles_attempted"] * 100), 1) if d["dribbles_attempted"] else None
    d["shot_conversion_pct"] = round((d["goals_total"] / d["shots_total"] * 100), 1) if d["shots_total"] else None
    d["save_pct"] = round((d["saves"] / d["shots_faced"] * 100), 1) if d["shots_faced"] else None
    return d
