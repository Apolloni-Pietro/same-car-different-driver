<script setup>
// Shared circuit-stats strip closing both pages: event context that frames the
// comparison. The lap record is not exposed by FastF1 (see docs/methodology.md)
// and is deliberately omitted rather than sourced by hand. Circuit length is
// integrated from telemetry, hence "≈" (it undershoots official lengths by 0.6-2.2%).
import { computed } from 'vue'
import { store, circuitStats, teamInfo } from '../store.js'
import { colorByAbbr } from '../lib/colors.js'
import { fmtLap } from '../lib/chart.js'

const cs = circuitStats
const drivers = computed(() =>
  store.event?.drivers ?? store.season?.drivers ?? teamInfo.value?.drivers ?? [])
const col = computed(() => {
  const teamColor = store.event?.teamColor ?? store.season?.teamColor
  return drivers.value.length === 2 ? colorByAbbr(drivers.value, teamColor) : {}
})

// Pole time/driver is the one stat tied to the human-factor comparison, so
// it gets colored like the tracked drivers when it's one of the current pair
// (on the S page it may be a third driver from a different team -- left
// neutral in that case).
const poleColor = computed(() => {
  const d = cs.value?.pole?.driver
  return d && col.value[d] ? col.value[d] : null
})

// Headline: the facts that vary meaningfully per round and frame the
// comparison (date, pole). Secondary: static circuit/session trivia.
const headlineItems = computed(() => {
  if (!cs.value) return []
  const c = cs.value
  const out = [['date', c.date]]
  if (c.pole) out.push(['pole', `${c.pole.driver} ${fmtLap(c.pole.time_s)}`])
  return out
})

const secondaryItems = computed(() => {
  if (!cs.value) return []
  const c = cs.value
  const out = []
  if (c.length_m) out.push(['length', `≈ ${(c.length_m / 1000).toFixed(3)} km`])
  if (c.corners_n) out.push(['corners', c.corners_n])
  if (c.air_temp_C) out.push(['air', `${c.air_temp_C[0]}–${c.air_temp_C[1]} °C`])
  if (c.track_temp_C) out.push(['track', `${c.track_temp_C[0]}–${c.track_temp_C[1]} °C`])
  if (c.red_flags) out.push(['red flags', c.red_flags])
  out.push(['conditions', c.wet ? 'Wet ☂' : 'Dry'])
  return out
})
</script>

<template>
  <footer class="panel strip" v-if="cs">
    <Transition name="stat-fade" mode="out-in">
      <div class="strip-content" :key="`${store.year}-${store.round}`">
        <strong class="event">{{ cs.event }}</strong>
        <dl class="headline">
          <div v-for="[k, v] in headlineItems" :key="k">
            <dt>{{ k }}</dt>
            <dd :style="k === 'pole' && poleColor ? { color: poleColor } : {}">{{ v }}</dd>
          </div>
        </dl>
        <dl class="secondary">
          <div v-for="[k, v] in secondaryItems" :key="k">
            <dt>{{ k }}</dt>
            <dd>{{ v }}</dd>
          </div>
        </dl>
      </div>
    </Transition>
    <span class="legend" v-if="drivers.length === 2">
      <span v-for="d in drivers" :key="d.abbr">
        <span class="dot" :style="{ background: col[d.abbr] }" />{{ d.name }}
      </span>
    </span>
  </footer>
</template>

<style scoped>
.strip {
  display: flex;
  align-items: center;
  gap: 22px;
  flex-wrap: wrap;
  font-size: .85rem;
}
.strip-content {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 22px;
  flex-wrap: wrap;
  flex: 1;
}
.event { font-size: .95rem; }
.headline, .secondary { display: flex; gap: 18px; margin: 0; flex-wrap: wrap; }
.headline div, .secondary div { display: flex; flex-direction: column; align-items: center; text-align: center; }
.headline dd { font-weight: 700; font-size: .95rem; }
.secondary { opacity: .82; }
.secondary dd { font-weight: 600; }
dt { color: var(--text-dim); font-size: .72rem; text-transform: uppercase; letter-spacing: .05em; }
dd { margin: 0; }

.stat-fade-enter-active,
.stat-fade-leave-active { transition: opacity .18s ease; }
.stat-fade-enter-from,
.stat-fade-leave-to { opacity: 0; }
</style>
