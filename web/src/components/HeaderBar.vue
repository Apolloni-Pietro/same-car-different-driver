<script setup>
import { computed } from 'vue'
import { store, seasonInfo, select } from '../store.js'

const years = computed(() => store.index.seasons.map(s => s.year))
const teams = computed(() => seasonInfo.value?.teams ?? [])
</script>

<template>
  <header class="bar">
    <h1>Same car, different driver <span>— comparing F1 teammates</span></h1>

    <!-- R/S switch: R = single-GP detail (race weekend), S = seasonal recap -->
    <div class="rs" role="tablist" aria-label="page switch">
      <button role="tab" :aria-selected="store.page === 'R'"
              :class="{ on: store.page === 'R' }" title="Single Grand Prix detail"
              @click="select({ page: 'R' })">R</button>
      <button role="tab" :aria-selected="store.page === 'S'"
              :class="{ on: store.page === 'S' }" title="Seasonal recap"
              @click="select({ page: 'S' })">S</button>
    </div>

    <select :value="store.teamSlug" aria-label="team"
            @change="select({ teamSlug: $event.target.value })">
      <option v-for="t in teams" :key="t.slug" :value="t.slug">{{ t.name }}</option>
    </select>

    <select :value="store.year" aria-label="season"
            @change="select({ year: Number($event.target.value) })">
      <option v-for="y in years" :key="y" :value="y">{{ y }}</option>
    </select>
  </header>
</template>

<style scoped>
.bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 14px;
  background: var(--panel);
  border-bottom: 1px solid var(--border);
}
h1 {
  flex: 1;
  margin: 0;
  font-size: 1.05rem;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
h1 span { color: var(--text-dim); font-weight: 400; }
.rs {
  display: flex;
  border: 1px solid var(--border);
  border-radius: 999px;
  overflow: hidden;
}
.rs button {
  width: 38px; height: 34px;
  border: 0;
  background: var(--panel-2);
  color: var(--text-dim);
  font-weight: 700;
  font-size: 1rem;
  cursor: pointer;
}
.rs button.on { background: var(--accent); color: var(--bg); }
</style>
