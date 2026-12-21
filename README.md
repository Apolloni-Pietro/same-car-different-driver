# Same Car, Different Driver — F1 Teammate Telemetry Explorer

[![Live Demo](https://img.shields.io/badge/Live%20Demo-GitHub%20Pages-2ea44f?style=flat-square)](https://apolloni-pietro.github.io/same-car-different-driver/)
[![Vue 3](https://img.shields.io/badge/Vue-3.5-42b883?style=flat-square&logo=vuedotjs&logoColor=white)](https://vuejs.org/)
[![D3.js](https://img.shields.io/badge/D3.js-v7-f9a03c?style=flat-square&logo=d3dotjs&logoColor=white)](https://d3js.org/)
[![Python](https://img.shields.io/badge/Python-FastF1%20%7C%20pandas-3776ab?style=flat-square&logo=python&logoColor=white)](https://docs.fastf1.dev/)
[![Docker](https://img.shields.io/badge/Docker-Multi--Stage%20Nginx-2496ed?style=flat-square&logo=docker&logoColor=white)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue?style=flat-square)](LICENSE)

An interactive **Formula 1 qualifying telemetry dashboard** covering **8 full seasons (2018–2025, all 10 teams)** that isolates **driver skill from car performance**. Built end-to-end with a reproducible **Python / FastF1 / Parquet** data pipeline and a custom **Vue 3 + D3.js v7** visualization frontend packaged with **Docker** and **GitHub Pages**.

> **Core Thesis:** In motorsport, driver talent and car speed are normally entangled. A teammate pairing is the closest thing F1 has to a **natural controlled experiment**—same chassis, same power unit, same upgrade package, different human at the wheel. Focusing on qualifying push laps strips away race confounds (fuel burn, tire degradation, traffic, pit strategy) to show *where* on a circuit and *how* (braking, mid-corner speed, throttle application) one driver outperforms another.

![Single Grand Prix Telemetry Detail View — McLaren 2025 Australian GP](docs/assets/dashboard-detail.png)

---

## Live Demo

Explore every team and Grand Prix from 2018 to 2025 directly in your browser (desktop recommended for horizontal telemetry resolution):

**[Launch Live Dashboard →](https://apolloni-pietro.github.io/same-car-different-driver/)**

---

## What You Can Explore

The interface toggles between two linked views via the **R / S** switch in the header, anchored by a shared **Circuit Stats** strip at the bottom:

1. **Single Grand Prix Detail (`R`)** *(shown above)*
   - **Annotated GPS Track Map:** Racing line colored by the locally faster driver, official corner numbers, and peak-speed marker.
   - **Distance-Aligned Telemetry Stack:** Cumulative time gap ($\Delta t$), speed, throttle, and binary brake channels aligned on a shared track-distance axis, with **bidirectional linked hover crosshairs** synced to the track map.
   - **Sector Breakdown, Session Evolution (Q1/Q2/Q3), and Corner-Speed Table:** Quantifies entry, minimum, and exit speeds at every official corner.

2. **Seasonal Recap (`S`)**
   - **Cumulative Qualifying Advantage & Running Head-to-Head:** Matched round-by-round charts tracking how the teammate battle unfolds across the full championship.
   - **Season Advantage Graphic & Plain-Language Driver Stats:** Auto-computed dry-session average gap, longest qualifying win streaks, wet-session callouts, and separate substitute-driver records.

| Seasonal Recap (McLaren 2025) | Mid-Season Driver Swap Handling (Red Bull 2019) |
| :---: | :---: |
| ![Seasonal Recap — McLaren 2025](docs/assets/dashboard-season.png) | ![Mid-Season Swap Handling — Red Bull 2019](docs/assets/dashboard-swap-handling.png) |

---

## Key Engineering & Data-Quality Highlights

Rather than wrapping an off-the-shelf charting library around raw API dumps, every visual and pipeline decision grew out of empirical data audits across historical seasons:

| Challenge Discovered | Root Cause | Solution Implemented | Deep Dive |
| :--- | :--- | :--- | :---: |
| **54 ms alignment error** on a 109 ms lap gap | FastF1 integrates `Distance` per lap from integer-quantized (`1 km/h`) speed, undershooting official circuit lengths by **0.6–2.2%** (up to `-72 m` at Monaco) | **Sector-anchored distance normalization** pinned to all 4 official FIA timing points (start, S1, S2, finish), reconciling to official lap gaps to machine precision | [Methodology](docs/methodology.md#sector-anchored-distance-alignment) |
| **Silent cross-team bug** (`-6.887 s` VER vs. GAS in 2019 R16) | Mid-season swaps (e.g., Gasly demoted to Toro Rosso, replaced by Albon) caused naive season-level lookups to compare drivers in *different cars* | **Per-round seat resolution** (`pipeline/roster.py`) anchored to the season's contracted pair; substitute rounds are excluded from H2H tallies and marked with `⇄` badges & `◆` markers | [Methodology](docs/methodology.md#per-round-roster-resolution--mid-season-swaps) |
| **Color collisions across 10 teams** | Fixed hue pairs (e.g., blue/orange) clash with real team liveries when scaling to the full grid | **Dynamic livery-hue + fixed HSL lightness (`0.42` vs. `0.74`)** system (`web/src/lib/colors.js`): shared hue = same car, lightness gap = driver identity (color-vision-deficiency resilient) | [Design Evolution](docs/design-evolution.md#accessible-livery-derived-color-system) |
| **Binary brake telemetry** | Official F1 broadcast feeds report brake as on/off boolean, not pressure percentage | Rendered as **mirrored filled step-areas** around a shared baseline instead of misleading smoothed curves, paired with live crosshair readouts | [Design Evolution](docs/design-evolution.md#honest-encoding-of-binary-brake-telemetry) |
| **Wet-session & missing-data distortion** | Wet qualifying gaps run **~10× larger** than dry gaps (`1.281 s` at São Paulo 2024 vs. `0.07–0.12 s` dry) | Wet sessions explicitly flagged (`☂` sidebar badge, `○` open chart markers, excluded from dry averages); unavailable telemetry fails gracefully with clear UI messaging | [Methodology](docs/methodology.md#cross-session-consistency--wet-weather-outliers) |

---

## Architecture & Repository Structure

The system separates **offline data extraction & validation (Python)** from **zero-backend interactive visualization (Vue 3 + D3.js)**. Precomputing static JSON payloads (~92 MB across 1,741 files, gzip-compressed on the wire by Nginx / GitHub Pages) enables instant, offline-capable exploration with zero runtime API dependencies.

```mermaid
flowchart LR
    A["FastF1 + Jolpica-F1\n(Official Timing & Telemetry)"] -->|warm_cache.py| B["Local FastF1 Cache"]
    B -->|build.py extract| C["pipeline/cache/\nParquet + meta.json\n(gitignored)"]
    C -->|build.py emit\nf1_domain.py + roster.py| D["web/public/data/\nStatic JSON (2018–2025)"]
    D --> E["web/\nVue 3 + D3.js v7 + Vite"]
    E -->|GitHub Actions| F["GitHub Pages\n(Live Demo)"]
    E -->|Dockerfile + Nginx| G["Docker Compose\n(localhost:8080)"]
```

```text
same-car-different-driver/
├── .github/workflows/deploy.yml   # CI Vite build check + automated GitHub Pages deploy
├── docker-compose.yml             # One-command self-contained Nginx container
├── docs/
│   ├── methodology.md             # Data audit, 54 ms drift proof, lap funnel, swap fix
│   ├── design-evolution.md        # Figma wireframes → UI decisions & retrospective
│   └── assets/                    # Dashboard screenshots, wireframes, and EDA audit plots
├── pipeline/
│   ├── requirements.txt           # Python dependencies (FastF1, pandas, NumPy, PyArrow, Matplotlib)
│   ├── f1_domain.py               # Shared validity filters, sector-anchored delta, corner speeds
│   ├── roster.py                  # Per-event roster resolution & contracted-pair detection
│   ├── build.py                   # Two-stage extract (Parquet) + emit (static JSON) CLI
│   ├── warm_cache.py              # Rate-limit-aware FastF1 session pre-fetcher
│   ├── eda_report.py              # Reproducible EDA & data-quality figure generator
│   └── metrics.json               # Machine-readable audit metrics referenced in docs/
└── web/
    ├── Dockerfile                 # Multi-stage node:22-alpine → nginx:1.27-alpine
    ├── nginx.conf                 # SPA fallback + gzip compression for JSON telemetry
    ├── package.json               # Vue 3.5, D3.js 7.9, Vite 6
    ├── public/data/               # Precomputed 2018–2025 qualifying JSON payloads
    └── src/                       # Reactive store, HSL color system, 13 custom Vue/D3 components
```

---

## Quick Start

### Option 1: Docker (Zero Local Dependencies)
Runs a self-contained Nginx container serving the prebuilt dashboard and 2018–2025 telemetry offline:

```bash
docker compose up --build
```
Open **[http://localhost:8080](http://localhost:8080)**. Stop with `docker compose down`.

### Option 2: Local Frontend Development (Node.js 22+)

```bash
cd web
npm ci
npm run dev      # Dev server at http://localhost:5173
npm run build    # Static production bundle in web/dist/
```

### Option 3: Running the Python Data Pipeline (Optional / Extending Seasons)
The precomputed 2018–2025 JSON dataset is already included in `web/public/data/`. To regenerate JSONs, backfill newer seasons, or reproduce the EDA audit figures:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r pipeline/requirements.txt

# 1. (Optional) Pre-warm local FastF1 cache (respects API rate limits)
python pipeline/warm_cache.py

# 2. Extract cached sessions to Parquet and emit static JSONs into web/public/data/
python pipeline/build.py                      # All cached seasons (2018–2025)
python pipeline/build.py --seasons 2024       # Single season
python pipeline/build.py --emit-only          # Rebuild JSONs from Parquet cache offline

# 3. Reproduce EDA audit plots (docs/assets/eda/) and pipeline/metrics.json
python pipeline/eda_report.py
```

---

## Documentation & Case Studies

- **[Data Methodology & Quality Audit](docs/methodology.md)** — Full empirical audit of FastF1 qualifying data: lap-validity funnel (~33% usable rate), telemetry cadence (`122 ms` median, `1.10 s` max gap), `0.6–2.2%` distance-integration drift proof, track-temperature evolution confounder, and mid-season roster bug resolution.
- **[Design Evolution & Engineering Retrospective](docs/design-evolution.md)** — Side-by-side comparison from initial Figma wireframes to the delivered dark-mode UI, documenting every deliberate scope and encoding trade-off.

---

## Known Limitations & Future Work

- **Qualifying-only scope:** Deliberately excludes race stints to avoid fuel-load, tire-degradation, and traffic confounds. Extending to race pace requires a dedicated fuel/stint normalization layer.
- **Unobservable car differences:** While teammates share the same base car, minor setup differences and staggered upgrade allocations are not exposed in public telemetry.
- **Desktop-first layout:** Horizontal distance-aligned telemetry traces lose analytical legibility when compressed onto narrow phone screens; a mobile companion would require a dedicated single-channel, sector-by-sector redesign.
- **Historical lap records omitted:** FastF1 does not expose official circuit lap records, and circuit lengths are integrated from telemetry (`≈`, 0.6–2.2% below FIA official figures) rather than maintaining a manual lookup table that could silently go stale.

---

## Attribution & License

- **Code:** Released under the [MIT License](LICENSE).
- **Data:** Sourced via [FastF1](https://docs.fastf1.dev/) (`v3.8.3`) and [Jolpica-F1](https://github.com/jolpica/jolpica-f1). This project is an independent analytical visualization and is not affiliated with Formula 1.
