<script setup>
// Diverging bar chart of the per-sector time gap (gap = B - A: bars to the
// right mean driver A was faster in that sector, colored by the winner).
import { ref, computed, watchEffect } from 'vue'
import * as d3 from 'd3'
import { store } from '../store.js'
import { colorByAbbr } from '../lib/colors.js'
import { useWidth } from '../lib/chart.js'

const el = ref(null)
const width = useWidth(el, 300)
const HEIGHT = 190

const ev = computed(() => store.event)

watchEffect(() => {
  if (!el.value || !ev.value) return
  const e = ev.value
  const w = width.value
  const [a, b] = e.drivers.map(d => d.abbr)
  const col = colorByAbbr(e.drivers, e.teamColor)
  const gaps = e.sectors.gaps_s

  const svg = d3.select(el.value).selectAll('svg').data([null]).join('svg')
    .attr('width', w).attr('height', HEIGHT)
  svg.selectAll('*').remove()

  const ext = d3.max(gaps, g => Math.abs(g)) * 1.35 || 0.1
  const x = d3.scaleLinear([-ext, ext], [46, w - 12])
  const y = d3.scaleBand(['S1', 'S2', 'S3'], [26, HEIGHT - 34]).padding(0.35)

  svg.append('g').selectAll('rect').data(gaps).join('rect')
    .attr('x', g => Math.min(x(0), x(g)))
    .attr('width', g => Math.abs(x(g) - x(0)))
    .attr('y', (g, i) => y(`S${i + 1}`))
    .attr('height', y.bandwidth())
    .attr('rx', 4)
    .attr('fill', g => col[g > 0 ? a : b])

  svg.append('g').selectAll('text').data(gaps).join('text')
    .attr('x', g => x(g) + (g >= 0 ? 5 : -5))
    .attr('y', (g, i) => y(`S${i + 1}`) + y.bandwidth() / 2 + 4)
    .attr('text-anchor', g => g >= 0 ? 'start' : 'end')
    .attr('font-size', 12)
    .text(g => `${Math.abs(g).toFixed(3)}s`)

  svg.append('line')
    .attr('x1', x(0)).attr('x2', x(0)).attr('y1', 22).attr('y2', HEIGHT - 34)
    .attr('stroke', 'var(--text-dim)')

  svg.append('g').selectAll('text.sec').data(['S1', 'S2', 'S3']).join('text')
    .attr('class', 'sec')
    .attr('x', 14).attr('y', s => y(s) + y.bandwidth() / 2 + 4)
    .attr('font-size', 12).attr('fill', 'var(--text-dim)').text(s => s)

  // reading direction
  svg.append('text').attr('x', w - 12).attr('y', 14)
    .attr('text-anchor', 'end').attr('font-size', 11).attr('fill', col[a])
    .text(`${a} faster →`)
  svg.append('text').attr('x', 46).attr('y', 14)
    .attr('font-size', 11).attr('fill', col[b]).text(`← ${b} faster`)

  svg.append('g').attr('transform', `translate(0, ${HEIGHT - 30})`)
    .call(d3.axisBottom(x).ticks(4).tickFormat(v => `${v > 0 ? '+' : ''}${v}`))
})
</script>

<template>
  <div>
    <Transition name="stat-fade" mode="out-in">
      <div :key="`${store.year}-${store.round}`">
        <h3>Best-lap gap by sector</h3>
        <div ref="el" />
      </div>
    </Transition>
  </div>
</template>
