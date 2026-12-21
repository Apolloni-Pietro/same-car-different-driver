"""
build.py -- Static data pipeline for "Same Car, Different Driver".

Turns FastF1 qualifying sessions into the static JSON files consumed by the
dashboard in web/. Two stages:

  extract  FastF1 session -> pipeline cache (Parquet + meta.json per event).
           Only touches events whose raw data is ALREADY in the local FastF1
           cache (it inspects the cache directory and never triggers a
           session download); re-runs skip events already extracted, so
           backfilling more seasons later is just: warm the FastF1 cache,
           then re-run this script.
  emit     pipeline cache -> web/public/data/*.json. Pure pandas/numpy, no
           FastF1, no network. Recomputed in full on every run (cheap).

The domain logic (lap validity filter, sector-anchored cumulative delta,
corner speeds) is imported from f1_domain.py -- validated in docs/methodology.md.

Run:  python pipeline/build.py [--seasons 2024 ...] [--events monza ...]
                               [--teams mclaren ...] [--force] [--emit-only]
"""

from __future__ import annotations
import argparse
import json
import os
import re
import numpy as np
import pandas as pd

_HERE = os.path.dirname(os.path.abspath(__file__))
from f1_domain import (valid_laps, cumulative_delta, local_leader,
                       sector_boundaries, sector_gaps, corner_speeds,
                       weather_summary)
from roster import event_rosters, season_pairing

PIPE_CACHE = os.path.join(_HERE, "cache")
WEB_DATA   = os.path.abspath(os.path.join(_HERE, "..", "web", "public", "data"))

ALL_SEASONS = range(2018, 2026)   # telemetry era; extend the range as F1 goes on
N_DELTA     = 720                 # delta-grid points (divisible by 3 sectors)

# Lap-table columns carried into the pipeline cache (everything the emit
# stage and the dashboard need; timedeltas round-trip through Parquet).
LAP_COLS = ["Driver", "Team", "LapNumber", "LapTime", "LapStartTime",
            "Sector1Time", "Sector2Time", "Sector3Time",
            "Sector1SessionTime", "Sector2SessionTime",
            "Deleted", "IsAccurate", "Compound", "SpeedST", "QSegment"]

TEL_COLS = ["SessionTime", "t_s", "Distance", "Speed", "Throttle", "Brake",
            "X", "Y"]


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def log(msg: str) -> None:
    print(msg, flush=True)


# --------------------------------------------------------------------------- #
# Extract stage: FastF1 -> pipeline cache                                     #
# --------------------------------------------------------------------------- #
def ff1_cache_root() -> str:
    import fastf1
    path = fastf1.Cache.get_cache_info()[0]
    if not path:
        raise RuntimeError("FastF1 cache directory not found")
    return path


def cached_quali_dir(season: int, event_name: str) -> str | None:
    """The FastF1 cache directory of an event's Qualifying session, if any.

    Matches by the event-name suffix FastF1 uses for its per-event folders
    and requires a plain '<date>_Qualifying' subfolder (which excludes
    'Sprint_Qualifying' -- a different session type).
    """
    season_dir = os.path.join(ff1_cache_root(), str(season))
    if not os.path.isdir(season_dir):
        return None
    suffix = "_" + event_name.replace(" ", "_")
    for d in sorted(os.listdir(season_dir)):
        if d.endswith(suffix):
            for sub in os.listdir(os.path.join(season_dir, d)):
                if re.fullmatch(r"\d{4}-\d{2}-\d{2}_Qualifying", sub):
                    return os.path.join(season_dir, d, sub)
    return None


def q_segments(session) -> pd.Series:
    """Q1/Q2/Q3 label per lap (FastF1 reconstructs the segments from
    session-status timestamps; fragile in red-flagged sessions, hence the
    guard)."""
    seg = pd.Series(np.nan, index=session.laps.index)
    try:
        for i, ql in enumerate(session.laps.split_qualifying_sessions(), 1):
            if ql is not None:
                seg.loc[ql.index] = i
    except Exception as e:
        log(f"    Q-segment reconstruction failed: {e}")
    return seg


def wet_flag(session, has_weather: bool) -> tuple[bool, str]:
    """Wet-session flag. Preferred source is the weather feed; when it is not
    in the local cache, fall back to tyre compounds (any lap on INTERMEDIATE
    or WET means a wet track) -- documented proxy, marked in the output."""
    if has_weather:
        return bool(session.weather_data["Rainfall"].any()), "weather"
    compounds = session.laps["Compound"].dropna().unique()
    return any(c in ("INTERMEDIATE", "WET") for c in compounds), "compound"


def pole_summary(session) -> dict | None:
    try:
        row = session.results.loc[session.results["Position"] == 1].iloc[0]
        for q in ("Q3", "Q2", "Q1"):
            if pd.notna(row[q]):
                return {"driver": row["Abbreviation"], "team": row["TeamName"],
                        "time_s": round(row[q].total_seconds(), 3)}
    except Exception:
        pass
    return None


def circuit_meta(session) -> tuple[list | None, float | None]:
    """Official corner markers and map rotation (via FastF1's circuit-info
    API; http-cached, may be unavailable for older seasons)."""
    try:
        ci = session.get_circuit_info()
        corners = [{"n": int(r["Number"]), "letter": str(r["Letter"] or ""),
                    "dist": round(float(r["Distance"]), 1),
                    "x": round(float(r["X"]), 1), "y": round(float(r["Y"]), 1)}
                   for _, r in ci.corners.iterrows()]
        return corners, float(ci.rotation)
    except Exception as e:
        log(f"    no circuit info: {e}")
        return None, None


def extract_event(season: int, sched_row, force: bool) -> bool:
    """Extract one event into the pipeline cache. Returns True on success."""
    import fastf1

    event, rnd = sched_row["EventName"], int(sched_row["RoundNumber"])
    out_dir = os.path.join(PIPE_CACHE, str(season), f"{rnd:02d}-{slugify(event)}")
    if os.path.exists(os.path.join(out_dir, "meta.json")) and not force:
        return True

    q_dir = cached_quali_dir(season, event)
    if q_dir is None:
        log(f"  {season} R{rnd:02d} {event}: not in FastF1 cache, skipped")
        return False
    files = set(os.listdir(q_dir))
    has_tel = {"car_data.ff1pkl", "position_data.ff1pkl"} <= files
    has_weather = "weather_data.ff1pkl" in files

    log(f"  {season} R{rnd:02d} {event} (telemetry={has_tel})")
    session = fastf1.get_session(season, rnd, "Q")
    session.load(laps=True, telemetry=has_tel, weather=has_weather,
                 messages=True)

    laps = pd.DataFrame(session.laps)
    laps["QSegment"] = q_segments(session)
    laps = laps[LAP_COLS].reset_index(drop=True)
    laps["Deleted"] = laps["Deleted"].fillna(False).astype(bool)
    laps["IsAccurate"] = laps["IsAccurate"].fillna(False).astype(bool)

    wet, wet_source = wet_flag(session, has_weather)
    corners, rotation = circuit_meta(session)

    # best-valid-lap telemetry per driver (only possible when car/position
    # data are cached); the chosen lap number is recorded so the emit stage
    # works on exactly this lap
    tel_laps: dict[str, int] = {}
    length_m = None
    if has_tel:
        os.makedirs(os.path.join(out_dir, "tel"), exist_ok=True)
        for abbr in session.laps["Driver"].dropna().unique():
            ok = valid_laps(session.laps, abbr)
            if ok.empty:
                continue
            lap = ok.loc[ok["LapTime"].idxmin()]
            try:
                tel = lap.get_telemetry().copy()
            except Exception as e:
                log(f"    no telemetry for {abbr}: {e}")
                continue
            tel["t_s"] = (tel["SessionTime"]
                          - lap["LapStartTime"]).dt.total_seconds()
            tel[TEL_COLS].reset_index(drop=True).to_parquet(
                os.path.join(out_dir, "tel", f"{abbr}.parquet"))
            tel_laps[abbr] = int(lap["LapNumber"])
            length_m = max(length_m or 0, float(tel["Distance"].max()))

    meta = {
        "season": season, "round": rnd, "event": event,
        "label": sched_row["Location"], "slug": slugify(event),
        "date": str(sched_row["EventDate"].date()),
        "wet": wet, "wet_source": wet_source,
        "has_telemetry": has_tel, "has_weather": has_weather,
        "weather": weather_summary(session) if has_weather else None,
        "corners": corners, "rotation": rotation,
        "length_m": round(length_m, 1) if length_m else None,
        "pole": pole_summary(session),
        "teams": event_rosters(session),
        "tel_laps": tel_laps,
    }
    os.makedirs(out_dir, exist_ok=True)
    laps.to_parquet(os.path.join(out_dir, "laps.parquet"))
    with open(os.path.join(out_dir, "meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    return True


def run_extract(seasons: list[int], event_filter: list[str], force: bool):
    import fastf1
    for season in seasons:
        try:
            sched = fastf1.get_event_schedule(season)
        except Exception as e:
            log(f"  {season}: schedule unavailable ({e}), skipped")
            continue
        sched = sched[sched["RoundNumber"] > 0]         # drop testing
        for _, row in sched.iterrows():
            if event_filter and not any(
                    f in row["EventName"].lower() for f in event_filter):
                continue
            try:
                extract_event(season, row, force)
            except Exception as e:                       # skip-and-log, never abort
                log(f"  {season} {row['EventName']}: FAILED ({e})")


# --------------------------------------------------------------------------- #
# Emit stage: pipeline cache -> web JSON (no FastF1, no network)              #
# --------------------------------------------------------------------------- #
def _round(x, nd):
    return [round(float(v), nd) for v in np.asarray(x, dtype=float)]


def _lap_row(laps: pd.DataFrame, abbr: str, lap_number: int) -> pd.Series:
    return laps[(laps["Driver"] == abbr)
                & (laps["LapNumber"] == lap_number)].iloc[0]


def best_time(laps: pd.DataFrame, abbr: str) -> float | None:
    ok = valid_laps(laps, abbr)
    ok = ok[ok["LapTime"].notna()]
    return None if ok.empty else round(ok["LapTime"].min().total_seconds(), 3)


def driver_channels(tel: pd.DataFrame) -> dict:
    return {
        "dist":     _round(tel["Distance"], 0),
        "speed":    _round(tel["Speed"], 0),
        "throttle": _round(tel["Throttle"], 0),
        "brake":    [int(b) for b in tel["Brake"]],
    }


def evolution_data(laps: pd.DataFrame, pair: list[str]) -> list[dict]:
    """Valid lap times per driver per Q segment (session minutes, seconds)."""
    out = []
    for q in (1, 2, 3):
        seg = {"q": q, "laps": {}}
        for abbr in pair:
            ok = valid_laps(laps, abbr)
            ok = ok[(ok["QSegment"] == q) & ok["LapTime"].notna()]
            seg["laps"][abbr] = {
                "t_min": _round(ok["LapStartTime"].dt.total_seconds() / 60, 2),
                "lap_s": _round(ok["LapTime"].dt.total_seconds(), 3),
            }
        out.append(seg)
    return out


def corner_speed_rows(meta: dict, tels: dict[str, pd.DataFrame],
                      pair: list[str]) -> list[dict]:
    if not meta["corners"]:
        return []
    dists = np.array([c["dist"] for c in meta["corners"]])
    cs = {abbr: corner_speeds(tels[abbr], dists) for abbr in pair}
    rows = []
    for i, c in enumerate(meta["corners"]):
        rows.append({
            "corner": f"{c['n']}{c['letter']}", "dist": c["dist"],
            "entry": {a: round(cs[a]["entry"][i], 1) for a in pair},
            "vmin":  {a: round(cs[a]["vmin"][i], 1) for a in pair},
            "exit":  {a: round(cs[a]["exit"][i], 1) for a in pair},
        })
    return rows


def emit_event_team(meta: dict, laps: pd.DataFrame, team: str,
                    event_dir: str) -> bool:
    """Write one Page-1 payload (one event, one team). True if written."""
    entry = meta["teams"][team]
    if len(entry["drivers"]) != 2:
        return False
    a, b = (d["abbr"] for d in entry["drivers"])
    if a not in meta["tel_laps"] or b not in meta["tel_laps"]:
        return False

    tels, lap_rows = {}, {}
    for abbr in (a, b):
        tels[abbr] = pd.read_parquet(
            os.path.join(event_dir, "tel", f"{abbr}.parquet"))
        lap_rows[abbr] = _lap_row(laps, abbr, meta["tel_laps"][abbr])
    la, lb = lap_rows[a], lap_rows[b]

    # Validate telemetry distance progression and sector anchors
    from f1_domain import _sector_anchors
    for abbr in (a, b):
        tel = tels[abbr]
        if tel.empty or "Distance" not in tel:
            return False
        if tel["Distance"].max() <= tel["Distance"].min():
            return False
        try:
            _, anchors = _sector_anchors(lap_rows[abbr], tel)
            if len(anchors) < 4 or any(anchors[i+1] <= anchors[i] for i in range(3)):
                return False
        except Exception:
            return False

    s, delta = cumulative_delta(la, tels[a], lb, tels[b], n=N_DELTA)
    if not np.all(np.isfinite(delta)):     # missing sector times etc.
        return False
    b_faster = local_leader(s, delta)
    gaps = sector_gaps(la, lb)

    # Find the maximum telemetry speed and its index for each driver
    speed_trap_a_i = int(np.argmax(tels[a]["Speed"].to_numpy()))
    speed_trap_b_i = int(np.argmax(tels[b]["Speed"].to_numpy()))
    max_speed_a = float(tels[a]["Speed"].iloc[speed_trap_a_i])
    max_speed_b = float(tels[b]["Speed"].iloc[speed_trap_b_i])

    if max_speed_a >= max_speed_b:
        fastest_abbr = a
        speed_trap_i = speed_trap_a_i
        speed_trap_tel = tels[a]
        max_speed = max_speed_a
    else:
        fastest_abbr = b
        speed_trap_i = speed_trap_b_i
        speed_trap_tel = tels[b]
        max_speed = max_speed_b

    payload = {
        "season": meta["season"], "round": meta["round"],
        "event": meta["event"], "label": meta["label"], "date": meta["date"],
        "wet": meta["wet"], "team": team, "teamColor": entry["color"],
        "drivers": [{
            **d,
            "laptime_s": round(lap_rows[d["abbr"]]["LapTime"].total_seconds(), 3),
            "compound": lap_rows[d["abbr"]]["Compound"],
        } for d in entry["drivers"]],
        "gap_s": round((lb["LapTime"] - la["LapTime"]).total_seconds(), 3),
        "sectors": {
            "bounds_m": _round(sector_boundaries(la, tels[a]), 0),
            "gaps_s": _round(gaps, 3),
            "winners": [a if g > 0 else b for g in gaps],
        },
        "delta": {"s": _round(s, 0), "dt": _round(delta, 4)},
        "bFaster": [bool(v) for v in b_faster],
        "track": {
            "x": _round(np.interp(s, tels[a]["Distance"], tels[a]["X"]), 0),
            "y": _round(np.interp(s, tels[a]["Distance"], tels[a]["Y"]), 0),
            "rotation": meta["rotation"],
        },
        "corners": meta["corners"] or [],
        "speedTrap": {
            "dist": round(float(speed_trap_tel["Distance"].iloc[speed_trap_i]), 0),
            "x": round(float(speed_trap_tel["X"].iloc[speed_trap_i]), 0),
            "y": round(float(speed_trap_tel["Y"].iloc[speed_trap_i]), 0),
            "fastest_abbr": fastest_abbr,
            "max_speed_kmh": round(max_speed, 1),
        },
        "channels": {abbr: driver_channels(tels[abbr]) for abbr in (a, b)},
        "evolution": evolution_data(laps, [a, b]),
        "cornerSpeeds": corner_speed_rows(meta, tels, [a, b]),
    }
    out = os.path.join(WEB_DATA, "events", str(meta["season"]),
                       f"{meta['round']:02d}-{meta['slug']}")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, f"{slugify(team)}.json"), "w") as f:
        json.dump(payload, f, separators=(",", ":"))
    return True


def circuit_stats(meta: dict) -> dict:
    """The shared circuit-stats strip payload for one event."""
    w = meta["weather"]
    return {
        "event": meta["event"], "label": meta["label"], "date": meta["date"],
        "length_m": meta["length_m"], "corners_n":
            len(meta["corners"]) if meta["corners"] else None,
        "pole": meta["pole"], "wet": meta["wet"],
        "wet_source": meta["wet_source"],
        "air_temp_C": w["air_temp_range_C"] if w else None,
        "track_temp_C": w["track_temp_range_C"] if w else None,
        "red_flags": w["red_flags"] if w else None,
    }


def run_emit(team_filter: list[str]):
    index_seasons = []
    circuits: dict[str, dict] = {}

    for season_dir in sorted(os.listdir(PIPE_CACHE)):
        season_path = os.path.join(PIPE_CACHE, season_dir)
        if not (season_dir.isdigit() and os.path.isdir(season_path)):
            continue
        season = int(season_dir)
        metas, best, laps_by_round = [], {}, {}
        for ev_dir in sorted(os.listdir(season_path)):
            meta_path = os.path.join(season_path, ev_dir, "meta.json")
            if not os.path.exists(meta_path):
                continue
            with open(meta_path) as f:
                meta = json.load(f)
            meta["_dir"] = os.path.join(season_path, ev_dir)
            laps = pd.read_parquet(os.path.join(meta["_dir"], "laps.parquet"))
            metas.append(meta)
            laps_by_round[meta["round"]] = laps
            best[meta["round"]] = {abbr: best_time(laps, abbr)
                                   for abbr in laps["Driver"].dropna().unique()}
        if not metas:
            continue
        metas.sort(key=lambda m: m["round"])
        circuits[str(season)] = {str(m["round"]): circuit_stats(m)
                                 for m in metas}

        # season teams = every team seen at any round, with its stable pairing
        team_names = sorted({t for m in metas for t in m["teams"]})
        detail_teams: dict[int, list[str]] = {m["round"]: [] for m in metas}
        season_teams = []
        for team in team_names:
            if team_filter and not any(
                    f in team.lower() for f in team_filter):
                continue
            round_rosters = {m["round"]: m["teams"][team]
                             for m in metas if team in m["teams"]}
            pair = season_pairing(round_rosters)
            if len(pair) != 2:
                continue
            a, b = pair[0]["abbr"], pair[1]["abbr"]
            color = next(iter(round_rosters.values()))["color"]
            # every driver name ever seen in this seat, for substitute labels
            names_all = {d["abbr"]: d["name"]
                         for r in round_rosters.values() for d in r["drivers"]}

            rounds = []
            subs: dict[str, dict] = {}   # substitute abbr -> record
            for m in metas:
                rnd = m["round"]
                has_detail = (m["has_telemetry"] and team in m["teams"]
                              and emit_event_team(m, laps_by_round[rnd],
                                                  team, m["_dir"]))
                if has_detail:
                    detail_teams[rnd].append(slugify(team))

                # resolve who actually filled seat A / seat B this round. Seat A
                # is the primary driver `a`'s seat, seat B is `b`'s -- anchoring
                # to the primary pair keeps the gap sign (`gap = B - A`)
                # continuous across a mid-season swap instead of flipping to an
                # arbitrary per-round order. When the team did not field exactly
                # two cars this round (absent under a former name, or a car
                # withdrawn) we keep the old primary-pair lookup unchanged, so a
                # mid-season *rename* is not misread as a driver swap.
                abbrs = [d["abbr"] for d in round_rosters.get(rnd, {}).get(
                    "drivers", [])]
                if len(abbrs) == 2:
                    if a in abbrs:
                        sa, sb = a, next(x for x in abbrs if x != a)
                    elif b in abbrs:
                        sb, sa = b, next(x for x in abbrs if x != b)
                    else:                        # both seats substituted (rare)
                        sa, sb = abbrs[0], abbrs[1]
                else:
                    sa, sb = a, b                # primary pair (old behavior)
                swap = sa != a or sb != b
                if sa != a:
                    subs.setdefault(sa, {"abbr": sa, "name": names_all.get(sa, sa),
                                         "seat": "A", "replaced": a, "rounds": []}
                                    )["rounds"].append(rnd)
                if sb != b:
                    subs.setdefault(sb, {"abbr": sb, "name": names_all.get(sb, sb),
                                         "seat": "B", "replaced": b, "rounds": []}
                                    )["rounds"].append(rnd)

                ta, tb = best[rnd].get(sa), best[rnd].get(sb)
                rounds.append({
                    "round": rnd, "label": m["label"], "slug": m["slug"],
                    "date": m["date"], "wet": m["wet"],
                    "a_time_s": ta, "b_time_s": tb,
                    "gap_s": (round(tb - ta, 3)
                              if ta is not None and tb is not None else None),
                    "a_abbr": sa, "b_abbr": sb,
                    "a_name": names_all.get(sa), "b_name": names_all.get(sb),
                    "swap": swap,
                    "hasDetail": has_detail,
                })
            season_teams.append({"name": team, "slug": slugify(team),
                                 "color": color, "drivers": pair})

            out = os.path.join(WEB_DATA, "seasons", str(season))
            os.makedirs(out, exist_ok=True)
            with open(os.path.join(out, f"{slugify(team)}.json"), "w") as f:
                json.dump({"season": season, "team": team, "teamColor": color,
                           "drivers": pair,
                           "substitutes": list(subs.values()),
                           "rounds": rounds}, f,
                          separators=(",", ":"))

        index_seasons.append({
            "year": season,
            "teams": season_teams,
            "rounds": [{"round": m["round"], "label": m["label"],
                        "event": m["event"], "slug": m["slug"],
                        "date": m["date"], "wet": m["wet"],
                        "hasTelemetry": m["has_telemetry"],
                        "detailTeams": sorted(detail_teams[m["round"]])}
                       for m in metas],
        })
        log(f"  emitted season {season}: {len(season_teams)} teams, "
            f"{len(metas)} rounds")

    os.makedirs(WEB_DATA, exist_ok=True)
    with open(os.path.join(WEB_DATA, "circuits.json"), "w") as f:
        json.dump(circuits, f, separators=(",", ":"))
    with open(os.path.join(WEB_DATA, "index.json"), "w") as f:
        json.dump({"seasons": index_seasons}, f, indent=1)


# --------------------------------------------------------------------------- #
def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seasons", type=int, nargs="*", default=list(ALL_SEASONS))
    p.add_argument("--events", nargs="*", default=[],
                   help="substring filters on event names (extract stage)")
    p.add_argument("--teams", nargs="*", default=[],
                   help="substring filters on team names (emit stage)")
    p.add_argument("--force", action="store_true",
                   help="re-extract events already in the pipeline cache")
    p.add_argument("--emit-only", action="store_true",
                   help="skip extraction, rebuild the web JSON only")
    args = p.parse_args()

    if not args.emit_only:
        log("extract: FastF1 cache -> pipeline cache")
        run_extract(args.seasons, [e.lower() for e in args.events], args.force)
    log("emit: pipeline cache -> web JSON")
    run_emit([t.lower() for t in args.teams])
    log(f"done -> {WEB_DATA}")


if __name__ == "__main__":
    main()
