<script setup>
// Cumulative qualifying advantage across the season: running sum of the
// best-lap gap (B - A), round by round. Above zero = driver A is winning
// the teammate battle. Wet rounds are drawn as open markers -- a wet gap is
// an outlier ~10x a dry one (see docs/methodology.md) and must be readable as
// a different regime. Rounds without a comparison (no valid lap for one
// driver) leave a visible hole rather than a fake 0. Substitute rounds are
// NOT folded into the running sum (the "A leads" story is about the two
// contracted drivers) but are drawn as ◆ markers on the line so the swap is
// visible, with a tooltip naming who actually drove. Clicking a round jumps
// to its single-GP detail page.
import { ref, computed, watchEffect } from 'vue'
import * as d3 from 'd3'
import { store, select, subInfo } from '../store.js'
import { driverColors, seasonColorMap } from '../lib/colors.js'
import { useWidth, fmtGap } from '../lib/chart.js'

const el = ref(null)
const width = useWidth(el, 800)
const HEIGHT = 350
const M = { l: 52, r: 14, t: 18, b: 92 }

const season = computed(() => store.season)

watchEffect(() => {
  if (!el.value || !season.value) return
  const se = season.value
  const w = width.value
  const [a, b] = se.drivers.map(d => d.abbr)
  const [ca, cb] = driverColors(se.teamColor)
  const cmap = seasonColorMap(se.teamColor, se.drivers, se.substitutes || [])
  const counts = r => !r.swap && r.gap_s != null   // rounds in the A-vs-B battle

  // Stable y-scale over the whole season's battle rounds (so the axis doesn't
  // jump while scrubbing). Substitute rounds don't move the running total.
  let cumAll = 0
  const extVals = se.rounds.map(r => { if (counts(r)) cumAll += r.gap_s; return cumAll })
  const ext = (d3.max(extVals, Math.abs) || 0) * 1.2 || 1
  const y = d3.scaleLinear([-ext, ext], [HEIGHT - M.b, M.t])

  // running sum up to the selected round; every round carries the level of the
  // line at its x so a substitute ◆ can sit on the line where it occurred.
  let cum = 0
  const rows = se.rounds.map(r => {
    const revealed = r.round <= store.round
    if (revealed && counts(r)) cum += r.gap_s
    return { ...r, cum, revealed }
  })
  const pts = rows.filter(r => r.revealed && counts(r))      // battle points
  const swaps = rows.filter(r => r.revealed && r.swap && r.gap_s != null)

  const x = d3.scalePoint(rows.map(r => r.round), [M.l, w - M.r]).padding(0.4)

  const svg = d3.select(el.value).selectAll('svg').data([null]).join('svg')
    .attr('width', w).attr('height', HEIGHT)

  // Initialize/bind persistent chart elements to support transitions
  const areaA = svg.selectAll('.area-a').data([null]).join('path').attr('class', 'area-a')
  const areaB = svg.selectAll('.area-b').data([null]).join('path').attr('class', 'area-b')
  const zeroLine = svg.selectAll('.zero-line').data([null]).join('line').attr('class', 'zero-line')
  const linePath = svg.selectAll('.line-path').data([null]).join('path').attr('class', 'line-path')
  const yAxisG = svg.selectAll('.y-axis').data([null]).join('g').attr('class', 'y-axis')
  const xAxisG = svg.selectAll('.x-axis').data([null]).join('g').attr('class', 'x-axis')
  const leadAText = svg.selectAll('.lead-a-text').data([null]).join('text').attr('class', 'lead-a-text')
  const leadBText = svg.selectAll('.lead-b-text').data([null]).join('text').attr('class', 'lead-b-text')
  const tip = svg.selectAll('.tip-text').data([null]).join('text').attr('class', 'tip-text')

  if (!pts.length && !swaps.length) return

  // above/below-zero tint keyed to the leading driver's shade
  const area = d3.area().x(p => x(p.round)).y0(y(0)).defined(p => p.cum != null)
  areaA.datum(pts.map(p => ({ ...p, cum: Math.max(p.cum, 0) })))
    .transition().duration(400)
    .attr('d', area.y1(p => y(p.cum))).attr('fill', ca).attr('opacity', .18)
  areaB.datum(pts.map(p => ({ ...p, cum: Math.min(p.cum, 0) })))
    .transition().duration(400)
    .attr('d', area.y1(p => y(p.cum))).attr('fill', cb).attr('opacity', .18)

  zeroLine.attr('x1', M.l).attr('x2', w - M.r)
    .attr('y1', y(0)).attr('y2', y(0)).attr('stroke', 'var(--text-dim)')

  linePath.datum(pts)
    .transition().duration(400)
    .attr('d', d3.line().x(p => x(p.round)).y(p => y(p.cum)))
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
        .attr('cy', p => y(p.cum))
        .attr('r', 0)
        .style('opacity', 0)
        .style('cursor', 'pointer'),
      update => update,
      exit => exit.transition().duration(200).attr('r', 0).style('opacity', 0).remove()
    )
    .on('mouseenter', (evt, p) => placeTip(x(p.round),
      `${p.label}: round gap ${fmtGap(p.gap_s)} → total ${fmtGap(p.cum)}` + (p.wet ? ' (wet)' : ''),
      y(p.cum)))
    .on('mouseleave', () => tip.style('display', 'none'))
    .on('click', (evt, p) => select({ round: p.round, page: 'R' }))
    .transition().duration(400)
    .attr('cx', p => x(p.round))
    .attr('cy', p => y(p.cum))
    .attr('r', p => p.wet ? 5.5 : 4.5)
    .style('opacity', 1)
    .attr('fill', p => p.wet ? 'var(--bg)' : 'var(--accent)')
    .attr('stroke', 'var(--accent)').attr('stroke-width', p => p.wet ? 2 : 0)

  // substitute rounds: ◆ on the line (running total unchanged), colored by sub
  const diamond = d3.symbol(d3.symbolDiamond, 95)
  svg.selectAll('.marker-swap').data(swaps, p => p.round)
    .join(
      enter => enter.append('path')
        .attr('class', 'marker-swap')
        .attr('d', diamond)
        .attr('transform', p => `translate(${x(p.round)},${y(p.cum)})`)
        .style('opacity', 0)
        .style('cursor', 'pointer'),
      update => update,
      exit => exit.transition().duration(200).style('opacity', 0).remove()
    )
    .on('mouseenter', (evt, p) => {
      const s = subInfo(p)
      const faster = p.gap_s > 0 ? p.a_abbr : p.b_abbr
      placeTip(x(p.round),
        `${p.label}: ${s.abbr} in for ${s.replaced} — ${faster} quicker by ${Math.abs(p.gap_s).toFixed(3)}s (not in the battle)`,
        y(p.cum))
    })
    .on('mouseleave', () => tip.style('display', 'none'))
    .on('click', (evt, p) => select({ round: p.round, page: 'R' }))
    .transition().duration(400)
    .attr('transform', p => `translate(${x(p.round)},${y(p.cum)})`)
    .attr('fill', p => cmap[subInfo(p)?.abbr] ?? 'var(--text-dim)')
    .attr('stroke', 'var(--bg)').attr('stroke-width', 1.2)
    .style('opacity', 1)

  // reading labels
  leadAText.attr('x', M.l + 6).attr('y', M.t + 10)
    .attr('font-size', 11.5).attr('fill', ca).text(`${a} leads`)
  leadBText.attr('x', M.l + 6).attr('y', HEIGHT - M.b - 6)
    .attr('font-size', 11.5).attr('fill', cb).text(`${b} leads`)

  yAxisG.attr('transform', `translate(${M.l},0)`)
    .transition().duration(400)
    .call(d3.axisLeft(y).ticks(5).tickFormat(v => `${v > 0 ? '+' : ''}${v}s`))
  xAxisG.attr('transform', `translate(0, ${HEIGHT - M.b})`)
    .call(d3.axisBottom(x).tickFormat(r => allRowsLabel(rows, r)))
    .selectAll('text')
    .attr('transform', 'rotate(-35)').attr('text-anchor', 'end')
    .attr('font-size', 9.5)
})

function allRowsLabel(rows, r) {
  return rows.find(q => q.round === r)?.label ?? r
}
</script>

<template>
  <div>
    <h3>Cumulative qualifying advantage — who is winning the teammate battle</h3>
    <div ref="el" />
    <p class="hint">Running sum of the per-round best-lap gap. ○ = wet
      session (gaps ~10× larger, shown but not comparable). ◆ = a substitute
      drove (shown but not added to the battle). Gaps in the line = rounds
      without a valid comparison. Click a round to open its detail page.</p>
  </div>
</template>
