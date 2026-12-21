"""
f1_domain.py  --  Shared FastF1 domain logic for "Same Car, Different Driver".

Shared between the exploratory audit script (eda_report.py) and the production
dashboard pipeline (build.py) so both rely on a single validated implementation.
Contains:

  - session loading (requires network on first run; FastF1 imported lazily),
  - lap selection and telemetry extraction (the Deleted/IsAccurate validity
    filter that every downstream number depends on),
  - the sector-anchored cumulative-delta alignment (anchors at the four
    officially-timed points of each lap; do NOT revert to naive
    Distance-based interpolation -- see docs/methodology.md),
  - the data-quality diagnostics (lap accounting, sampling intervals,
    channel completeness, weather summary).

Everything here is presentation-agnostic: no plotting, no file output.
"""

from __future__ import annotations
import numpy as np
import pandas as pd


# --------------------------------------------------------------------------- #
# Session loading (requires network on first run; FastF1 imported lazily)     #
# --------------------------------------------------------------------------- #
def load_quali(year: int, gp: str):
    """Return a fully-loaded FastF1 qualifying Session object.

    Telemetry is loaded for every sampled event: the reference event needs it
    for the lap deep-dive and all events need car data for the distance-
    integration check. With a warm cache this costs no extra bandwidth; on a
    cold machine, restrict SAMPLE_EVENTS or set telemetry=False here and skip
    the distance check to keep downloads light (lap + weather data alone are
    enough for every other cross-circuit diagnostic).
    """
    import fastf1
    session = fastf1.get_session(year, gp, "Q")
    session.load(laps=True, telemetry=True, weather=True, messages=True)
    return session


# --------------------------------------------------------------------------- #
# Lap selection & telemetry extraction                                        #
# --------------------------------------------------------------------------- #
def valid_laps(laps: pd.DataFrame, driver: str) -> pd.DataFrame:
    """
    A driver's *trustworthy* laps: not deleted by the stewards AND flagged
    IsAccurate by FastF1 (consistent timing, no in/out-lap, no missing data).
    This is the single most important quality filter: comparing an in-lap or
    a track-limits-deleted lap would silently corrupt the analysis.

    Accepts both a live fastf1 Laps object and a plain DataFrame round-tripped
    through Parquet (the pipeline cache), which has no pick_drivers method.
    """
    if hasattr(laps, "pick_drivers"):
        dl = laps.pick_drivers(driver)
    else:
        dl = laps[laps["Driver"] == driver]
    return dl[(~dl["Deleted"].fillna(False)) & dl["IsAccurate"].astype(bool)]


def best_valid_lap(laps: pd.DataFrame, driver: str):
    """Pick a driver's fastest trustworthy qualifying lap."""
    valid = valid_laps(laps, driver)
    if valid.empty:
        raise ValueError(f"No valid qualifying lap for {driver}")
    return valid.loc[valid["LapTime"].idxmin()]


def lap_telemetry(lap) -> pd.DataFrame:
    """
    Distance-indexed telemetry for one lap. get_telemetry() merges the car-data
    channels (Speed/Throttle/Brake/nGear/RPM/DRS) with the positional channels
    (X/Y/Z) onto a common time base and adds a cumulative `Distance` column.

    `t_s` is anchored to the official LapStartTime, not to the first telemetry
    sample: each driver's first sample falls at a different offset after the
    timing line, and anchoring to the line is what lets the distance-aligned
    delta reconcile with the official lap-time gap.
    """
    tel = lap.get_telemetry().copy()
    tel["t_s"] = (tel["SessionTime"] - lap["LapStartTime"]).dt.total_seconds()
    return tel


def lap_accounting(laps: pd.DataFrame, driver: str) -> dict:
    """Count total / accurate / deleted / usable laps -- a data-quality audit."""
    dl = laps.pick_drivers(driver)
    deleted  = dl["Deleted"].fillna(False)
    accurate = dl["IsAccurate"].fillna(False)
    usable   = (~deleted) & accurate & dl["LapTime"].notna()
    return {
        "total":    int(len(dl)),
        "accurate": int(accurate.sum()),
        "deleted":  int(deleted.sum()),
        "inout_or_inaccurate": int((~accurate).sum()),
        "usable":   int(usable.sum()),
    }


# --------------------------------------------------------------------------- #
# Alignment, delta and quality diagnostics                                    #
# --------------------------------------------------------------------------- #
def _sector_anchors(lap, tel: pd.DataFrame):
    """
    Lap-relative times and telemetry distances of the four timing anchors of a
    lap: start line, sector-1 end, sector-2 end, finish line. These are the
    only points where a lap's position is known from *official timing* rather
    than from the integrated telemetry distance.
    """
    t = tel["SessionTime"].dt.total_seconds().to_numpy()
    d = tel["Distance"].to_numpy()
    t0 = lap["LapStartTime"].total_seconds()
    anchor_t = np.array([t0,
                         lap["Sector1SessionTime"].total_seconds(),
                         lap["Sector2SessionTime"].total_seconds(),
                         t0 + lap["LapTime"].total_seconds()])
    return anchor_t - t0, np.interp(anchor_t, t, d)


def cumulative_delta(lap_ref, tel_ref, lap_cmp, tel_cmp, n: int = 1500):
    """
    Core technical step. Two laps are sampled at different points in time, so
    we cannot subtract their time series directly. Instead we resample BOTH
    onto a common track-position grid and compare elapsed time at the same
    point on track.

    Naive alignment on the raw `Distance` channel is corrupted by the channel
    itself: each lap's distance is integrated independently from its speed
    trace, and metre-level disagreement between the two laps translates into
    ~0.1 s of spurious delta at racing speed (it left a 54 ms error on the
    final value in our tests). We therefore anchor the alignment at the four
    officially-timed points of each lap (start, sector 1/2 ends, finish) and
    normalise positions *within* each sector: the delta then passes exactly
    through the official cumulative sector gaps at every anchor, and distance
    drift can only distort the shape inside a single sector.

    Returns (s, delta): s in metres along the reference lap and
    delta(s) = t_cmp(s) - t_ref(s).
    delta > 0  =>  comparison driver is BEHIND (slower) at that point.
    """
    ta, da = tel_ref["t_s"].to_numpy(), tel_ref["Distance"].to_numpy()
    tb, db = tel_cmp["t_s"].to_numpy(), tel_cmp["Distance"].to_numpy()
    _, da_anchor = _sector_anchors(lap_ref, tel_ref)
    _, db_anchor = _sector_anchors(lap_cmp, tel_cmp)

    s_parts, delta_parts = [], []
    for i in range(3):
        f = np.linspace(0, 1, n // 3, endpoint=(i == 2))
        pos_a = da_anchor[i] + f * (da_anchor[i + 1] - da_anchor[i])
        pos_b = db_anchor[i] + f * (db_anchor[i + 1] - db_anchor[i])
        s_parts.append(pos_a)                       # reference-lap metres
        delta_parts.append(np.interp(pos_b, db, tb) - np.interp(pos_a, da, ta))
    return np.concatenate(s_parts), np.concatenate(delta_parts)


def local_leader(s: np.ndarray, delta: np.ndarray, smooth_m: float = 120.0):
    """
    True where the comparison driver is locally faster: the sign of the delta
    gradient says who is *gaining* time at each metre. The gradient is smoothed
    over ~smooth_m metres to suppress interpolation flicker.
    """
    grad = np.gradient(delta, s)
    diff_s = np.diff(s)
    med = np.median(diff_s) if len(diff_s) > 0 else 0.0
    if med > 0:
        win = max(3, int(round(smooth_m / med)))
        win = min(win, len(s))
    else:
        win = 3
    kernel = np.ones(win) / win
    grad_s = np.convolve(grad, kernel, mode="same")
    return grad_s < 0            # delta shrinking => comparison driver faster


def sampling_intervals(tel: pd.DataFrame) -> np.ndarray:
    """Telemetry is sampled irregularly; return the inter-sample gaps (seconds)."""
    return np.diff(tel["t_s"].to_numpy())


def channel_completeness(tel: pd.DataFrame, channels) -> pd.Series:
    """Fraction of non-null samples per channel (1.0 = no missing data)."""
    return pd.Series({c: tel[c].notna().mean() for c in channels})


def sector_boundaries(lap, tel: pd.DataFrame) -> list[float]:
    """
    Track distance of the sector 1/2 boundaries, interpolated from the lap's
    official sector-end session times onto the telemetry distance channel.
    (Sector data exist only as time checkpoints; the distance join is ours.)
    """
    t = tel["SessionTime"].dt.total_seconds().to_numpy()
    d = tel["Distance"].to_numpy()
    return [float(np.interp(lap[f"Sector{i}SessionTime"].total_seconds(), t, d))
            for i in (1, 2)]


def sector_gaps(lap_a, lap_b) -> list[float]:
    """Per-sector time gap in seconds, b - a (positive => reference faster)."""
    return [(lap_b[f"Sector{i}Time"] - lap_a[f"Sector{i}Time"]).total_seconds()
            for i in (1, 2, 3)]


def corner_speeds(tel: pd.DataFrame, corner_dist: np.ndarray,
                  window: float = 60.0, gate: float = 100.0) -> pd.DataFrame:
    """
    Entry / minimum / exit speed around each corner marker: entry and exit are
    the interpolated speeds `gate` metres before/after the marker, the minimum
    is taken inside +/- `window` metres.
    """
    d = tel["Distance"].to_numpy()
    v = tel["Speed"].to_numpy(dtype=float)
    rows = []
    for cd in corner_dist:
        m = (d >= cd - window) & (d <= cd + window)
        rows.append({
            "entry": float(np.interp(max(cd - gate, d.min()), d, v)),
            "vmin":  float(v[m].min()) if m.any() else np.nan,
            "exit":  float(np.interp(min(cd + gate, d.max()), d, v)),
        })
    return pd.DataFrame(rows)


def weather_summary(session) -> dict:
    """Session-conditions audit: sampling completeness, ranges, rain, red flags."""
    w = session.weather_data
    dur_min = (w["Time"].iloc[-1] - w["Time"].iloc[0]).total_seconds() / 60
    aborts = int((session.session_status["Status"] == "Aborted").sum())
    return {
        "samples": int(len(w)),
        "expected_samples_1_per_min": int(round(dur_min)) + 1,
        "missing_fraction": float(w.drop(columns=["Time"]).isna().mean().mean()),
        "air_temp_range_C":   [float(w["AirTemp"].min()),   float(w["AirTemp"].max())],
        "track_temp_range_C": [float(w["TrackTemp"].min()), float(w["TrackTemp"].max())],
        "any_rainfall": bool(w["Rainfall"].any()),
        "red_flags": aborts,
    }


def dataset_description(session, tel: pd.DataFrame) -> dict:
    """Structure/size audit of every table the project uses, with dtypes."""
    def describe(df: pd.DataFrame) -> dict:
        return {"rows": int(len(df)),
                "columns": {c: str(t) for c, t in df.dtypes.items()}}
    return {
        "laps":      describe(pd.DataFrame(session.laps)),
        "telemetry_one_lap": describe(tel),
        "weather":   describe(session.weather_data),
        "results":   describe(pd.DataFrame(session.results)),
    }
