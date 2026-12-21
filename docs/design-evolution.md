# Design Evolution & Engineering Retrospective

This document traces **Same Car, Different Driver** from its initial Figma wireframes and problem specification to the delivered Vue 3 + D3.js dashboard—explaining *what changed*, *why those changes were made*, and the engineering lessons learned when scaling from a single curated pairing to 8 seasons of real historical data.

---

## 1. From Wireframes to Delivered Dashboard

The core two-page architecture—toggled via a single **R / S** switch in the header and grounded by a shared **Circuit Stats** strip—carried directly from early Figma wireframes into production:

### Single Grand Prix Detail (`R`)

| Low-Fidelity Wireframe | Delivered Vue 3 + D3.js Dashboard |
| :---: | :---: |
| ![Wireframe — Page R](assets/wireframe-detail.png) | ![Delivered Dashboard — Page R](assets/dashboard-detail.png) |

### Seasonal Recap (`S`)

| Low-Fidelity Wireframe | Delivered Vue 3 + D3.js Dashboard |
| :---: | :---: |
| ![Wireframe — Page S](assets/wireframe-season.png) | ![Delivered Dashboard — Page S](assets/dashboard-season.png) |

---

## 2. Summary of Key Design & Engineering Trade-Offs

Every major deviation from the original specification was driven either by **data honesty** (what the telemetry can actually support) or **scaling to the full grid** (all 10 teams across 2018–2025):

| Initial Concept | Delivered Solution | Rationale |
| :--- | :--- | :--- |
| **Guided scrollytelling + free exploration** | Free exploration across any season, team, and circuit | Writing per-circuit narrated walkthroughs works against a compare-any-pairing tool. |
| **Driver-signature violin/histogram plots** | Per-corner entry / min / exit speed table (`CornerTable.vue`) | Delivers the same corner-by-corner comparison in a form immediately legible to non-technical motorsport fans. |
| **Shrunk-to-fit mobile fallback** | Desktop-first layout | Compressing aligned multi-channel traces onto a phone screen destroys the horizontal resolution needed to link time deltas to specific corners; a genuine mobile version requires a separate single-channel, sector-by-sector design. |
| **Purple sector-winner highlight** | Sector span tinted subtly with the sector winner's own driver color | Avoids introducing a third meaning-bearing hue outside the livery-lightness system (no extra legend entry to decode). |
| **FIA "Speed trap" map marker** | Telemetry-derived **"Highest speed"** marker | FastF1 exposes `SpeedST` values but not the physical `(X, Y)` coordinates of the FIA speed trap. Deriving peak speed from onboard telemetry also guarantees exact consistency when hovering the linked crosshair. |
| **Fixed two-hue color pair** (red/blue or blue/orange) | **Livery hue + fixed HSL lightness split (`0.42` / `0.74`)** | Hand-picking 10 non-clashing hue pairs across all teams fails; lightness separation solves every team automatically and survives color-vision deficiency. |
| **Fixed 2-driver season assumption** | **Per-round seat resolution + swap markers (`⇄`, `◆`)** | Real F1 rosters change mid-season; ignoring swaps silently corrupted charts with cross-team comparisons. |

---

## 3. Deep-Dive on Key Visual Encoding Decisions

### Accessible Livery-Derived Color System (`web/src/lib/colors.js`)
Supporting every constructor across 8 seasons broke the fixed two-color scheme used in early wireframes and EDA prototypes. Any static pair of hues eventually clashes with—or misrepresents—a team's livery.

Instead, both teammates' colors are computed programmatically from FastF1's official per-season team livery hex color:
- **Shared Hue (`H`)** encodes *"same car / same team"*.
- **Fixed Lightness (`L = 0.42` vs. `L = 0.74`)** encodes *"different driver"*.

Because driver separation relies on a **fixed luminance/lightness contrast** rather than hue contrast alone, the pairing remains legible under color-vision deficiency for every constructor by construction (with an explicit warm red-orange vs. silver override for post-2019 Haas monochrome liveries). Mid-season substitute drivers receive a hue-shifted mid-lightness tone (`L = 0.60`) so they read as part of the same garage without ever being confused for either contracted driver.

### Honest Encoding of Binary Brake Telemetry (`AlignedTraces.vue`)
Official F1 telemetry (and FastF1's `Brake` channel) reports braking as a **boolean on/off signal**, not hydraulic brake pressure—no signal processing can recover *how hard* a driver brakes, only *when* and *for how long*.

Smoothing or interpolating a binary signal into a continuous curve would imply measurement precision that does not exist. Instead, the bottom trace renders both drivers' brake inputs as **mirrored filled step-areas** above and below a shared baseline—making braking-point timing overlaps immediately comparable while visibly declaring the signal's binary nature. Interactive linked crosshairs recover exact point-by-point readouts on hover.

![Aligned telemetry traces showing sector tinting and mirrored binary brake step-areas](assets/dashboard-aligned-traces.png)

### Transparent Mid-Season Substitute Tracking (`SeasonAdvantage.vue`, `CumulativeChart.vue`)
When teams replace a driver mid-season (e.g., Alexander Albon replacing Pierre Gasly at Red Bull Racing from Round 13 in 2019), omitting those rounds silently creates unexplained gaps, while folding them into the original pairing's cumulative total corrupts the teammate comparison.

The delivered seasonal view keeps the contracted pair's cumulative advantage and head-to-head score mathematically pure while plotting substitute rounds as distinct **`◆` diamond markers** with hover tooltips naming the stand-in driver, **`⇄` badges** in the sidebar, and a separate stand-in summary in the Driver Stats panel:

![Red Bull 2019 seasonal view with Gasly/Albon substitute handling](assets/dashboard-swap-handling.png)

---

## 4. Engineering Retrospective & Lessons Learned

1. **Early contact with breadth beats armchair foresight:** The challenges anticipated upfront (confounds, small qualifying samples, non-expert legibility, payload size) all materialized roughly as expected. The issues that required the deepest architectural fixes—meter-level distance-integration drift (`54 ms` error), the silent cross-team comparison bug (`-6.887 s` VER vs. GAS), and mid-season roster volatility—were invisible in documentation or a single clean pairing. Pushing real, historically messy multi-season data through the pipeline early is the only reliable detector.
2. **Data honesty precedes visual encoding:** Every distinctive UI decision in the dashboard turned out to be downstream of a data-correctness constraint—the aligned traces work because sector anchoring reconciles with official timing; the mirrored brake panel reflects binary telemetry; the swap markers and wet-session badges exist because the alternative was charts that quietly misled the viewer.
3. **Interactive verification via linked views:** Pairing a spatial map (`TrackMap.vue`) with distance-aligned channel traces (`AlignedTraces.vue`) through a shared reactive `hoverDist` cursor lets non-engineers move effortlessly between *where* time was won and *what driver input* caused it.
