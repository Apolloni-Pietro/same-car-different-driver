<script setup>
import { computed } from "vue";
import { store } from "../store.js";
import { colorByAbbr } from "../lib/colors.js";
import { fmtLap, fmtGap } from "../lib/chart.js";
import TrackMap from "../components/TrackMap.vue";
import AlignedTraces from "../components/AlignedTraces.vue";
import SectorBarChart from "../components/SectorBarChart.vue";
import EvolutionChart from "../components/EvolutionChart.vue";
import CornerTable from "../components/CornerTable.vue";

const ev = computed(() => store.event);
const col = computed(() => colorByAbbr(ev.value.drivers, ev.value.teamColor));
</script>

<template>
  <div v-if="ev" class="detail-layout">
    <!-- headline: who took what from this session -->
    <div class="panel head">
      <Transition name="stat-fade" mode="out-in">
        <div
          :key="`${store.year}-${store.round}`"
          style="
            display: flex;
            gap: 16px;
            align-items: baseline;
            flex-wrap: wrap;
            width: 100%;
          "
        >
          <strong>{{ ev.event }} {{ ev.season }} — Qualifying</strong>
          <span v-if="ev.wet" class="wet">☂ wet session</span>
          <span class="legend">
            <span v-for="d in ev.drivers" :key="d.abbr">
              <span class="dot" :style="{ background: col[d.abbr] }" />
              {{ d.name }} <b>{{ fmtLap(d.laptime_s) }}</b>
            </span>
            <span class="hint">
              gap {{ fmtGap(ev.gap_s) }} ({{
                ev.gap_s >= 0 ? ev.drivers[0].abbr : ev.drivers[1].abbr
              }}
              faster)
            </span>
          </span>
        </div>
      </Transition>
    </div>

    <div class="row top">
      <TrackMap class="panel" />
      <AlignedTraces class="panel" />
    </div>
    <div class="row bottom">
      <SectorBarChart class="panel" />
      <EvolutionChart class="panel" />
      <CornerTable class="panel" />
    </div>
  </div>

  <div v-else class="panel">
    <p class="hint">
      No telemetry detail available for this round in the local dataset
      (telemetry is unavailable for some rounds). Season-level comparisons still
      include it — press <b>S</b> in the header, or pick a highlighted round in
      the sidebar.
    </p>
  </div>
</template>

<style scoped>
.detail-layout {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.head {
  display: flex;
  gap: 16px;
  align-items: baseline;
  flex-wrap: wrap;
}
.head .legend {
  gap: 14px;
  font-size: 0.9rem;
}
.wet {
  color: #74c0fc;
}
.row {
  display: grid;
  gap: 14px;
}
.top {
  grid-template-columns: minmax(0, 5fr) minmax(0, 6fr);
}
.bottom {
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.5fr) minmax(0, 1.2fr);
}
@media (max-width: 1100px) {
  .top,
  .bottom {
    grid-template-columns: 1fr;
  }
}
</style>
