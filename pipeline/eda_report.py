"""
eda_report.py  --  Reproducible EDA and data-quality audit pipeline for
"Same Car, Different Driver".

Produces every figure and metric documented in docs/methodology.md.
Each figure serves either as a feasibility prototype of a dashboard view
(Family 1) or as an empirical data-quality diagnostic (Family 2: missing data,
noise, distance-integration drift, track evolution, and cross-session variance).

Data loading requires an internet connection on first run; FastF1 caches each
session (~40-75 MB) locally and subsequent runs are served offline. Plotting
functions are pure (plain numpy/pandas inputs) and never touch FastF1 objects.

Shared domain logic (loading, lap validity, sector-anchored alignment, quality
diagnostics) lives in f1_domain.py, imported by both this script and build.py.

Run:  python pipeline/eda_report.py
"""

from __future__ import annotations
import json
import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import ListedColormap

from f1_domain import (
    load_quali, valid_laps, best_valid_lap, lap_telemetry, lap_accounting,
    cumulative_delta, local_leader, sampling_intervals, channel_completeness,
    sector_boundaries, sector_gaps, corner_speeds, weather_summary,
    dataset_description,
)

# --------------------------------------------------------------------------- #
# 0. Configuration                                                            #
# --------------------------------------------------------------------------- #
SEASON    = 2024
TEAM      = "McLaren"                 # both team-mates share the car
DRIVERS   = ("NOR", "PIA")            # (reference, comparison) 3-letter codes
REF_EVENT = "Italian Grand Prix"      # circuit used for the telemetry deep-dive

# Representative cross-circuit sample spanning archetypes (chronological order).
# Official lap lengths in metres from the FIA circuit information.
SAMPLE_EVENTS = [
    # (event name,            short label,   archetype,                  official length m)
    ("Bahrain Grand Prix",    "Bahrain",     "permanent",                5412),
    ("Monaco Grand Prix",     "Monaco",      "street, low-speed",        3337),
    ("Italian Grand Prix",    "Monza",       "permanent, high-speed",    5793),
    ("Singapore Grand Prix",  "Singapore",   "street, high-downforce",   4940),
    ("São Paulo Grand Prix",  "São Paulo",   "permanent, wet session",   4309),
]

_HERE        = os.path.dirname(os.path.abspath(__file__))
FIG_DIR      = os.path.abspath(os.path.join(_HERE, "..", "docs", "assets", "eda"))
METRICS_PATH = os.path.join(_HERE, "metrics.json")

# Constant two-colour driver identity carried across every figure (a design
# decision from the proposal; keep stable across all views).
COL    = {DRIVERS[0]: "#1f6feb", DRIVERS[1]: "#e8590c"}
PURPLE = "#9c36b5"                    # sector-fastest highlight (F1 convention)
GRAY   = "#495057"

plt.rcParams.update({
    "figure.dpi": 130, "savefig.dpi": 200, "font.size": 10,
    "font.family": "DejaVu Sans", "axes.grid": True, "grid.alpha": 0.25,
    "axes.spines.top": False, "axes.spines.right": False,
    "figure.autolayout": True,
})

TELEMETRY_CHANNELS = ["Speed", "Throttle", "Brake", "nGear", "RPM", "DRS", "X", "Y"]


# --------------------------------------------------------------------------- #
# 1-3. Loading, lap selection, alignment and quality diagnostics              #
#      (shared in f1_domain.py, imported above by both eda_report & build)    #
# --------------------------------------------------------------------------- #


# --------------------------------------------------------------------------- #
# 4. Plotting (pure functions: arrays/Series in, saved PDF+PNG paths out)     #
# --------------------------------------------------------------------------- #
def _save(fig, name: str) -> str:
    """Save as vector PDF (embedded by the report) + PNG (quick inspection)."""
    os.makedirs(FIG_DIR, exist_ok=True)
    base = os.path.join(FIG_DIR, name)
    fig.savefig(base + ".pdf", bbox_inches="tight", facecolor="white")
    fig.savefig(base + ".png", bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base + ".pdf"


def fig_laptime_box(laps_a, laps_b, da, db, name="fig01_laptimes"):
    """Distribution of the two drivers' *valid* qualifying laps, one event.
    (Prep/cool-down laps sit ~30 s slower and would flatten the plot; the
    accounting figure documents how many laps that filter removes.)"""
    rng = np.random.default_rng(0)
    fig, ax = plt.subplots(figsize=(3.3, 2.9))
    mins = []
    for i, (vals, d) in enumerate([(laps_a, da), (laps_b, db)]):
        vals = np.asarray(vals, dtype=float)
        vals = vals[np.isfinite(vals)]
        # The fastest lap is drawn once, as the star below; scatter only the
        # rest so each valid lap appears exactly once (the dot count then
        # matches the usable-lap count in the accounting figure/caption).
        rest = np.delete(vals, np.argmin(vals))
        x = np.full(len(rest), i) + rng.uniform(-.05, .05, len(rest))
        ax.scatter(x, rest, s=30, color=COL[d], alpha=.85,
                   edgecolor="white", lw=.5, zorder=3)
        ax.hlines(np.median(vals), i - .18, i + .18, color="black",
                  lw=1.2, zorder=2)
        ax.scatter([i], [np.min(vals)], s=170, marker="*", color=COL[d],
                   edgecolor="black", lw=.6, zorder=4)
        mins.append(np.min(vals))
    ax.annotate("", xy=(1, mins[1]), xytext=(0, mins[0]),
                arrowprops=dict(arrowstyle="-", color=GRAY, ls=":", lw=1))
    ax.text(.5, (mins[0] + mins[1]) / 2,
            f"  {abs(mins[1] - mins[0]):.3f}s", fontsize=8, color=GRAY,
            ha="left", va="bottom")
    ax.set_xticks([0, 1]); ax.set_xticklabels([da, db])
    ax.set_xlim(-.5, 1.5)
    ax.set_ylabel("Lap time (s)")
    ax.set_title("Valid laps (★ = fastest, — median)", loc="left", fontsize=10)
    return _save(fig, name)


def fig_accounting(acc_a, acc_b, da, db, name="fig02_accounting"):
    """Audit of how many laps survive each quality filter, one event."""
    cats   = ["total", "accurate", "deleted", "inout_or_inaccurate", "usable"]
    labels = ["Recorded", "Accurate", "Deleted", "In/out,\ninacc.", "Usable"]
    fig, ax = plt.subplots(figsize=(3.3, 2.9))
    w, x = .38, np.arange(len(cats))
    ax.bar(x - w/2, [acc_a[c] for c in cats], w, color=COL[da], label=da)
    ax.bar(x + w/2, [acc_b[c] for c in cats], w, color=COL[db], label=db)
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=7)
    ax.set_ylabel("Laps"); ax.legend(frameon=False, fontsize=8)
    ax.set_title("From recorded to usable", loc="left", fontsize=10)
    return _save(fig, name)


def fig_sampling(intervals, name="fig03_sampling"):
    """Histogram of telemetry inter-sample intervals (irregular by design)."""
    intervals = intervals[np.isfinite(intervals)]
    med = np.median(intervals)
    fig, ax = plt.subplots(figsize=(3.3, 2.7))
    ax.hist(intervals * 1000, bins=40, color=GRAY)
    ax.axvline(med * 1000, color=PURPLE, lw=2, label=f"median {med*1000:.0f} ms")
    mx = np.max(intervals) * 1000
    ax.annotate(f"max {mx/1000:.2f} s", xy=(mx, 0), xytext=(mx, ax.get_ylim()[1]*.25),
                ha="right", fontsize=7.5, color=GRAY,
                arrowprops=dict(arrowstyle="->", color=GRAY, lw=.8))
    ax.set_xlabel("Inter-sample interval (ms)"); ax.set_ylabel("Count")
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("Telemetry sampling cadence", loc="left", fontsize=10)
    return _save(fig, name)


def fig_completeness(comp_a, comp_b, da, db, name="fig04_completeness"):
    """Per-channel completeness (1.0 = no missing samples)."""
    chans = list(comp_a.index)
    fig, ax = plt.subplots(figsize=(3.3, 2.7))
    y = np.arange(len(chans))
    ax.barh(y - .2, comp_a.values, .4, color=COL[da], label=da)
    ax.barh(y + .2, comp_b.values, .4, color=COL[db], label=db)
    ax.set_yticks(y); ax.set_yticklabels(chans, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlim(0.9, 1.004); ax.set_xlabel("Fraction non-null")
    ax.legend(fontsize=8, loc="lower left", frameon=True,
              facecolor="white", edgecolor="none", framealpha=.9)
    ax.set_title("Channel completeness", loc="left", fontsize=10)
    return _save(fig, name)


def fig_distance_drift(labels, measured, official, name="fig05_distance_drift"):
    """FastF1's integrated lap distance vs the official circuit length."""
    measured, official = np.asarray(measured, float), np.asarray(official, float)
    diff = measured - official
    pct  = 100 * diff / official
    fig, ax = plt.subplots(figsize=(3.3, 2.7))
    y = np.arange(len(labels))
    ax.barh(y, diff, .55, color=GRAY)
    ax.axvline(0, color="black", lw=.8)
    for yi, (d, p) in enumerate(zip(diff, pct)):
        ax.text(d + np.sign(d) * 2, yi, f"{p:+.2f}%", va="center", fontsize=7.5,
                ha="left" if d >= 0 else "right")
    ax.set_yticks(y); ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Measured − official length (m)")
    ax.margins(x=0.25)
    ax.set_title("Distance-integration drift", loc="left", fontsize=10)
    return _save(fig, name)


def fig_conditions(minutes, air, track, rain, name="fig06_conditions"):
    """Air/track temperature over the session; rain periods shaded."""
    fig, ax = plt.subplots(figsize=(3.3, 2.7))
    ax.plot(minutes, track, color="#c92a2a", lw=1.6)
    ax.plot(minutes, air,   color="#1971c2", lw=1.6)
    ax.text(minutes[-1], track[-1], " track", color="#c92a2a",
            va="center", fontsize=8)
    ax.text(minutes[-1], air[-1], " air", color="#1971c2",
            va="center", fontsize=8)
    rain = np.asarray(rain, dtype=bool)
    if rain.any():
        ax.fill_between(minutes, *ax.get_ylim(), where=rain,
                        color="#74c0fc", alpha=.3, label="rain")
        ax.legend(frameon=False, fontsize=8)
    ax.set_xlabel("Session time (min)"); ax.set_ylabel("Temperature (°C)")
    ax.margins(x=0.12)
    ax.set_title("Session conditions", loc="left", fontsize=10)
    return _save(fig, name)


def fig_track_delta(x, y, b_faster, corners_xy, corner_labels, da, db,
                    name="fig07_trackmap"):
    """
    Dashboard hero-view prototype: racing line coloured by which driver is
    locally faster, with official corner numbers annotated.
    """
    pts  = np.array([x, y]).T.reshape(-1, 1, 2)
    segs = np.concatenate([pts[:-1], pts[1:]], axis=1)
    fig, ax = plt.subplots(figsize=(4.6, 4.0))
    cmap = ListedColormap([COL[da], COL[db]])
    lc = LineCollection(segs, cmap=cmap, linewidth=3.6)
    lc.set_array(np.asarray(b_faster[:-1], dtype=float))
    lc.set_clim(0, 1)
    ax.add_collection(lc)
    # corner annotations, offset outward from the centroid
    cx, cy = np.mean(x), np.mean(y)
    for (px, py), lbl in zip(corners_xy, corner_labels):
        vx, vy = px - cx, py - cy
        n = np.hypot(vx, vy) or 1.0
        off = 950
        ax.text(px + off * vx / n, py + off * vy / n, lbl, fontsize=6.5,
                color=GRAY, ha="center", va="center")
    ax.autoscale(); ax.margins(0.06)
    ax.set_aspect("equal"); ax.axis("off"); ax.grid(False)
    handles = [plt.Line2D([0], [0], color=COL[d], lw=3) for d in (da, db)]
    ax.legend(handles, [f"{da} faster", f"{db} faster"], frameon=False,
              fontsize=8, loc="lower right")
    ax.set_title("Locally faster driver, by track section", loc="left", fontsize=10)
    return _save(fig, name)


def fig_aligned_traces(s, delta, da_dist, da_speed, da_throttle, da_brake,
                       db_dist, db_speed, db_throttle, db_brake,
                       bounds, winners, margins, da, db,
                       name="fig08_aligned_traces"):
    """
    Dashboard aligned-traces prototype: cumulative delta, speed and driver
    inputs on one shared distance axis, visually divided by sector, with each
    sector's faster driver highlighted (purple annotation, winner-tinted span).
    """
    fig, axes = plt.subplots(4, 1, figsize=(6.6, 6.4), sharex=True,
                             gridspec_kw={"height_ratios": [1.25, 1.25, .65, .65]})
    ax_d, ax_v, ax_t, ax_b = axes
    smax = float(np.max(s))
    spans = [(0, bounds[0]), (bounds[0], bounds[1]), (bounds[1], smax)]

    # sector division + winner highlight on every panel
    for ax in axes:
        for b in bounds:
            ax.axvline(b, color=GRAY, lw=.8, ls="--", alpha=.6)
        for (s0, s1), w in zip(spans, winners):
            ax.axvspan(s0, s1, color=COL[w], alpha=.05)
    for i, ((s0, s1), w, m) in enumerate(zip(spans, winners, margins)):
        ax_d.text((s0 + s1) / 2, 1.03, f"S{i+1}  {w} by {abs(m):.3f}s",
                  transform=ax_d.get_xaxis_transform(), ha="center",
                  fontsize=8, color=PURPLE, fontweight="bold")

    # delta
    ax_d.axhline(0, color="black", lw=.8)
    ax_d.plot(s, delta, color="black", lw=1.6)
    ax_d.fill_between(s, 0, delta, where=delta >= 0, color=COL[da], alpha=.25)
    ax_d.fill_between(s, 0, delta, where=delta < 0, color=COL[db], alpha=.25)
    ax_d.set_ylabel(f"Δt (s)\n{db} − {da}")
    ax_d.text(.01, .93, f"{da} ahead", transform=ax_d.transAxes,
              color=COL[da], fontsize=8)
    ax_d.text(.01, .05, f"{db} ahead", transform=ax_d.transAxes,
              color=COL[db], fontsize=8)

    # speed
    ax_v.plot(da_dist, da_speed, color=COL[da], lw=1.4, label=da)
    ax_v.plot(db_dist, db_speed, color=COL[db], lw=1.4, label=db, alpha=.9)
    ax_v.set_ylabel("Speed\n(km/h)")
    ax_v.legend(frameon=False, fontsize=8, ncol=2, loc="lower center")

    # throttle
    ax_t.plot(da_dist, da_throttle, color=COL[da], lw=1.1)
    ax_t.plot(db_dist, db_throttle, color=COL[db], lw=1.1, alpha=.9)
    ax_t.set_ylabel("Throttle\n(%)")
    ax_t.set_yticks([0, 100])

    # brake (boolean channel)
    ax_b.fill_between(da_dist, 0, np.asarray(da_brake, float),
                      color=COL[da], alpha=.55, step="mid", lw=0)
    ax_b.fill_between(db_dist, 0, -np.asarray(db_brake, float),
                      color=COL[db], alpha=.55, step="mid", lw=0)
    ax_b.set_ylabel("Brake")
    ax_b.set_yticks([-1, 1]); ax_b.set_yticklabels([db, da], fontsize=7)
    ax_b.set_xlabel("Lap distance (m)")
    ax_b.set_xlim(0, smax)
    return _save(fig, name)


def fig_sector_gap(gaps, da, db, name="fig09_sector_gap"):
    """Dashboard sector-bar prototype: diverging per-sector time gap."""
    fig, ax = plt.subplots(figsize=(3.3, 2.4))
    y = np.arange(3)
    colors = [COL[da] if g > 0 else COL[db] for g in gaps]
    ax.barh(y, gaps, .55, color=colors)
    ax.axvline(0, color="black", lw=.8)
    for yi, g in enumerate(gaps):
        ax.text(g + np.sign(g) * .003, yi, f"{abs(g):.3f}s", va="center",
                fontsize=8, ha="left" if g >= 0 else "right")
    ax.set_yticks(y); ax.set_yticklabels(["S1", "S2", "S3"])
    ax.invert_yaxis()
    ax.set_xlabel(f"Sector gap (s)   {db} − {da}")
    ax.text(.98, .95, f"→ {da} faster", transform=ax.transAxes,
            color=COL[da], fontsize=8, ha="right")
    ax.text(.02, .05, f"← {db} faster", transform=ax.transAxes,
            color=COL[db], fontsize=8)
    ax.margins(x=0.3)
    ax.set_title("Best-lap gap by sector", loc="left", fontsize=10)
    return _save(fig, name)


def fig_evolution(segments, da, db, name="fig10_evolution"):
    """
    Dashboard session-evolution prototype: valid lap times over the session,
    with the Q1/Q2/Q3 segments (reconstructed by FastF1 from session-status
    timestamps) shaded.

    `segments` is a list of up to three dicts, one per Q segment, each mapping
    driver code -> (session_minutes, laptime_seconds) arrays.
    """
    fig, ax = plt.subplots(figsize=(6.6, 2.9))
    for i, seg in enumerate(segments):
        t_all = np.concatenate([seg[d][0] for d in seg if len(seg[d][0])])
        if not len(t_all):
            continue
        t0, t1 = t_all.min() - 1.5, t_all.max() + 1.5
        ax.axvspan(t0, t1, color=GRAY, alpha=.07 if i % 2 == 0 else .14)
        ax.text((t0 + t1) / 2, .97, f"Q{i+1}", transform=ax.get_xaxis_transform(),
                ha="center", fontsize=9, color=GRAY, fontweight="bold")
        for d in (da, db):
            t, y = seg.get(d, ((), ()))
            if len(t):
                ax.plot(t, y, "o-", color=COL[d], ms=4.5, lw=1.1,
                        label=d if i == 0 else None)
    ax.set_xlabel("Session time (min)"); ax.set_ylabel("Lap time (s)")
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("Valid lap times across the session", loc="left")
    return _save(fig, name)


def fig_cumulative_advantage(labels, gaps, da, db, name="fig11_cumulative"):
    """Dashboard cumulative-advantage prototype over the sampled rounds."""
    cum = np.cumsum(gaps)
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(3.6, 2.7))
    ax.axhline(0, color="black", lw=.8)
    ax.plot(x, cum, "o-", color=GRAY, lw=1.6, ms=5, zorder=3)
    ax.fill_between(x, 0, cum, where=cum >= 0, color=COL[da],
                    alpha=.2, interpolate=True)
    ax.fill_between(x, 0, cum, where=cum < 0, color=COL[db],
                    alpha=.2, interpolate=True)
    for xi, (c, g) in enumerate(zip(cum, gaps)):
        ax.annotate(f"{g:+.2f}", (xi, c), textcoords="offset points",
                    xytext=(0, 7), ha="center", fontsize=7, color=GRAY)
    ax.margins(y=0.18)
    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=7.5, rotation=20)
    ax.set_ylabel(f"Cumulative gap (s)\n{db} − {da}")
    ax.text(.02, .93, f"{da} leads", transform=ax.transAxes,
            color=COL[da], fontsize=8)
    ax.set_title("Cumulative qualifying advantage", loc="left", fontsize=10)
    return _save(fig, name)


def fig_head_to_head(wins_a, wins_b, da, db, name="fig12_h2h"):
    """Dashboard head-to-head prototype: qualifying wins across sampled rounds."""
    fig, ax = plt.subplots(figsize=(2.9, 2.7))
    bars = ax.bar([0, 1], [wins_a, wins_b], .55, color=[COL[da], COL[db]])
    for b, v in zip(bars, [wins_a, wins_b]):
        ax.text(b.get_x() + b.get_width()/2, v + .05, str(v),
                ha="center", fontsize=12, fontweight="bold")
    ax.set_xticks([0, 1]); ax.set_xticklabels([da, db])
    ax.set_ylabel("Qualifying wins")
    ax.set_ylim(0, max(wins_a, wins_b) + 1)
    ax.set_yticks(range(0, max(wins_a, wins_b) + 2))
    ax.set_title("Head-to-head (sampled rounds)", loc="left", fontsize=10)
    return _save(fig, name)


# --------------------------------------------------------------------------- #
# 5. Orchestration                                                            #
# --------------------------------------------------------------------------- #
def _jsonable(obj):
    if isinstance(obj, (np.integer,)):  return int(obj)
    if isinstance(obj, (np.floating,)): return float(obj)
    if isinstance(obj, (np.bool_,)):    return bool(obj)
    if isinstance(obj, np.ndarray):     return obj.tolist()
    if isinstance(obj, (pd.Timestamp, pd.Timedelta)): return str(obj)
    return str(obj)


def main():
    da, db = DRIVERS
    metrics: dict = {"season": SEASON, "team": TEAM, "drivers": list(DRIVERS),
                     "reference_event": REF_EVENT}

    # ---- load all sampled sessions (served from the FastF1 cache after run 1)
    sessions, failed = {}, {}
    for ev, *_ in SAMPLE_EVENTS:
        try:
            print(f"loading {ev} ...")
            sessions[ev] = load_quali(SEASON, ev)
        except Exception as e:                      # missing/atypical session
            failed[ev] = str(e)
            print(f"  SKIP {ev}: {e}")
    metrics["failed_sessions"] = failed
    ref = sessions[REF_EVENT]

    # ---- reference-event deep dive -----------------------------------------
    la, lb = best_valid_lap(ref.laps, da), best_valid_lap(ref.laps, db)
    ta, tb = lap_telemetry(la), lap_telemetry(lb)
    s, delta = cumulative_delta(la, ta, lb, tb)
    b_faster = local_leader(s, delta)

    official_gap = (lb["LapTime"] - la["LapTime"]).total_seconds()
    metrics["reference_lap"] = {
        da: {"laptime_s": la["LapTime"].total_seconds(), "compound": la["Compound"]},
        db: {"laptime_s": lb["LapTime"].total_seconds(), "compound": lb["Compound"]},
        "official_gap_s": official_gap,
        "delta_final_s": float(delta[-1]),
        "delta_reconciliation_error_ms": abs(float(delta[-1]) - official_gap) * 1000,
    }

    # dataset structure (criterion 1)
    metrics["dataset_description"] = dataset_description(ref, ta)

    # sampling + completeness (criterion 3)
    iv = np.concatenate([sampling_intervals(ta), sampling_intervals(tb)])
    metrics["sampling"] = {
        "median_ms": float(np.median(iv) * 1000),
        "p95_ms": float(np.percentile(iv, 95) * 1000),
        "max_ms": float(np.max(iv) * 1000),
        "samples_per_lap": {da: int(len(ta)), db: int(len(tb))},
    }
    comp_a = channel_completeness(ta, TELEMETRY_CHANNELS)
    comp_b = channel_completeness(tb, TELEMETRY_CHANNELS)
    metrics["completeness"] = {da: comp_a.to_dict(), db: comp_b.to_dict()}

    # sectors
    bounds  = sector_boundaries(la, ta)
    sgaps   = sector_gaps(la, lb)
    winners = [da if g > 0 else db for g in sgaps]
    metrics["sectors"] = {"boundaries_m": bounds, "gaps_s_b_minus_a": sgaps,
                          "winners": winners}

    # corners (hero-map annotation + corner-speed table)
    ci = ref.get_circuit_info()
    corners = ci.corners
    labels = [f"{int(n)}{l}" for n, l in zip(corners["Number"], corners["Letter"])]
    cs_a = corner_speeds(ta, corners["Distance"].to_numpy())
    cs_b = corner_speeds(tb, corners["Distance"].to_numpy())
    corner_table = pd.DataFrame({
        "corner": labels,
        "dist_m": corners["Distance"].round(0).astype(int),
        f"entry_{da}": cs_a["entry"].round(1), f"entry_{db}": cs_b["entry"].round(1),
        f"vmin_{da}":  cs_a["vmin"].round(1),  f"vmin_{db}":  cs_b["vmin"].round(1),
        f"exit_{da}":  cs_a["exit"].round(1),  f"exit_{db}":  cs_b["exit"].round(1),
    })
    corner_table["vmin_faster"] = np.where(cs_a["vmin"] >= cs_b["vmin"], da, db)
    metrics["corner_speeds"] = corner_table.to_dict(orient="records")

    # Q1/Q2/Q3 segmentation (native FastF1 reconstruction from session status)
    segments, seg_counts = [], []
    for q_laps in ref.laps.split_qualifying_sessions():
        seg = {}
        if q_laps is not None:
            for d in (da, db):
                ok = valid_laps(q_laps, d)
                ok = ok[ok["LapTime"].notna()]
                seg[d] = (ok["LapStartTime"].dt.total_seconds().to_numpy() / 60,
                          ok["LapTime"].dt.total_seconds().to_numpy())
        segments.append(seg)
        seg_counts.append({d: int(len(seg.get(d, ((), ()))[0])) for d in (da, db)})
    metrics["q_segments_valid_laps"] = seg_counts

    # ---- cross-circuit diagnostics ------------------------------------------
    accounting, weather, drift, gaps_rows = {}, {}, [], []
    for ev, short, archetype, off_len in SAMPLE_EVENTS:
        if ev not in sessions:
            continue
        ses = sessions[ev]
        accounting[ev] = {d: lap_accounting(ses.laps, d) for d in (da, db)}
        weather[ev] = weather_summary(ses)
        fl = ses.laps.pick_fastest()
        drift.append({"event": short,
                      "measured_m": float(fl.get_telemetry()["Distance"].max()),
                      "official_m": off_len})
        try:
            a = best_valid_lap(ses.laps, da)["LapTime"].total_seconds()
            b = best_valid_lap(ses.laps, db)["LapTime"].total_seconds()
            gaps_rows.append({"event": short, "a": a, "b": b, "gap": b - a})
        except ValueError as e:
            gaps_rows.append({"event": short, "a": None, "b": None,
                              "gap": None, "note": str(e)})
    metrics["accounting"] = accounting
    metrics["weather"] = weather
    metrics["distance_drift"] = drift
    metrics["cross_circuit_gaps"] = gaps_rows

    # circuit-stats strip feasibility (reference event)
    pole = pd.DataFrame(ref.results)
    pole_row = pole.loc[pole["Position"] == 1].iloc[0]
    metrics["circuit_stats"] = {
        "event": REF_EVENT,
        "session_date": str(ref.date),
        "official_length_m": next(l for e, _, _, l in SAMPLE_EVENTS if e == REF_EVENT),
        "measured_length_m": float(ta["Distance"].max()),
        "corners": int(len(corners)),
        "pole": {"driver": pole_row["Abbreviation"],
                 "time_s": pole_row["Q3"].total_seconds()},
        "weather": weather[REF_EVENT],
        "lap_record_available_from_fastf1": False,   # needs an external source
    }

    # ---- figures -------------------------------------------------------------
    figs = [
        fig_laptime_box(
            valid_laps(ref.laps, da)["LapTime"].dt.total_seconds(),
            valid_laps(ref.laps, db)["LapTime"].dt.total_seconds(), da, db),
        fig_accounting(accounting[REF_EVENT][da], accounting[REF_EVENT][db], da, db),
        fig_sampling(iv),
        fig_completeness(comp_a, comp_b, da, db),
        fig_distance_drift([r["event"] for r in drift],
                           [r["measured_m"] for r in drift],
                           [r["official_m"] for r in drift]),
        fig_conditions(
            (ref.weather_data["Time"].dt.total_seconds()
             - ref.weather_data["Time"].dt.total_seconds().iloc[0]).to_numpy() / 60,
            ref.weather_data["AirTemp"].to_numpy(),
            ref.weather_data["TrackTemp"].to_numpy(),
            ref.weather_data["Rainfall"].to_numpy()),
        fig_track_delta(
            np.interp(s, ta["Distance"], ta["X"]),
            np.interp(s, ta["Distance"], ta["Y"]),
            b_faster, corners[["X", "Y"]].to_numpy(), labels, da, db),
        fig_aligned_traces(
            s, delta,
            ta["Distance"], ta["Speed"], ta["Throttle"], ta["Brake"],
            tb["Distance"], tb["Speed"], tb["Throttle"], tb["Brake"],
            bounds, winners, sgaps, da, db),
        fig_sector_gap(sgaps, da, db),
        fig_evolution(segments, da, db),
    ]
    valid = [r for r in gaps_rows if r["gap"] is not None]
    figs.append(fig_cumulative_advantage([r["event"] for r in valid],
                                         [r["gap"] for r in valid], da, db))
    wins_a = sum(1 for r in valid if r["gap"] > 0)
    wins_b = sum(1 for r in valid if r["gap"] < 0)
    figs.append(fig_head_to_head(wins_a, wins_b, da, db))
    metrics["head_to_head_sampled"] = {da: wins_a, db: wins_b}

    # ---- metrics + console summary -------------------------------------------
    with open(METRICS_PATH, "w") as f:
        json.dump(metrics, f, indent=2, default=_jsonable)

    print("\n" + "=" * 70)
    print(f"{REF_EVENT} {SEASON} Q  |  {da} {la['LapTime'].total_seconds():.3f}s"
          f"  vs  {db} {lb['LapTime'].total_seconds():.3f}s"
          f"  ->  gap {official_gap:+.3f}s")
    print(f"delta trace final value {delta[-1]:+.3f}s "
          f"(reconciliation error "
          f"{metrics['reference_lap']['delta_reconciliation_error_ms']:.0f} ms)")
    print(f"sector gaps (b-a): "
          + "  ".join(f"S{i+1} {g:+.3f}s ({w})"
                      for i, (g, w) in enumerate(zip(sgaps, winners))))
    print(f"sampling median {metrics['sampling']['median_ms']:.0f} ms | "
          f"head-to-head (sampled) {da} {wins_a}-{wins_b} {db}")
    for r in drift:
        print(f"drift {r['event']:<10} measured {r['measured_m']:.0f} m "
              f"vs official {r['official_m']} m")
    print(f"figures -> {FIG_DIR}")
    print(f"metrics -> {METRICS_PATH}")
    print("=" * 70)


if __name__ == "__main__":
    main()
