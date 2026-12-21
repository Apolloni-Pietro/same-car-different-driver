<script setup>
// Session lap-time evolution: every valid lap of both drivers across
// Q1/Q2/Q3. Gaps are only meaningful within one segment -- both drivers face
// the same track state there -- so the segments are visually separated.
import { ref, computed, watchEffect } from 'vue'
import * as d3 from 'd3'
import { store } from '../store.js'
import { colorByAbbr } from '../lib/colors.js'
import { useWidth, fmtLap } from '../lib/chart.js'

const el = ref(null)
const width = useWidth(el, 420)
const HEIGHT = 190
const M = { l: 58, r: 12, t: 22, b: 30 }

const ev = computed(() => store.event)
const tip = ref(null)

watchEffect(() => {
  if (!el.value || !ev.value) return
  const e = ev.value
  const w = width.value
  const [a, b] = e.drivers.map(d => d.abbr)
  const col = colorByAbbr(e.drivers, e.teamColor)

  // flatten to points; keep segment id to break lines between segments
  const pts = []
  for (const seg of e.evolution)
    for (const abbr of [a, b])
      seg.laps[abbr].t_min.forEach((t, i) =>
        pts.push({ q: seg.q, abbr, t, lap: seg.laps[abbr].lap_s[i] }))

  const svg = d3.select(el.value).selectAll('svg').data([null]).join('svg')
    .attr('width', w).attr('height', HEIGHT)
  svg.selectAll('*').remove()
  if (!pts.length) return

  const x = d3.scaleLinear(d3.extent(pts, p => p.t), [M.l, w - M.r]).nice()
  const y = d3.scaleLinear(d3.extent(pts, p => p.lap), [HEIGHT - M.b, M.t]).nice()

  // Q segment spans
  for (const seg of e.evolution) {
    const ts = [a, b].flatMap(d => seg.laps[d].t_min)
    if (!ts.length) continue
    const [t0, t1] = d3.extent(ts)
    svg.append('rect')
      .attr('x', x(t0) - 8).attr('width', x(t1) - x(t0) + 16)
      .attr('y', M.t - 6).attr('height', HEIGHT - M.t - M.b + 6)
      .attr('fill', 'var(--panel-2)').attr('opacity', seg.q % 2 ? .55 : .9)
    svg.append('text')
      .attr('x', (x(t0) + x(t1)) / 2).attr('y', M.t - 10)
      .attr('text-anchor', 'middle').attr('font-size', 11)
      .attr('fill', 'var(--text-dim)').attr('font-weight', 600)
      .text(`Q${seg.q}`)
  }

  const line = d3.line().x(p => x(p.t)).y(p => y(p.lap))
  for (const abbr of [a, b])
    for (const q of [1, 2, 3]) {
      const run = pts.filter(p => p.abbr === abbr && p.q === q)
        .sort((p, q2) => p.t - q2.t)
      if (run.length > 1)
        svg.append('path').datum(run).attr('d', line)
          .attr('fill', 'none').attr('stroke', col[abbr]).attr('stroke-width', 1.6)
    }

  svg.append('g').selectAll('circle').data(pts).join('circle')
    .attr('cx', p => x(p.t)).attr('cy', p => y(p.lap)).attr('r', 4)
    .attr('fill', p => col[p.abbr])
    .attr('stroke', 'var(--panel)').attr('stroke-width', 1.5)
    .on('mouseenter', (evt, p) => {
      tip.value.textContent = `${p.abbr} — ${fmtLap(p.lap)} (Q${p.q})`
    })
    .on('mouseleave', () => { tip.value.textContent = ' ' })

  svg.append('g').attr('transform', `translate(${M.l},0)`)
    .call(d3.axisLeft(y).ticks(4).tickFormat(fmtLap))
  svg.append('g').attr('transform', `translate(0, ${HEIGHT - M.b})`)
    .call(d3.axisBottom(x).ticks(6).tickFormat(v => `${v}′`))

  // legend (2 series)
  const lg = svg.append('g').attr('transform', `translate(${w - 70}, ${M.t})`)
  for (const [i, abbr] of [a, b].entries()) {
    lg.append('circle').attr('cx', 0).attr('cy', i * 15).attr('r', 4)
      .attr('fill', col[abbr])
    lg.append('text').attr('x', 8).attr('y', i * 15 + 4).attr('font-size', 11)
      .text(abbr)
  }
})
</script>

<template>
  <div>
    <Transition name="stat-fade" mode="out-in">
      <div :key="`${store.year}-${store.round}`">
        <h3>Lap-time evolution across the session</h3>
        <div ref="el" />
        <p class="hint" ref="tip">&nbsp;</p>
      </div>
    </Transition>
  </div>
</template>
