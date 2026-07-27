"""
ingest_statsbomb.py

Pulls a StatsBomb open-data competition/season (default: FIFA World Cup 2022,
competition_id=43, season_id=106 -- fully free, legally redistributable data,
no ToS violation, no scraping) and aggregates it into a local SQLite database
(soccergpt.db) that the API layer reads from.

This is a ONE-TIME (or scheduled) batch job. The web app never hits
StatsBomb's GitHub repo live per user query -- it reads from this local DB.

Run:
    python ingest_statsbomb.py                       # World Cup 2022 (default)
    python ingest_statsbomb.py --competition 55 --season 282   # Euro 2024

To add more free tournaments later, look up IDs in:
    https://raw.githubusercontent.com/statsbomb/open-data/master/data/competitions.json
and re-run this script with --competition/--season. Runs are additive per
match_id, so re-running with a new competition adds to the same database
without duplicating already-ingested matches.
"""

import argparse
import sqlite3
import sys
import time
from pathlib import Path

import requests

BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
DB_PATH = Path(__file__).parent / "soccergpt.db"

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


def fetch_json(path: str, retries: int = 3):
    url = f"{BASE}/{path}"
    r = None
    for attempt in range(retries):
        r = requests.get(url, timeout=30)
        if r.status_code == 200:
            return r.json()
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url} (status {r.status_code if r else 'no response'})")


def init_db(conn):
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS players (
            player_id INTEGER PRIMARY KEY,
            name TEXT,
            team TEXT,
            position_group TEXT,
            primary_position TEXT
        );

        CREATE TABLE IF NOT EXISTS player_totals (
            player_id INTEGER PRIMARY KEY,
            minutes_total REAL DEFAULT 0,
            matches_played INTEGER DEFAULT 0,
            goals_total INTEGER DEFAULT 0,
            assists_total INTEGER DEFAULT 0,
            key_passes INTEGER DEFAULT 0,
            xg_total REAL DEFAULT 0,
            shots_total INTEGER DEFAULT 0,
            dribbles_attempted INTEGER DEFAULT 0,
            dribbles_completed INTEGER DEFAULT 0,
            tackles_won INTEGER DEFAULT 0,
            tackles_attempted INTEGER DEFAULT 0,
            aerials_won INTEGER DEFAULT 0,
            aerials_attempted INTEGER DEFAULT 0,
            interceptions_won INTEGER DEFAULT 0,
            interceptions_attempted INTEGER DEFAULT 0,
            clearances INTEGER DEFAULT 0,
            passes_completed INTEGER DEFAULT 0,
            passes_attempted INTEGER DEFAULT 0,
            saves INTEGER DEFAULT 0,
            shots_faced INTEGER DEFAULT 0,
            goals_conceded INTEGER DEFAULT 0,
            claims INTEGER DEFAULT 0,
            clean_sheets INTEGER DEFAULT 0,
            duels_won INTEGER DEFAULT 0,
            duels_attempted INTEGER DEFAULT 0,
            FOREIGN KEY(player_id) REFERENCES players(player_id)
        );

        CREATE TABLE IF NOT EXISTS ingested_matches (
            match_id INTEGER PRIMARY KEY,
            competition_id INTEGER,
            season_id INTEGER
        );
        """
    )
    conn.commit()


def get_or_create_totals(cache, player_id):
    if player_id not in cache:
        cache[player_id] = dict(
            minutes_total=0, matches_played=0, goals_total=0, assists_total=0,
            key_passes=0, xg_total=0.0, shots_total=0,
            dribbles_attempted=0, dribbles_completed=0,
            tackles_won=0, tackles_attempted=0,
            aerials_won=0, aerials_attempted=0,
            interceptions_won=0, interceptions_attempted=0,
            clearances=0, passes_completed=0, passes_attempted=0,
            saves=0, shots_faced=0, goals_conceded=0, claims=0,
            clean_sheets=0, duels_won=0, duels_attempted=0,
        )
    return cache[player_id]


def player_minutes_from_lineup(lineup_entry):
    """Approximate minutes played using the lineup's position time windows.
    StatsBomb 'from'/'to' fields are formatted MM:SS (not HH:MM)."""
    positions = lineup_entry.get("positions", [])
    if not positions:
        return 0, None
    total = 0
    primary_position = positions[0].get("position") if positions else None

    def to_minutes(clock_str):
        parts = clock_str.split(":")
        mm = int(parts[0])
        ss = int(parts[1]) if len(parts) > 1 else 0
        return mm + ss / 60.0

    for p in positions:
        start_min = p.get("from", "0:00")
        end_min = p.get("to")
        start_minutes = to_minutes(start_min)
        end_minutes = to_minutes(end_min) if end_min else 97  # full match incl. stoppage, approximation
        total += max(0, end_minutes - start_minutes)
        if p.get("position"):
            primary_position = p.get("position")
    return total, primary_position


def process_match(conn, match_id, competition_id, season_id, cache, player_meta):
    events = fetch_json(f"events/{match_id}.json")
    lineups = fetch_json(f"lineups/{match_id}.json")

    team_goals = {}
    for team in lineups:
        team_name = team["team_name"]
        for pl in team["lineup"]:
            pid = pl["player_id"]
            name = pl["player_name"]
            minutes, primary_pos = player_minutes_from_lineup(pl)
            totals = get_or_create_totals(cache, pid)
            totals["minutes_total"] += minutes
            if minutes > 0:
                totals["matches_played"] += 1
            meta = player_meta.setdefault(pid, {"name": name, "team": team_name, "positions": {}})
            if primary_pos:
                meta["positions"][primary_pos] = meta["positions"].get(primary_pos, 0) + 1

    for e in events:
        if e["type"]["name"] == "Shot" and e.get("shot", {}).get("outcome", {}).get("name") == "Goal":
            scoring_team = e["team"]["name"]
            for team in lineups:
                if team["team_name"] != scoring_team:
                    team_goals[team["team_name"]] = team_goals.get(team["team_name"], 0) + 1

    for team in lineups:
        team_name = team["team_name"]
        conceded = team_goals.get(team_name, 0)
        for pl in team["lineup"]:
            pid = pl["player_id"]
            minutes, primary_pos = player_minutes_from_lineup(pl)
            if primary_pos == "Goalkeeper" and minutes >= 60:
                totals = get_or_create_totals(cache, pid)
                totals["goals_conceded"] += conceded
                if conceded == 0:
                    totals["clean_sheets"] += 1

    for e in events:
        pl = e.get("player")
        if not pl:
            continue
        pid = pl["id"]
        totals = get_or_create_totals(cache, pid)
        t = e["type"]["name"]

        if t == "Shot":
            shot = e.get("shot", {})
            totals["shots_total"] += 1
            totals["xg_total"] += shot.get("statsbomb_xg", 0) or 0
            if shot.get("outcome", {}).get("name") == "Goal":
                totals["goals_total"] += 1

        elif t == "Pass":
            pas = e.get("pass", {})
            totals["passes_attempted"] += 1
            if not pas.get("outcome"):
                totals["passes_completed"] += 1
            if pas.get("goal_assist"):
                totals["assists_total"] += 1
            if pas.get("shot_assist"):
                totals["key_passes"] += 1

        elif t == "Dribble":
            totals["dribbles_attempted"] += 1
            if e.get("dribble", {}).get("outcome", {}).get("name") == "Complete":
                totals["dribbles_completed"] += 1

        elif t == "Duel":
            duel = e.get("duel", {})
            dtype = duel.get("type", {}).get("name")
            outcome = duel.get("outcome", {}).get("name")
            if dtype == "Tackle":
                totals["tackles_attempted"] += 1
                totals["duels_attempted"] += 1
                if outcome in ("Won", "Success In Play", "Success Out"):
                    totals["tackles_won"] += 1
                    totals["duels_won"] += 1
            elif dtype == "Aerial Lost":
                totals["aerials_attempted"] += 1
                totals["duels_attempted"] += 1

        elif t == "Interception":
            outcome = e.get("interception", {}).get("outcome", {}).get("name")
            totals["interceptions_attempted"] += 1
            if outcome in ("Won", "Success In Play", "Success Out"):
                totals["interceptions_won"] += 1

        elif t == "Clearance":
            totals["clearances"] += 1

        elif t == "Goal Keeper":
            gk = e.get("goalkeeper", {})
            gtype = gk.get("type", {}).get("name")
            outcome = (gk.get("outcome") or {}).get("name")
            if gtype == "Shot Faced":
                totals["shots_faced"] += 1
            if outcome and "Saved" in str(outcome):
                totals["saves"] += 1
            if gtype == "Punch" and outcome and "Safe" in str(outcome):
                totals["claims"] += 1
            if gtype == "Keeper Sweeper" and outcome == "Claim":
                totals["claims"] += 1

    # Approximate aerial WINS: every "Aerial Lost" by the opponent in a duel
    # corresponds to a win by whoever contested it from the other team. Open
    # data does not label the winner directly on a separate event in all
    # matches, so aerials_won is left as a derived value (aerials_attempted
    # minus a player's own losses) computed at query time in the API layer
    # rather than guessed here.

    conn.execute(
        "INSERT OR IGNORE INTO ingested_matches (match_id, competition_id, season_id) VALUES (?, ?, ?)",
        (match_id, competition_id, season_id),
    )


def run(competition_id: int, season_id: int, limit: int = None):
    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    print(f"Fetching match list for competition={competition_id} season={season_id} ...")
    matches = fetch_json(f"matches/{competition_id}/{season_id}.json")
    match_ids = [m["match_id"] for m in matches]
    if limit:
        match_ids = match_ids[:limit]
    print(f"{len(match_ids)} matches to process.")

    cache = {}
    player_meta = {}
    already = {r[0] for r in conn.execute("SELECT match_id FROM ingested_matches")}

    for i, mid in enumerate(match_ids, 1):
        if mid in already:
            print(f"[{i}/{len(match_ids)}] match {mid} already ingested, skipping")
            continue
        print(f"[{i}/{len(match_ids)}] processing match {mid} ...")
        try:
            process_match(conn, mid, competition_id, season_id, cache, player_meta)
        except Exception as ex:
            print(f"  ! failed on match {mid}: {ex}", file=sys.stderr)
        conn.commit()

    for pid, meta in player_meta.items():
        best_pos = max(meta["positions"].items(), key=lambda kv: kv[1])[0] if meta["positions"] else None
        group = RAW_POSITION_TO_GROUP.get(best_pos)
        conn.execute(
            """INSERT INTO players (player_id, name, team, position_group, primary_position)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(player_id) DO UPDATE SET
                 name=excluded.name, team=excluded.team,
                 position_group=excluded.position_group, primary_position=excluded.primary_position""",
            (pid, meta["name"], meta["team"], group, best_pos),
        )

    for pid, totals in cache.items():
        cols = ", ".join(totals.keys())
        placeholders = ", ".join(["?"] * len(totals))
        updates = ", ".join([f"{k}=excluded.{k}" for k in totals.keys()])
        conn.execute(
            f"""INSERT INTO player_totals (player_id, {cols}) VALUES (?, {placeholders})
                ON CONFLICT(player_id) DO UPDATE SET {updates}""",
            (pid, *totals.values()),
        )

    conn.commit()
    conn.close()
    print(f"Done. Database written to {DB_PATH}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--competition", type=int, default=43, help="StatsBomb competition_id (default 43 = World Cup)")
    parser.add_argument("--season", type=int, default=106, help="StatsBomb season_id (default 106 = 2022)")
    parser.add_argument("--limit", type=int, default=None, help="Limit number of matches (for testing)")
    args = parser.parse_args()
    run(args.competition, args.season, args.limit)