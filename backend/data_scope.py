"""
Data coverage and source policy for SoccerGPT.

The current bundled database is useful for testing the ranking engine, but it
is not a complete career database. Keep these statements centralized so the API
does not accidentally present a limited open-data sample as all-time truth.
"""

CURRENT_DATA_SOURCE = {
    "name": "StatsBomb Open Data",
    "coverage": "FIFA World Cup 2022, 64 matches in the bundled SQLite database",
    "source_url": "https://github.com/statsbomb/open-data",
    "license_note": "Free, open event data for selected competitions; attribution required by StatsBomb.",
}

DATA_LIMITATIONS = [
    "Not full-career coverage.",
    "Not every club, league, cup, or international match.",
    "No licensed Opta feed is connected.",
    "Opponent-adjusted career ratings require match-level player stats plus opponent strength for every match.",
]


def all_time_gap_message(position_label: str | None = None) -> str:
    subject = f" {position_label}" if position_label else " player"
    return (
        f"I cannot answer the greatest{subject} of all time from the current database. "
        f"The bundled data is {CURRENT_DATA_SOURCE['coverage']}, so returning a GOAT would be fake precision. "
        "Ask for the best in the current dataset, or connect/ingest a full-career event source before using all-time mode."
    )


def source_payload() -> dict:
    return {
        "current_source": CURRENT_DATA_SOURCE,
        "limitations": DATA_LIMITATIONS,
        "required_for_all_time": [
            "complete match-by-match player event data",
            "opponent identity and opponent strength at match date",
            "competition strength weighting",
            "minutes/sample-size reliability controls",
            "auditable source attribution per match",
        ],
    }
