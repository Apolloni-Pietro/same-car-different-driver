"""
roster.py -- per-event team roster resolution for the telemetry pipeline.

A team's two drivers are resolved independently for every event from that
event's own session results (rosters change mid-season: reserve drivers,
mid-year swaps), rather than assumed fixed for the whole year. Within a
pairing, drivers are ordered alphabetically by abbreviation so the
`gap = b - a` sign convention (see f1_domain.py and docs/methodology.md) is
deterministic.
"""

from __future__ import annotations

FALLBACK_COLOR = "#888888"


def team_color(team: str, session) -> str:
    """Team livery hex color from FastF1's per-season plotting data."""
    from fastf1 import plotting
    try:
        return plotting.get_team_color(team, session=session)
    except Exception:
        return FALLBACK_COLOR


def event_rosters(session) -> dict:
    """
    Map team name -> event roster, from one loaded session's results:

        {"McLaren": {"color": "#ff8000",
                     "drivers": [{"abbr": "NOR", "name": "Lando Norris"},
                                 {"abbr": "PIA", "name": "Oscar Piastri"}]}, ...}

    Drivers are sorted by abbreviation. Teams that did not field exactly two
    drivers in the session (rare: a car withdrawn before qualifying) are kept
    as-is; the caller decides whether a comparison is possible.
    """
    rosters = {}
    for _, row in session.results.iterrows():
        team = row["TeamName"]
        if not isinstance(team, str) or not team:
            continue
        entry = rosters.setdefault(
            team, {"color": team_color(team, session), "drivers": []})
        entry["drivers"].append(
            {"abbr": row["Abbreviation"], "name": row["FullName"]})
    for entry in rosters.values():
        entry["drivers"].sort(key=lambda d: d["abbr"])
    return rosters


def season_pairing(round_rosters: dict[int, dict]) -> list[dict]:
    """
    The season-stable pairing for one team: the two drivers who shared the
    most rounds. `round_rosters` maps round number -> that round's roster
    entry for the team. Rounds where this exact pair did not both run get a
    null gap in the season files (an honest hole, not a silent substitution).
    """
    counts: dict[tuple[str, str], int] = {}
    names: dict[str, str] = {}
    for entry in round_rosters.values():
        drs = entry["drivers"]
        for d in drs:
            names[d["abbr"]] = d["name"]
        if len(drs) == 2:
            key = (drs[0]["abbr"], drs[1]["abbr"])
            counts[key] = counts.get(key, 0) + 1
    if not counts:
        return []
    a, b = max(counts, key=counts.get)
    return [{"abbr": a, "name": names[a]}, {"abbr": b, "name": names[b]}]
