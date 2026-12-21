<script setup>
// Qualifying head-to-head: running score (A wins minus B wins) round by
// round -- the second of the matched pair of season charts (same axes and
// reading direction as the cumulative-advantage chart above it). The score
// counts only the two contracted drivers; a substitute round does not add a
// point (it isn't an A-vs-B result) but is drawn as a ◆ so the swap is
// visible, with a tooltip naming who drove.
import { ref, computed, watchEffect } from 'vue'
import * as d3 from 'd3'
import { store, select, subInfo } from '../store.js'
import { driverColors, seasonColorMap } from '../lib/colors.js'
import { useWidth } from '../lib/chart.js'

const el = ref(null)
const width = useWidth(el, 800)
const HEIGHT = 310
const M = { l: 52, r: 14, t: 18, b: 92 }

const season = computed(() => store.season)

watchEffect(() => {
  if (!el.value || !season.value) return
  const se = season.value
  const w = width.value
  const [a, b] = se.drivers.map(d => d.abbr)
  const [ca, cb] = driverColors(se.teamColor)
  const cmap = seasonColorMap(se.teamColor, se.drivers, se.substitutes || [])
  const counts = r => !r.swap && r.gap_s != null   // A-vs-B results only

  // Stable y-scale over the whole season's counted rounds
  let waAll = 0, wbAll = 0
  const extVals = se.rounds.map(r => {
    if (counts(r)) r.gap_s > 0 ? waAll++ : wbAll++
    return waAll - wbAll
  })
  const ext = Math.max(d3.max(extVals, Math.abs) || 0, 2) + 1
  const y = d3.scaleLinear([-ext, ext], [HEIGHT - M.b, M.t])

  let wa = 0, wb = 0
  const rows = se.rounds.map(r => {
    const revealed = r.round <= store.round
    if (revealed && counts(r)) r.gap_s > 0 ? wa++ : wb++
    return { ...r, score: wa - wb, revealed }
  })
  const pts = rows.filter(r => r.revealed && counts(r))
  const swaps = rows.filter(r => r.revealed && r.swap && r.gap_s != null)

  const x = d3.scalePoint(rows.map(r => r.round), [M.l, w - M.r]).padding(0.4)

  const svg = d3.select(el.value).selectAll('svg').data([null]).join('svg')
    .attr('width', w).attr('height', HEIGHT)

  // Initialize/bind persistent chart elements to support transitions
  const zeroLine = svg.selectAll('.zero-line').data([null]).join('line').attr('class', 'zero-line')
  const linePath = svg.selectAll('.line-path').data([null]).join('path').attr('class', 'line-path')
  const yAxisG = svg.selectAll('.y-axis').data([null]).join('g').attr('class', 'y-axis')
  const xAxisG = svg.selectAll('.x-axis').data([null]).join('g').attr('class', 'x-axis')
  const leadAText = svg.selectAll('.lead-a-text').data([null]).join('text').attr('class', 'lead-a-text')
  const leadBText = svg.selectAll('.lead-b-text').data([null]).join('text').attr('class', 'lead-b-text')
  const tip = svg.selectAll('.tip-text').data([null]).join('text').attr('class', 'tip-text')

  if (!pts.length && !swaps.length) return

  zeroLine.attr('x1', M.l).attr('x2', w - M.r)
    .attr('y1', y(0)).attr('y2', y(0)).attr('stroke', 'var(--text-dim)')

  linePath.datum(pts)
    .transition().duration(400)
    .attr('d', d3.line().x(p => x(p.round)).y(p => y(p.score)).curve(d3.curveStepAfter))
    .attr('fill', 'none').attr('stroke', 'var(--accent)').attr('stroke-width', 2)

  tip.attr('font-size', 11).attr('fill', 'var(--text)')

  const placeTip = (px, text, ty) => {
    let anchor = 'middle', offset = 0
    if (px < 100) { anchor = 'start'; offset = 6 }
    else if (w - px < 100) { anchor = 'end'; offset = -6 }
    tip.text(text).attr('x', px + offset).attr('y', ty - 14)
      .attr('text-anchor', anchor).style('display', null)
  }

  svg.selectAll('.marker-circle').data(pts, p => p.round)
    .join(
      enter => enter.append('circle')
        .attr('class', 'marker-circle')
        .attr('cx', p => x(p.round))
        .attr('cy', p => y(p.score))
        .attr('r', 0)
        .style('opacity', 0)
        .style('cursor', 'pointer'),
      update => update,
      exit => exit.transition().duration(200).attr('r', 0).style('opacity', 0).remove()
    )
    .on('mouseenter', (evt, p) => placeTip(x(p.round),
      `${p.label}: ${p.gap_s > 0 ? a : b} wins` + (p.wet ? ' (wet)' : ''), y(p.score)))
    .on('mouseleave', () => tip.style('display', 'none'))
    .on('click', (evt, p) => select({ round: p.round, page: 'R' }))
    .transition().duration(400)
    .attr('cx', p => x(p.round))
    .attr('cy', p => y(p.score))
    .attr('r', p => p.wet ? 5 : 4)
    .style('opacity', 1)
    .attr('fill', p => p.wet ? 'var(--bg)' : 'var(--accent)')
    .attr('stroke', 'var(--accent)').attr('stroke-width', p => p.wet ? 2 : 0)

  // substitute rounds: ◆ at the current score level, not counted in the tally
  const diamond = d3.symbol(d3.symbolDiamond, 90)
  svg.selectAll('.marker-swap').data(swaps, p => p.round)
    .join(
      enter => enter.append('path')
        .attr('class', 'marker-swap')
        .attr('d', diamond)
        .attr('transform', p => `translate(${x(p.round)},${y(p.score)})`)
        .style('opacity', 0)
        .style('cursor', 'pointer'),
      update => update,
      exit => exit.transition().duration(200).style('opacity', 0).remove()
    )
    .on('mouseenter', (evt, p) => {
      const s = subInfo(p)
      const faster = p.gap_s > 0 ? p.a_abbr : p.b_abbr
      placeTip(x(p.round),
        `${p.label}: ${s.abbr} in for ${s.replaced} — ${faster} quicker (not counted)`,
        y(p.score))
    })
    .on('mouseleave', () => tip.style('display', 'none'))
    .on('click', (evt, p) => select({ round: p.round, page: 'R' }))
    .transition().duration(400)
    .attr('transform', p => `translate(${x(p.round)},${y(p.score)})`)
    .attr('fill', p => cmap[subInfo(p)?.abbr] ?? 'var(--text-dim)')
    .attr('stroke', 'var(--bg)').attr('stroke-width', 1.2)
    .style('opacity', 1)

  leadAText.attr('x', M.l + 6).attr('y', M.t + 10)
    .attr('font-size', 11.5).attr('fill', ca).text(`${a} ahead`)
  leadBText.attr('x', M.l + 6).attr('y', HEIGHT - M.b - 6)
    .attr('font-size', 11.5).attr('fill', cb).text(`${b} ahead`)

  yAxisG.attr('transform', `translate(${M.l},0)`)
    .transition().duration(400)
    .call(d3.axisLeft(y).ticks(5).tickFormat(d3.format('+d')))
  xAxisG.attr('transform', `translate(0, ${HEIGHT - M.b})`)
    .call(d3.axisBottom(x).tickFormat(r => rows.find(q => q.round === r)?.label ?? r))
    .selectAll('text')
    .attr('transform', 'rotate(-35)').attr('text-anchor', 'end')
    .attr('font-size', 9.5)
})
</script>

<template>
  <div>
    <h3>Qualifying head-to-head — running score</h3>
    <div ref="el" />
    <p class="hint">+1 per round to whoever set the faster valid lap. ◆ = a
      substitute drove — shown but not scored.</p>
  </div>
</template>
