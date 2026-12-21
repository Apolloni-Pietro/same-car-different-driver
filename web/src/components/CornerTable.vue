<script setup>
// Corner-speed table: entry / minimum / exit speed for every official
// corner, faster driver highlighted. Hovering a row moves the linked marker
// on the track map and traces (same hover channel as everything else).
// Ties are shown without a highlight: the speed channel is quantised to
// 1 km/h, so a tie is below the data's precision floor.
import { computed } from "vue";
import { store } from "../store.js";
import { colorByAbbr } from "../lib/colors.js";

const ev = computed(() => store.event);
const pair = computed(() => ev.value.drivers.map((d) => d.abbr));
const col = computed(() => colorByAbbr(ev.value.drivers, ev.value.teamColor));

function style(row, metric, abbr) {
  const [a, b] = pair.value;
  const va = row[metric][a],
    vb = row[metric][b];
  if (va === vb) return {};
  const winner = va > vb ? a : b; // higher speed = faster through the corner
  return abbr === winner
    ? { color: col.value[winner], fontWeight: 700 }
    : { color: "var(--text-dim)" };
}
</script>

<template>
  <div>
    <Transition name="stat-fade" mode="out-in">
      <div :key="`${store.year}-${store.round}`" style="width: 100%;">
        <h3>Corner speeds (km/h)</h3>
        <div class="scroll" v-if="ev.cornerSpeeds.length">
          <table>
            <thead>
              <tr>
                <th rowspan="2">T</th>
                <th colspan="2">entry (km/h)</th>
                <th colspan="2">min (km/h)</th>
                <th colspan="2">exit (km/h)</th>
              </tr>
              <tr>
                <template v-for="i in 3" :key="i">
                  <th v-for="d in pair" :key="d" :style="{ color: col[d] }">
                    {{ d }}
                  </th>
                </template>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in ev.cornerSpeeds"
                :key="row.corner"
                @mouseenter="store.hoverDist = row.dist"
                @mouseleave="store.hoverDist = null"
              >
                <td class="corner">{{ row.corner }}</td>
                <template v-for="metric in ['entry', 'vmin', 'exit']" :key="metric">
                  <td v-for="d in pair" :key="d" :style="style(row, metric, d)">
                    {{ row[metric][d].toFixed(0) }}
                  </td>
                </template>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="hint">No corner metadata available for this circuit.</p>
        <p class="hint">
          Bold/Colored = faster driver; hover a row to locate the corner on the map.
        </p>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.scroll {
  max-height: 320px;
  overflow-y: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.82rem;
}
thead {
  position: sticky;
  top: 0;
  z-index: 10;
}
th,
td {
  padding: 3px 6px;
}
td {
  text-align: center;
}
th {
  text-align: center;
  color: var(--text-dim);
  font-weight: 600;
  background: var(--panel);
}
td.corner {
  text-align: center;
  color: var(--text-dim);
}
tbody tr:hover {
  background: var(--panel-2);
  cursor: default;
}

/* Better separate entry, mid and exit columns */
thead tr:first-child th:nth-child(3),
thead tr:first-child th:nth-child(4),
thead tr:nth-child(2) th:nth-child(3),
thead tr:nth-child(2) th:nth-child(5),
tbody td:nth-child(4),
tbody td:nth-child(6) {
  border-left: 1px solid var(--border);
}
</style>
