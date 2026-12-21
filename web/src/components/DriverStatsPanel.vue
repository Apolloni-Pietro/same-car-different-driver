<script setup>
// Plain-language season stats, computed client-side from the round data.
// Deliberately verbal, not visual: context for readers who want the story
// summarized (mirrors the wireframe's "Driver stats" panel).
import { computed } from 'vue'
import { store } from '../store.js'

const se = computed(() => store.season)

const stats = computed(() => {
  const rounds = se.value.rounds.filter(r => r.round <= store.round)
  const [a, b] = se.value.drivers.map(d => d.abbr)
  // the head-to-head is strictly between the two contracted drivers: a round
  // where a substitute drove is not an A-vs-B result, so it is excluded here.
  const comp = rounds.filter(r => r.gap_s != null && !r.swap)
  const swapRounds = rounds.filter(r => r.swap && r.gap_s != null)
  const dry = comp.filter(r => !r.wet)
  const wa = comp.filter(r => r.gap_s > 0).length
  const wb = comp.length - wa

  // longest consecutive-wins streak
  let best = { abbr: null, n: 0 }, cur = { abbr: null, n: 0 }
  for (const r of comp) {
    const winner = r.gap_s > 0 ? a : b
    cur = winner === cur.abbr ? { abbr: winner, n: cur.n + 1 } : { abbr: winner, n: 1 }
    if (cur.n > best.n) best = { ...cur }
  }

  const biggest = comp.length
    ? comp.reduce((p, q) => Math.abs(q.gap_s) > Math.abs(p.gap_s) ? q : p)
    : null
  const meanDry = dry.length ? dry.reduce((s, r) => s + r.gap_s, 0) / dry.length : null

  const out = []
  if (comp.length) {
    out.push(wa === wb
      ? `The qualifying head-to-head is tied ${wa}–${wb}.`
      : `${wa > wb ? a : b} leads the qualifying head-to-head ${Math.max(wa, wb)}–${Math.min(wa, wb)}.`)
    out.push(`${comp.length} of ${rounds.length} rounds have a valid comparison` +
      (rounds.length - comp.length ? ` (${rounds.length - comp.length} excluded: no valid lap for one driver or a substitute drove).` : '.'))
  }
  if (meanDry != null)
    out.push(`Average dry-session gap: ${Math.abs(meanDry).toFixed(3)}s in favor of ${meanDry >= 0 ? a : b}.`)
  if (best.n > 1)
    out.push(`Longest streak: ${best.abbr} won ${best.n} qualifying sessions in a row.`)
  if (biggest)
    out.push(`Biggest single gap: ${Math.abs(biggest.gap_s).toFixed(3)}s at ${biggest.label}` +
      (biggest.wet ? ' — a wet session, where gaps balloon.' : '.'))
  const wet = comp.filter(r => r.wet).length
  if (wet)
    out.push(`${wet} wet session${wet > 1 ? 's' : ''} in the sample — marked ○ in the charts and not directly comparable with dry gaps.`)
  const subs = (se.value.substitutes ?? [])
    .map(s => ({ ...s, seen: s.rounds.filter(rn => rn <= store.round) }))
    .filter(s => s.seen.length)
  if (subs.length)
    out.push('Substitute drivers (◆ in the charts, not scored): ' +
      subs.map(s => `${s.abbr} for ${s.replaced} — ${s.seen.length} round${s.seen.length > 1 ? 's' : ''}`).join('; ') + '.')
  return out
})
</script>

<template>
  <div>
    <h3>Driver stats</h3>
    <ul>
      <li v-for="(s, i) in stats" :key="i">{{ s }}</li>
    </ul>
  </div>
</template>

<style scoped>
ul { margin: 0; padding-left: 18px; font-size: .88rem; line-height: 1.55; }
li { margin-bottom: 8px; color: var(--text); }
</style>
