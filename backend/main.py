"""
main.py

FastAPI app for SoccerGPT MVP.

Endpoints:
  GET /api/query?q=...        -> resolves the free-text query and returns a
                                  ranked "greatest of" result (or a
                                  clarification request if position/intent
                                  is ambiguous)
  GET /api/player/{player_id}  -> full stat sheet for one player
  GET /api/health              -> simple liveness check

No auth, no user accounts, no server-side chat history: every request is
stateless. The React frontend keeps conversation state in memory only.
"""

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from role_resolver import resolve_query
from aggregation_engine import rank_position, get_player_full_stats, compare_players
from data_scope import CURRENT_DATA_SOURCE, all_time_gap_message, source_payload
from source_answer_engine import source_answer
from stat_templates import POSITION_LABELS

app = FastAPI(title="SoccerGPT API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # tighten to your deployed frontend origin in production
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/query")
def query(q: str = Query(..., min_length=1, max_length=300)):
    resolved = resolve_query(q)

    position_label = POSITION_LABELS.get(resolved.get("position_group"))

    external_answer = source_answer(q, resolved)
    if external_answer and resolved["time_scope"] != "dataset":
        external_answer["resolved"] = resolved
        return external_answer

    if resolved["time_scope"] == "all_time":
        fallback = {
            "type": "source_answer",
            "raw_query": q,
            "answer_title": "Not enough source coverage yet",
            "short_answer": all_time_gap_message(position_label),
            "confidence": "low",
            "reasoning": source_payload()["required_for_all_time"],
            "candidates": [],
            "sources": [],
            "methodology": "No reliable source profile is wired for this query yet.",
            "resolved": resolved,
        }
        return fallback

    if resolved["needs_clarification"]:
        return {
            "type": "clarification_needed",
            "raw_query": q,
            "message": (
                "I couldn't tell which position you mean, and this affects "
                "which stats are relevant. Which position are you asking about?"
            ),
            "options": [{"code": k, "label": v} for k, v in POSITION_LABELS.items()],
            "resolved": resolved,
        }

    if resolved["intent"] == "compare":
        if external_answer:
            external_answer["resolved"] = resolved
            return external_answer
        comparison = compare_players(resolved.get("compare_names", []))
        if comparison["missing"] or len(comparison["players"]) < 2:
            return {
                "type": "data_scope_gap",
                "raw_query": q,
                "message": comparison["message"] or "I could not compare those players from the current dataset.",
                "resolved": resolved,
                "comparison": comparison,
                "data_scope": source_payload(),
            }
        return {
            "type": "comparison",
            "raw_query": q,
            "message": "Comparison is limited to the current bundled dataset, not full careers.",
            "resolved": resolved,
            "comparison": comparison,
            "data_source": CURRENT_DATA_SOURCE,
        }

    position_group = resolved["position_group"]
    try:
        ranking = rank_position(position_group, stat_focus=resolved["stat_focus"], top_n=25)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not ranking["players"]:
        return {
            "type": "no_data",
            "raw_query": q,
            "message": f"No qualifying {POSITION_LABELS.get(position_group, position_group)} data ingested yet.",
            "resolved": resolved,
        }

    top_player = ranking["players"][0]
    return {
        "type": "ranking",
        "raw_query": q,
        "resolved": resolved,
        "position_label": ranking["position_label"],
        "ranking_method": ranking["ranking_method"],
        "min_minutes_threshold": ranking["min_minutes_threshold"],
        "threshold_relaxed": ranking["threshold_relaxed"],
        "qualified_count": ranking["qualified_count"],
        "top_result": top_player,
        "runners_up": ranking["players"][1:10],
        "data_source": CURRENT_DATA_SOURCE,
        "data_scope_note": (
            "This is a ranking inside the ingested dataset only. It is not a career or all-time ranking."
        ),
    }


@app.get("/api/player/{player_id}")
def player_detail(player_id: int):
    stats = get_player_full_stats(player_id)
    if not stats:
        raise HTTPException(status_code=404, detail="Player not found")
    return stats


@app.get("/api/positions")
def positions():
    return {"positions": [{"code": k, "label": v} for k, v in POSITION_LABELS.items()]}
