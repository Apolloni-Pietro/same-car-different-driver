<script setup>
import { computed } from 'vue'
import { store, seasonInfo, roundHasDetail, select, seasonRound, subInfo } from '../store.js'

// disambiguate repeated locations (e.g. 2021 held two rounds at Spielberg)
const rounds = computed(() => {
  const all = seasonInfo.value?.rounds ?? []
  const dupes = new Set(
    all.map(r => r.label).filter((l, i, a) => a.indexOf(l) !== i))
  return all.map(r =>
    ({ ...r, label: dupes.has(r.label) ? `${r.label} (R${r.round})` : r.label }))
})

// Determine if a round should be highlighted in the sidebar
function isHighlighted(r) {
  if (store.page === 'S') {
    return r.round <= store.round
  }
  return r.round === store.round
}

// A substitute-driver round for the selected team (per-team, from store.season).
function swap(r) {
  return subInfo(seasonRound(r.round))
}
</script>

<template>
  <nav class="side">
    <button v-for="r in rounds" :key="r.round"
            :class="{ on: isHighlighted(r), nodetail: !roundHasDetail(r) }"
            :title="r.event + (r.wet ? ' — wet session' : '')
                    + (swap(r) ? ` — ${swap(r).abbr} in for ${swap(r).replaced}` : '')
                    + (roundHasDetail(r) ? '' : ' (no telemetry detail)')"
            @click="select({ round: r.round })">
      {{ r.label }}
      <span v-if="swap(r)" class="swap"
            :aria-label="`${swap(r).abbr} substituting for ${swap(r).replaced}`">⇄</span>
      <span v-if="r.wet" class="wet" aria-label="wet session">☂</span>
    </button>
  </nav>
</template>

<style scoped>
.side {
  overflow-y: auto;
  background: var(--panel);
  border-right: 1px solid var(--border);
  padding: 8px 0;
  display: flex;
  flex-direction: column;
}
button {
  border: 0;
  background: none;
  color: var(--text);
  text-align: left;
  padding: 9px 16px;
  font-size: .95rem;
  cursor: pointer;
  border-left: 3px solid transparent;
}
button:hover { background: var(--panel-2); }
button.on {
  background: var(--panel-2);
  border-left-color: var(--accent);
  font-weight: 600;
}
/* rounds without telemetry detail still work on the S page; dim, don't hide */
button.nodetail { color: var(--text-dim); }
.wet { float: right; color: #74c0fc; }
.swap { float: right; margin-left: 6px; color: var(--accent); font-weight: 700; }
</style>
