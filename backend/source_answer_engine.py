"""
Source-backed answers for broad football questions.

This layer is intentionally different from the local StatsBomb tournament
ranking engine. It answers all-time, comparison, and subjective prompts from
named public sources, and returns the sources in the API payload so the UI can
show where the claim came from.
"""

from role_resolver import resolve_position


def _source(title, publisher, url, note):
    return {"title": title, "publisher": publisher, "url": url, "note": note}


SOURCES = {
    "fft_cb": _source(
        "The best centre-backs ever",
        "FourFourTwo",
        "https://www.fourfourtwo.com/features/the-best-centre-backs-ever",
        "Ranks Franz Beckenbauer #1, with Franco Baresi #4 and Alessandro Nesta #5.",
    ),
    "fft_all_players": _source(
        "Ranked! The 100 best football players of all time",
        "FourFourTwo",
        "https://www.fourfourtwo.com/person/player/ranked-the-100-best-football-players-of-all-time",
        "Ranks Lionel Messi #1 in its updated all-time list.",
    ),
    "si_am": _source(
        "The 25 Best Attacking Midfielders of All Time - Ranked",
        "Sports Illustrated",
        "https://www.si.com/soccer/best-attacking-midfielders-of-all-time-ranked",
        "Ranks Diego Maradona #1 among attacking midfielders, Johan Cruyff #2, and Zinedine Zidane #3.",
    ),
    "fft_zidane": _source(
        "FourFourTwo's 100 Greatest Footballers EVER: No.8, Zinedine Zidane",
        "FourFourTwo",
        "https://www.fourfourtwo.com/features/fourfourtwos-100-greatest-footballers-ever-no8-zinedine-zidane",
        "Profiles Zidane's elite big-game creative midfield legacy.",
    ),
    "pl_kane_haaland": _source(
        "Who's better: Erling Haaland or Harry Kane?",
        "Premier League",
        "https://www.premierleague.com/en/news/4678519/who-is-better-haaland-or-kane",
        "Compares their Premier League goalscoring context and notes Haaland's 0.91 goals per 90 rate.",
    ),
    "tm_kane_haaland": _source(
        "Player comparison Harry Kane / Erling Haaland",
        "Transfermarkt",
        "https://www.transfermarkt.co.uk/vergleich/spielervergleich/statistik/def/spieler/132098%26418560",
        "Provides career competition totals for Kane and Haaland.",
    ),
    "fbref_kane_haaland": _source(
        "Player Comparison: Harry Kane vs. Erling Haaland",
        "FBref",
        "https://fbref.com/en/stathead/player_comparison.cgi?comp_type=spec&p1yrfrom=2022-2023&p2yrfrom=2022-2023&player_id1=21a66f6a&player_id2=1f44ac21&request=1&show_form=1&spec_comps=9&sum=0",
        "Shows 2022-23 Premier League statistical comparison, including goals, assists, shots, and per-90s.",
    ),
}


def _contains_any(text, terms):
    return any(term in text for term in terms)


def source_answer(query: str, resolved: dict) -> dict | None:
    q = query.lower()
    position_group = resolved.get("position_group")

    if resolved.get("intent") == "compare":
        return _comparison_answer(q, resolved)

    if _contains_any(q, ["underrated", "overrated"]):
        return _subjective_answer(q, resolved)

    if position_group == "CB":
        return {
            "type": "source_answer",
            "raw_query": query,
            "answer_title": "Franz Beckenbauer",
            "short_answer": (
                "Source-backed verdict: Franz Beckenbauer is the strongest answer for greatest centre-back/sweeper "
                "of all time from the sources currently wired into the app."
            ),
            "confidence": "medium-high",
            "reasoning": [
                "FourFourTwo ranks Beckenbauer #1 in its all-time centre-back list.",
                "The same source highlights the core reasons: elite sweeping, two Ballon d'Ors, 1972 Euros, 1974 World Cup, and three straight European Cups with Bayern.",
                "For a stricter modern centre-back-only interpretation, Franco Baresi and Paolo Maldini remain serious alternatives, but this source puts Beckenbauer first.",
            ],
            "candidates": [
                {"rank": 1, "name": "Franz Beckenbauer", "note": "Best source-backed answer."},
                {"rank": 2, "name": "Franco Baresi", "note": "Elite pure defensive/libero case."},
                {"rank": 3, "name": "Paolo Maldini", "note": "Often debated because he split career time between left-back and centre-back."},
                {"rank": 4, "name": "Gaetano Scirea", "note": "All-time libero case."},
                {"rank": 5, "name": "Alessandro Nesta", "note": "Peak modern centre-back case."},
            ],
            "sources": [SOURCES["fft_cb"]],
            "methodology": "Expert-source ranking, not local dataset stats.",
        }

    if position_group == "AM" or _contains_any(q, ["attacking midfielder", "amf", "number 10", "playmaker"]):
        return {
            "type": "source_answer",
            "raw_query": query,
            "answer_title": "Diego Maradona",
            "short_answer": (
                "Source-backed verdict: Diego Maradona is the strongest all-time attacking-midfielder answer from "
                "the sources currently wired into the app."
            ),
            "confidence": "medium",
            "reasoning": [
                "Sports Illustrated ranks Maradona #1 in its all-time attacking midfielder list.",
                "The same ranking places Johan Cruyff #2 and Zinedine Zidane #3, which fits the usual No. 10 debate.",
                "If the question means a modern central attacking midfielder rather than a free enganche/second-striker No. 10, Zidane becomes the cleaner positional answer.",
            ],
            "candidates": [
                {"rank": 1, "name": "Diego Maradona", "note": "Best all-time No. 10/enganche source-backed answer."},
                {"rank": 2, "name": "Johan Cruyff", "note": "Total Football creator/attacking-midfield interpretation."},
                {"rank": 3, "name": "Zinedine Zidane", "note": "Cleanest classic AMF answer."},
                {"rank": 4, "name": "Michel Platini", "note": "Elite creator/scorer and Ballon d'Or peak."},
                {"rank": 5, "name": "Ronaldinho", "note": "Peak flair and chance creation case."},
            ],
            "sources": [SOURCES["si_am"], SOURCES["fft_zidane"]],
            "methodology": "Expert-source ranking, not local dataset stats.",
        }

    if (
        _contains_any(q, ["greatest player", "best player", "greatest football", "best football", "goat", "footballer", "soccer player"])
        or (resolved.get("intent") == "goat" and not position_group)
    ):
        return {
            "type": "source_answer",
            "raw_query": query,
            "answer_title": "Lionel Messi",
            "short_answer": "Source-backed verdict: Lionel Messi is the strongest answer from the all-time source currently wired into the app.",
            "confidence": "medium",
            "reasoning": [
                "FourFourTwo's updated all-time top 100 ranks Messi #1.",
                "The same list puts Diego Maradona #2, Pele #3, Johan Cruyff #4, and Cristiano Ronaldo #5.",
                "This is still a source-backed expert verdict, not a claim that every historical match event has been calculated.",
            ],
            "candidates": [
                {"rank": 1, "name": "Lionel Messi", "note": "Best source-backed answer."},
                {"rank": 2, "name": "Diego Maradona", "note": "Peak/tournament mythology case."},
                {"rank": 3, "name": "Pele", "note": "World Cup and era-defining case."},
                {"rank": 4, "name": "Johan Cruyff", "note": "Tactical influence case."},
                {"rank": 5, "name": "Cristiano Ronaldo", "note": "Longevity and goalscoring case."},
            ],
            "sources": [SOURCES["fft_all_players"]],
            "methodology": "Expert-source ranking, not local dataset stats.",
        }

    # If the resolver missed a typo, try one more positional pass before giving up.
    group, _, _ = resolve_position(query)
    if group and group != position_group:
        patched = {**resolved, "position_group": group}
        return source_answer(query, patched)

    return None


def _comparison_answer(q: str, resolved: dict) -> dict | None:
    names = [name.lower() for name in resolved.get("compare_names", [])]
    joined = " ".join(names) + " " + q

    if "kane" in joined and ("haaland" in joined or "haland" in joined):
        return {
            "type": "source_answer",
            "raw_query": resolved.get("raw_query", ""),
            "answer_title": "Haaland as finisher, Kane as all-round striker",
            "short_answer": (
                "Source-backed verdict: Haaland is the better pure goalscorer; Kane is the better all-round forward/playmaker. "
                "If forced to choose for scoring output, pick Haaland. If the team needs buildup, passing, and leadership as well as goals, pick Kane."
            ),
            "confidence": "medium-high",
            "reasoning": [
                "PremierLeague.com frames the comparison around Haaland's historic goals-per-90 rate and Kane's larger accumulated Premier League body of work.",
                "Transfermarkt gives broader career competition totals, useful for longevity and all-competition production.",
                "FBref's 2022-23 Premier League comparison shows Haaland ahead in goals and per-90 output, while Kane played more minutes and carried a different team context.",
            ],
            "candidates": [
                {"rank": 1, "name": "Erling Haaland", "note": "Better pure penalty-box scorer and goals-per-90 profile."},
                {"rank": 2, "name": "Harry Kane", "note": "Better all-round striker profile: link play, passing, chance creation, longevity."},
            ],
            "sources": [SOURCES["pl_kane_haaland"], SOURCES["tm_kane_haaland"], SOURCES["fbref_kane_haaland"]],
            "methodology": "Source-backed comparison; not local dataset stats.",
        }

    return None


def _subjective_answer(q: str, resolved: dict) -> dict | None:
    if resolved.get("position_group") == "AM" or _contains_any(q, ["amf", "attacking mid", "playmaker"]):
        return {
            "type": "source_answer",
            "raw_query": resolved.get("raw_query", ""),
            "answer_title": "Zinedine Zidane is not underrated; Socrates is a stronger underrated AMF candidate",
            "short_answer": (
                "Source-backed verdict: for an underrated all-time AMF, Socrates is a better answer than the usual Zidane/Maradona/Cruyff names, "
                "because those three are already ranked at the very top by major lists."
            ),
            "confidence": "medium-low",
            "reasoning": [
                "Sports Illustrated ranks Socrates in its all-time attacking midfielder list but outside the very top tier.",
                "That makes him a source-backed candidate for 'underrated' compared with heavily celebrated No. 10s.",
                "Underrated is subjective, so the app should explain the definition: elite source placement plus less common GOAT-debate presence.",
            ],
            "candidates": [
                {"rank": 1, "name": "Socrates", "note": "Elite but less commonly put in the AMF GOAT front line."},
                {"rank": 2, "name": "Gheorghe Hagi", "note": "Frequently respected by specialists, less common in casual all-time debates."},
                {"rank": 3, "name": "Juan Roman Riquelme", "note": "Classic playmaker whose style is harder to compare across eras."},
            ],
            "sources": [SOURCES["si_am"]],
            "methodology": "Subjective source-backed interpretation; not local dataset stats.",
        }
    return None
