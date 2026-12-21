<script setup>
// Distance-aligned traces: cumulative time gap, speed and driver inputs on
// one shared distance axis, divided by sector with each sector's winner
// annotated. The delta comes from the sector-anchored alignment computed in
// the pipeline (its final value equals the official lap-time gap).
import { ref, computed, watch, watchEffect } from 'vue'
import * as d3 from 'd3'
import { store } from '../store.js'
import { colorByAbbr } from '../lib/colors.js'
import { useWidth, nearestIndex, fmtGap } from '../lib/chart.js'

const el = ref(null)
const width = useWidth(el, 640)

const M = { l: 52, r: 46, t: 36, gap: 8 }
const PANELS = [
  { key: 'delta', h: 150, label: 'gap Δt (s)' },
  { key: 'speed', h: 130, label: 'speed (km/h)' },
  { key: 'throttle', h: 64, label: 'throttle (%)' },
  { key: 'brake', h: 46, label: 'brake' },
]
const HEIGHT = M.t + PANELS.reduce((s, p) => s + p.h + M.gap, 0) + 24

const ev = computed(() => store.event)

let crosshair = null, xScale = null
let readoutDelta = null, readoutSpeed = null, readoutThrottle = null, readoutBrake = null

function renderHover() {
  if (!crosshair || !ev.value) return
  const e = ev.value
  const d = store.hoverDist
  if (d == null) { crosshair.style('display', 'none'); return }
  const i = nearestIndex(e.delta.s, d)

  const [a, b] = e.drivers.map(d => d.abbr)
  const idxA = nearestIndex(e.channels[a].dist, d)
  const idxB = nearestIndex(e.channels[b].dist, d)
  const speedA = Math.round(e.channels[a].speed[idxA])
  const speedB = Math.round(e.channels[b].speed[idxB])
  const throttleA = Math.round(e.channels[a].throttle[idxA])
  const throttleB = Math.round(e.channels[b].throttle[idxB])
  const brakeA = e.channels[a].brake[idxA] > 0
  const brakeB = e.channels[b].brake[idxB] > 0

  crosshair.style('display', null)
    .attr('transform', `translate(${xScale(e.delta.s[i])},0)`)

  const leftHalf = xScale(e.delta.s[i]) < width.value / 2
  const anchor = leftHalf ? 'start' : 'end'
  const textX = leftHalf ? 6 : -6

  readoutDelta.text(`${Math.round(e.delta.s[i])} m   Δ ${fmtGap(e.delta.dt[i])}`)
    .attr('text-anchor', anchor)
    .attr('x', textX)

  readoutSpeed.text(`${a} ${speedA}   ${b} ${speedB} km/h`)
    .attr('text-anchor', anchor)
    .attr('x', textX)

  readoutThrottle.text(`${a} ${throttleA}%   ${b} ${throttleB}%`)
    .attr('text-anchor', anchor)
    .attr('x', textX)

  const braking = []
  if (brakeA) braking.push(a)
  if (brakeB) braking.push(b)
  readoutBrake.text(braking.length ? `${braking.join(', ')} - Brake` : '')
    .attr('text-anchor', anchor)
    .attr('x', textX)
}

watchEffect(() => {
  if (!el.value || !ev.value) return
  const e = ev.value
  const w = width.value
  const [a, b] = e.drivers.map(d => d.abbr)
  const col = colorByAbbr(e.drivers, e.teamColor)
  const smax = e.delta.s.at(-1)

  const svg = d3.select(el.value).selectAll('svg').data([null]).join('svg')
    .attr('width', w).attr('height', HEIGHT)
  svg.selectAll('*').remove()

  const x = d3.scaleLinear([0, smax], [M.l, w - M.r])
  xScale = x

  // panel vertical layout
  let y0 = M.t
  const panelTop = {}
  for (const p of PANELS) { panelTop[p.key] = y0; y0 += p.h + M.gap }

  const sectorSpans = [[0, e.sectors.bounds_m[0]],
                       [e.sectors.bounds_m[0], e.sectors.bounds_m[1]],
                       [e.sectors.bounds_m[1], smax]]

  // sector tint (winner's shade) + dashed boundaries, across all panels
  const bg = svg.append('g')
  sectorSpans.forEach(([s0, s1], i) => {
    bg.append('rect')
      .attr('x', x(s0)).attr('width', x(s1) - x(s0))
      .attr('y', M.t).attr('height', HEIGHT - M.t - 24)
      .attr('fill', col[e.sectors.winners[i]]).attr('opacity', 0.05)
    bg.append('text')
      .attr('x', (x(s0) + x(s1)) / 2).attr('y', 14)
      .attr('text-anchor', 'middle').attr('font-size', 11.5)
      .attr('fill', col[e.sectors.winners[i]]).attr('font-weight', 600)
      .text(`S${i + 1} ${e.sectors.winners[i]} by ${Math.abs(e.sectors.gaps_s[i]).toFixed(3)}s`)
  })
  for (const bnd of e.sectors.bounds_m) {
    bg.append('line')
      .attr('x1', x(bnd)).attr('x2', x(bnd))
      .attr('y1', M.t).attr('y2', HEIGHT - 24)
      .attr('stroke', 'var(--border)').attr('stroke-dasharray', '4 4')
  }

  const panel = key => svg.append('g')
    .attr('transform', `translate(0, ${panelTop[key]})`)

  const yLabel = (g, p) => g.append('text')
    .attr('transform', `translate(14, ${p.h / 2}) rotate(-90)`)
    .attr('text-anchor', 'middle').attr('font-size', 10.5)
    .attr('fill', 'var(--text-dim)').text(p.label)

  // ---- delta panel: dt = t_B - t_A; above 0 = A ahead ----
  {
    const p = PANELS[0], g = panel('delta')
    const ext = d3.max(e.delta.dt, v => Math.abs(v)) * 1.15 || 0.1
    const y = d3.scaleLinear([-ext, ext], [p.h, 0])
    const area = d3.area().x((v, i) => x(e.delta.s[i])).y0(y(0))
    g.append('path').datum(e.delta.dt.map(v => Math.max(v, 0)))
      .attr('d', area.y1(v => y(v))).attr('fill', col[a]).attr('opacity', .3)
    g.append('path').datum(e.delta.dt.map(v => Math.min(v, 0)))
      .attr('d', area.y1(v => y(v))).attr('fill', col[b]).attr('opacity', .3)
    g.append('line').attr('x1', M.l).attr('x2', w - M.r)
      .attr('y1', y(0)).attr('y2', y(0)).attr('stroke', 'var(--text-dim)')
    g.append('path')
      .datum(e.delta.dt)
      .attr('d', d3.line().x((v, i) => x(e.delta.s[i])).y(v => y(v)))
      .attr('fill', 'none').attr('stroke', 'var(--accent)').attr('stroke-width', 1.8)
    g.append('g').attr('transform', `translate(${M.l},0)`)
      .call(d3.axisLeft(y).ticks(4))
    g.append('text').attr('x', M.l + 6).attr('y', 12).attr('font-size', 11)
      .attr('fill', col[a]).text(`${a} ahead`)
    g.append('text').attr('x', M.l + 6).attr('y', p.h - 5).attr('font-size', 11)
      .attr('fill', col[b]).text(`${b} ahead`)
    // final value = official gap, direct label at the line end
    g.append('text').attr('x', x(smax) + 5).attr('y', y(e.delta.dt.at(-1)) + 4)
      .attr('font-size', 11).attr('fill', 'var(--accent)')
      .text(fmtGap(e.gap_s))
  }

  // ---- speed / throttle: one 2px line per driver, direct-labeled ----
  for (const key of ['speed', 'throttle']) {
    const p = PANELS.find(q => q.key === key), g = panel(key)
    const dom = key === 'speed'
      ? [d3.min([a, b], d => d3.min(e.channels[d].speed)) - 10,
         d3.max([a, b], d => d3.max(e.channels[d].speed)) + 10]
      : [0, 100]
    const y = d3.scaleLinear(dom, [p.h, 0])
    for (const abbr of [a, b]) {
      const ch = e.channels[abbr]
      g.append('path')
        .datum(ch[key].map((v, i) => [ch.dist[i], v]))
        .attr('d', d3.line().x(v => x(v[0])).y(v => y(v[1])))
        .attr('fill', 'none').attr('stroke', col[abbr]).attr('stroke-width', 1.6)
        .attr('opacity', abbr === b ? .95 : 1)
    }
    g.append('g').attr('transform', `translate(${M.l},0)`)
      .call(d3.axisLeft(y).ticks(key === 'speed' ? 4 : 2))
    yLabel(g, p)
    if (key === 'speed')
      for (const [i, abbr] of [a, b].entries())
        g.append('text').attr('x', w - M.r + 5).attr('y', 12 + i * 14)
          .attr('font-size', 11).attr('fill', col[abbr]).text(abbr)
  }

  // ---- brake: filled steps, A up / B down (boolean channel) ----
  {
    const p = PANELS[3], g = panel('brake')
    const y = d3.scaleLinear([-1, 1], [p.h, 0])
    for (const [abbr, sign] of [[a, 1], [b, -1]]) {
      const ch = e.channels[abbr]
      g.append('path')
        .datum(ch.brake.map((v, i) => [ch.dist[i], v * sign]))
        .attr('d', d3.area().x(v => x(v[0])).y0(y(0)).y1(v => y(v[1]))
          .curve(d3.curveStepAfter))
        .attr('fill', col[abbr]).attr('opacity', .6)
    }
    yLabel(g, p)
    g.append('text').attr('x', w - M.r + 5).attr('y', y(0.6) + 4).attr('font-size', 11)
      .attr('text-anchor', 'start').attr('fill', col[a]).text(a)
    g.append('text').attr('x', w - M.r + 5).attr('y', y(-0.6) + 4).attr('font-size', 11)
      .attr('text-anchor', 'start').attr('fill', col[b]).text(b)
  }

  // shared x axis at the bottom
  svg.append('g').attr('transform', `translate(0, ${HEIGHT - 24})`)
    .call(d3.axisBottom(x).ticks(8).tickFormat(v => `${v} m`))

  // crosshair spanning all panels, linked with the track map
  crosshair = svg.append('g').style('display', 'none')
  crosshair.append('line')
    .attr('y1', M.t).attr('y2', HEIGHT - 24)
    .attr('stroke', '#fff').attr('stroke-width', 1).attr('opacity', .8)
  readoutDelta = crosshair.append('text')
    .attr('y', panelTop['delta'] - 6).attr('font-size', 11).attr('fill', '#fff')
  readoutSpeed = crosshair.append('text')
    .attr('y', panelTop['speed'] - 6).attr('font-size', 11).attr('fill', '#fff')
  readoutThrottle = crosshair.append('text')
    .attr('y', panelTop['throttle'] - 6).attr('font-size', 11).attr('fill', '#fff')
  readoutBrake = crosshair.append('text')
    .attr('y', panelTop['brake'] - 6).attr('font-size', 11).attr('fill', '#fff')
  renderHover()

  svg.on('mousemove', evt => {
    const [mx] = d3.pointer(evt)
    const dist = x.invert(mx)
    store.hoverDist = (dist >= 0 && dist <= smax) ? dist : null
  }).on('mouseleave', () => { store.hoverDist = null })
})

watch(() => store.hoverDist, renderHover)
</script>

<template>
  <div>
    <Transition name="stat-fade" mode="out-in">
      <div :key="`${store.year}-${store.round}`">
        <h3>Aligned traces — time gap, speed &amp; inputs vs distance</h3>
        <div ref="el" />
        <p class="hint">Both best laps resampled at the same track position;
          the gap trace ends exactly at the official lap-time gap.</p>
      </div>
    </Transition>
  </div>
</template>
