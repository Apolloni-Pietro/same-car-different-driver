// Driver color identity: both team-mates use the team's real livery color
// (from FastF1's per-season plotting data, emitted by the pipeline), split
// into two shades of the same hue -- the shared hue says "same car", the
// shade difference says which driver. Fixing the two lightness levels (not
// deriving them relatively) guarantees the pair stays distinguishable for
// every livery, from Ferrari red to Alpine pink, and the lightness gap
// survives color-vision deficiency.
import { hsl } from 'd3'
import { store } from '../store.js'

export function driverColors(teamColor) {
  // Haas F1 Team override from 2019 onward to improve contrast
  if (store?.teamSlug === 'haas-f1-team' && store?.year >= 2019) {
    return [
      hsl(10, 1.0, 0.50).formatHex(), // Driver A: bright red-orange
      hsl(10, 0.3, 0.82).formatHex(), // Driver B: light warm silver
    ]
  }
  const base = hsl(teamColor ?? '#888888')
  return [
    hsl(base.h, base.s, 0.42).formatHex(),  // driver A (first alphabetically)
    hsl(base.h, base.s, 0.74).formatHex(),  // driver B
  ]
}

// Convenience: map { abbr: hex } for a payload's two drivers.
export function colorByAbbr(drivers, teamColor) {
  const [ca, cb] = driverColors(teamColor)
  return { [drivers[0].abbr]: ca, [drivers[1].abbr]: cb }
}

// Season color map for a team that used substitute drivers mid-year: the two
// contracted drivers keep their fixed livery shades (via driverColors), while
// each substitute gets the same-hue-family but hue-shifted mid-lightness color
// -- close enough to read as "still the same car", distinct enough to never be
// mistaken for either regular driver (or, with multiple subs, for each other).
export function seasonColorMap(teamColor, drivers, substitutes = []) {
  const [ca, cb] = driverColors(teamColor)
  const map = {}
  if (drivers[0]) map[drivers[0].abbr] = ca
  if (drivers[1]) map[drivers[1].abbr] = cb
  const base = hsl(teamColor ?? '#888888')
  const h0 = isNaN(base.h) ? 0 : base.h
  const s0 = isNaN(base.s) ? 0 : base.s
  substitutes.forEach((sub, i) => {
    const dir = i % 2 === 0 ? 1 : -1            // alternate sides of the hue
    const shift = 24 + 16 * Math.floor(i / 2)   // and fan out for 3rd+ subs
    const h = (h0 + dir * shift + 360) % 360
    map[sub.abbr] = hsl(h, Math.min(0.9, Math.max(0.35, s0 * 0.85)), 0.6).formatHex()
  })
  return map
}
