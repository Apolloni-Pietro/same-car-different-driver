<script setup>
import { computed } from 'vue'
import { store } from '../store.js'
import CumulativeChart from '../components/CumulativeChart.vue'
import HeadToHeadChart from '../components/HeadToHeadChart.vue'
import SeasonAdvantage from '../components/SeasonAdvantage.vue'
import DriverStatsPanel from '../components/DriverStatsPanel.vue'

const season = computed(() => store.season)
</script>

<template>
  <template v-if="season">
    <div class="grid">
      <CumulativeChart class="panel main1" />
      <HeadToHeadChart class="panel main2" />
      <SeasonAdvantage class="panel side1" />
      <DriverStatsPanel class="panel side2" />
    </div>
  </template>
  <div v-else class="panel">
    <p class="hint">No season data for this team/season combination.</p>
  </div>
</template>

<style scoped>
.grid {
  display: grid;
  gap: 14px;
  grid-template-columns: minmax(0, 3fr) minmax(0, 1fr);
  grid-template-areas: 'main1 side1' 'main2 side2';
}
.main1 { grid-area: main1; }
.main2 { grid-area: main2; }
.side1 { grid-area: side1; }
.side2 { grid-area: side2; }
@media (max-width: 1100px) {
  .grid { grid-template-columns: 1fr; grid-template-areas: 'main1' 'main2' 'side1' 'side2'; }
}
</style>
