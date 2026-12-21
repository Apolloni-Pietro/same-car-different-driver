<script setup>
// Season-advantage illustration (wireframe: "real drawings of the two
// cars"): the driver who is ahead on cumulative gap has his car drawn
// ahead; below, one car per qualifying win tallies the head-to-head. The
// tally is strictly between the two contracted drivers -- substitute rounds
// are excluded from it and instead reported on their own rows, so a stand-in
// driver's results are shown honestly rather than mixed into a team-mate's total.
import { computed } from "vue";
import { store } from "../store.js";
import { driverColors, seasonColorMap } from "../lib/colors.js";
import CarIcon from "./CarIcon.vue";

const se = computed(() => store.season);
const cols = computed(() => driverColors(se.value.teamColor));
const cmap = computed(() =>
  seasonColorMap(
    se.value.teamColor,
    se.value.drivers,
    se.value.substitutes ?? [],
  ),
);

const summary = computed(() => {
  let cum = 0,
    wa = 0,
    wb = 0;
  for (const r of se.value.rounds) {
    if (r.round > store.round) continue;
    if (!r.swap && r.gap_s != null) {
      cum += r.gap_s;
      r.gap_s > 0 ? wa++ : wb++;
    }
  }
  return { cum, wa, wb };
});
const leaderIdx = computed(() => (summary.value.cum >= 0 ? 0 : 1));
const spacingPx = computed(() => {
  const scale = 15; // 15px per second of cumulative gap
  const maxOffset = 120; // prevent overflow beyond the panel
  return Math.min(maxOffset, Math.abs(summary.value.cum) * scale);
});

// Each substitute's own qualifying record over the rounds they actually drove
// (up to the scrub position), against the team-mate in the other seat.
const subStats = computed(() => {
  const [a, b] = se.value.drivers.map((d) => d.abbr);
  return (se.value.substitutes ?? [])
    .map((s) => {
      let wins = 0,
        races = 0;
      for (const r of se.value.rounds) {
        if (r.round > store.round || !r.swap || r.gap_s == null) continue;
        const here = s.seat === "A" ? r.a_abbr === s.abbr : r.b_abbr === s.abbr;
        if (!here) continue;
        races++;
        if (s.seat === "A" ? r.gap_s > 0 : r.gap_s < 0) wins++;
      }
      return {
        ...s,
        wins,
        races,
        losses: races - wins,
        opp: s.seat === "A" ? b : a,
      };
    })
    .filter((s) => s.races > 0);
});
</script>

<template>
  <div>
    <h3>Season advantage</h3>
    <div class="race">
      <div
        v-for="(d, i) in se.drivers"
        :key="d.abbr"
        class="lane"
        :style="{ paddingLeft: (i === leaderIdx ? 0 : spacingPx) + 'px' }"
      >
        <CarIcon :color="cols[i]" :size="86" />
        <span class="abbr" :style="{ color: cols[i] }">{{ d.abbr }}</span>
      </div>
      <p class="hint">
        {{ se.drivers[leaderIdx].abbr }} ahead by
        {{ Math.abs(summary.cum).toFixed(2) }}s cumulative
      </p>
    </div>

    <h3>Season wins</h3>
    <div class="wins-grid">
      <template v-for="(d, i) in se.drivers" :key="d.abbr">
        <span class="abbr" :style="{ color: cols[i] }">{{ d.abbr }}</span>
        <div class="cars">
          <CarIcon
            v-for="n in i === 0 ? summary.wa : summary.wb"
            :key="n"
            :color="cols[i]"
            :size="34"
          />
          <span v-if="(i === 0 ? summary.wa : summary.wb) === 0" class="hint"
            >—</span
          >
        </div>
      </template>
      <template v-for="s in subStats" :key="s.abbr">
        <div class="sub-abbr-container">
          <span class="abbr sub" :style="{ color: cmap[s.abbr] }">{{ s.abbr }}</span>
          <span class="diamond" :style="{ color: cmap[s.abbr] }">◆</span>
        </div>
        <div class="cars">
          <CarIcon
            v-for="n in s.wins"
            :key="n"
            :color="cmap[s.abbr]"
            :size="34"
          />
          <span v-if="s.wins === 0" class="hint">—</span>
        </div>
      </template>
    </div>
    <p class="hint">
      {{
        summary.wa === summary.wb
          ? "Tied"
          : (summary.wa > summary.wb
              ? se.drivers[0].abbr
              : se.drivers[1].abbr) + " winning"
      }}
      {{ Math.max(summary.wa, summary.wb) }}–{{
        Math.min(summary.wa, summary.wb)
      }}
      <span class="dim">(contracted drivers)</span>
    </p>
    <p v-for="s in subStats" :key="s.abbr" class="hint sub-note">
      <span :style="{ color: cmap[s.abbr] }">{{ s.abbr }}</span>
      substituted for {{ s.replaced }} ({{ s.races }} round{{
        s.races > 1 ? "s" : ""
      }}): {{ s.wins }}–{{ s.losses }} vs {{ s.opp }}
    </p>
  </div>
</template>

<style scoped>
.race {
  margin-bottom: 12px;
}
.lane {
  display: flex;
  align-items: center;
  gap: 8px;
  transition: padding-left 0.4s;
}
.abbr {
  font-weight: 700;
  font-size: 0.85rem;
}
.abbr.sub {
  font-size: 0.8rem;
}
.sub-abbr-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  line-height: 1;
}
.diamond {
  font-size: 0.65rem;
  margin-top: 1px;
}
.wins-grid {
  display: grid;
  grid-template-columns: min-content 1fr;
  row-gap: 8px;
  column-gap: 8px;
  align-items: center;
  margin: 4px 0;
}
.wins-grid .cars {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
  align-items: center;
}
.sub-note {
  margin-top: 2px;
}
.dim {
  color: var(--text-dim);
}
</style>
