<script setup>
// Annotated track map (the dashboard's hero view): racing line colored by
// the locally faster driver, official corners annotated, speed trap marked.
// Vue owns the panel; D3 owns the SVG inside `el`. Hover is linked two-way
// with AlignedTraces through store.hoverDist.
import { ref, computed, watch, watchEffect } from 'vue'
import * as d3 from 'd3'
import { store } from '../store.js'
import { colorByAbbr } from '../lib/colors.js'
import { useWidth, nearestIndex, fmtGap } from '../lib/chart.js'

const el = ref(null)
const width = useWidth(el, 640)
const HEIGHT = 470

const ev = computed(() => store.event)

// project raw FastF1 X/Y (0.1 m units) onto the pixel canvas:
// rotate by the official map rotation, flip y (SVG y grows downward),
// then fit into the panel preserving the aspect ratio
function project(e, w, h, pad = 34) {
  const th = (e.track.rotation ?? 0) * Math.PI / 180
  const rot = (x, y) => [x * Math.cos(th) - y * Math.sin(th),
                         -(x * Math.sin(th) + y * Math.cos(th))]
  const pts = e.track.x.map((x, i) => rot(x, e.track.y[i]))
  const [x0, x1] = d3.extent(pts, p => p[0])
  const [y0, y1] = d3.extent(pts, p => p[1])
  const k = Math.min((w - 2 * pad) / (x1 - x0), (h - 2 * pad) / (y1 - y0))
  const px = x => (w - k * (x1 - x0)) / 2 + k * (x - x0)
  const py = y => (h - k * (y1 - y0)) / 2 + k * (y - y0)
  const pt = (x, y) => { const [xr, yr] = rot(x, y); return [px(xr), py(yr)] }
  return { X: pts.map(p => px(p[0])), Y: pts.map(p => py(p[1])), pt }
}

// set by the render pass, used by the hover pass
let X = [], Y = [], marker = null, markerText = null

function renderHover() {
  if (!marker || !ev.value) return
  const e = ev.value
  const d = store.hoverDist
  if (d == null) { marker.style('display', 'none'); return }
  const i = nearestIndex(e.delta.s, d)
  marker.style('display', null).attr('transform', `translate(${X[i]},${Y[i]})`)
  markerText.text(`Δ ${fmtGap(e.delta.dt[i])}`)
    .attr('text-anchor', X[i] < width.value / 2 ? 'start' : 'end')
    .attr('x', X[i] < width.value / 2 ? 12 : -12)
}

watchEffect(() => {
  if (!el.value || !ev.value) return
  const e = ev.value
  const w = width.value
  const [a, b] = e.drivers.map(d => d.abbr)
  const col = colorByAbbr(e.drivers, e.teamColor)
  const proj = project(e, w, HEIGHT)
  X = proj.X; Y = proj.Y

  const svg = d3.select(el.value).selectAll('svg').data([null]).join('svg')
    .attr('width', w).attr('height', HEIGHT)
  svg.selectAll('*').remove()

  // racing line: consecutive runs of the same locally-faster driver become
  // one polyline each (720 points -> a handful of paths)
  const runs = []
  let start = 0
  for (let i = 1; i <= e.bFaster.length; i++) {
    if (i === e.bFaster.length || e.bFaster[i] !== e.bFaster[start]) {
      runs.push({ from: start, to: i, faster: e.bFaster[start] ? b : a })
      start = i
    }
  }
  const line = d3.line()
  svg.append('g').selectAll('path').data(runs).join('path')
    .attr('d', r => line(d3.range(Math.max(r.from - 1, 0), Math.min(r.to + 1, X.length))
      .map(i => [X[i], Y[i]])))
    .attr('fill', 'none')
    .attr('stroke', r => col[r.faster])
    .attr('stroke-width', 5)
    .attr('stroke-linecap', 'round')
    .attr('stroke-linejoin', 'round')

  // official corner labels, pushed outward from the track centroid
  const cx = d3.mean(X), cy = d3.mean(Y)
  const cornersG = svg.append('g')
  
  // 1. Draw background halos first to mask the track line
  cornersG.selectAll('.corner-halo').data(e.corners).join('text')
    .attr('class', 'corner-halo')
    .each(function (c) {
      const [x, y] = proj.pt(c.x, c.y)
      const dx = x - cx, dy = y - cy
      const n = Math.hypot(dx, dy) || 1
      d3.select(this)
        .attr('x', x + 20 * dx / n).attr('y', y + 20 * dy / n)
        .attr('text-anchor', 'middle').attr('dominant-baseline', 'middle')
        .attr('font-size', 11).attr('font-weight', 600)
        .attr('fill', 'var(--panel)')
        .attr('stroke', 'var(--panel)').attr('stroke-width', 4)
        .text(`${c.n}${c.letter}`)
    })

  // 2. Draw actual labels on top
  cornersG.selectAll('.corner-label').data(e.corners).join('text')
    .attr('class', 'corner-label')
    .each(function (c) {
      const [x, y] = proj.pt(c.x, c.y)
      const dx = x - cx, dy = y - cy
      const n = Math.hypot(dx, dy) || 1
      d3.select(this)
        .attr('x', x + 20 * dx / n).attr('y', y + 20 * dy / n)
        .attr('text-anchor', 'middle').attr('dominant-baseline', 'middle')
        .attr('font-size', 11).attr('fill', 'var(--text-dim)')
        .text(`${c.n}${c.letter}`)
    })

  // highest speed: marker + the faster driver's top speed in telemetry
  if (e.speedTrap && e.speedTrap.max_speed_kmh) {
    const [tx, ty] = proj.pt(e.speedTrap.x, e.speedTrap.y)
    const g = svg.append('g')
    g.append('circle').attr('cx', tx).attr('cy', ty).attr('r', 5)
      .attr('fill', 'none').attr('stroke', 'var(--accent)').attr('stroke-width', 1.5)
    g.append('text')
      .attr('x', tx + (tx < w / 2 ? 9 : -9)).attr('y', ty - 8)
      .attr('text-anchor', tx < w / 2 ? 'start' : 'end').attr('font-size', 11)
      .text(`highest speed: ${e.speedTrap.fastest_abbr} ${Math.round(e.speedTrap.max_speed_kmh)} km/h`)
  }

  // legend
  const lg = svg.append('g').attr('transform', `translate(12, ${HEIGHT - 34})`)
  for (const [i, abbr] of [a, b].entries()) {
    lg.append('line').attr('x1', 0).attr('x2', 22).attr('y1', i * 17).attr('y2', i * 17)
      .attr('stroke', col[abbr]).attr('stroke-width', 5).attr('stroke-linecap', 'round')
    lg.append('text').attr('x', 28).attr('y', i * 17 + 4).attr('font-size', 12)
      .text(`${abbr} faster`)
  }

  // linked hover: dot on the track at store.hoverDist + Δt readout
  marker = svg.append('g').style('display', 'none')
  marker.append('circle').attr('r', 7).attr('fill', 'none')
    .attr('stroke', '#fff').attr('stroke-width', 2)
  markerText = marker.append('text')
    .attr('x', 12).attr('y', 4).attr('font-size', 11.5).attr('fill', '#fff')
  renderHover()

  svg.on('mousemove', evt => {
    const [mx, my] = d3.pointer(evt)
    let best = 0, bestD = Infinity
    for (let i = 0; i < X.length; i++) {
      const dd = (X[i] - mx) ** 2 + (Y[i] - my) ** 2
      if (dd < bestD) { bestD = dd; best = i }
    }
    store.hoverDist = bestD < 45 ** 2 ? e.delta.s[best] : null
  }).on('mouseleave', () => { store.hoverDist = null })
})

watch(() => store.hoverDist, renderHover)
</script>

<template>
  <div>
    <Transition name="stat-fade" mode="out-in">
      <div :key="`${store.year}-${store.round}`">
        <h3>Where each driver is faster — {{ ev?.label }}</h3>
        <div ref="el" />
        <p class="hint">Line color = locally faster driver (best valid lap of each).
          Hover the track to inspect the gap at that point.</p>
      </div>
    </Transition>
  </div>
</template>
