// Central selection state + data loading. One reactive object shared by
// every component (the app is small enough that Pinia would be overhead).
import { reactive, computed } from 'vue'

export const store = reactive({
  index: null,          // data/index.json, loaded once at startup
  page: 'R',            // 'R' = single-GP detail, 'S' = seasonal recap
  year: null,
  teamSlug: null,
  round: null,

  event: null,          // current Page-1 payload (or null while loading)
  season: null,         // current Page-2 payload
  circuits: null,       // data/circuits.json
  loading: false,
  error: null,

  // linked hover shared by TrackMap and AlignedTraces: distance along the
  // reference lap (m), or null when nothing is hovered
  hoverDist: null,
})

const cache = new Map()
async function fetchJson(url) {
  if (!cache.has(url)) {
    cache.set(url, fetch(url).then(r => {
      if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`)
      return r.json()
    }))
  }
  return cache.get(url)
}

export const seasonInfo = computed(() =>
  store.index?.seasons.find(s => s.year === store.year) ?? null)

export const teamInfo = computed(() =>
  seasonInfo.value?.teams.find(t => t.slug === store.teamSlug) ?? null)

export const roundInfo = computed(() =>
  seasonInfo.value?.rounds.find(r => r.round === store.round) ?? null)

export const circuitStats = computed(() =>
  store.circuits?.[store.year]?.[store.round] ?? null)

// Rounds where the selected team has a Page-1 detail file.
export function roundHasDetail(r) {
  return r.detailTeams.includes(store.teamSlug)
}

// Per-round season data for the currently loaded team (carries the swap flag
// and the drivers who actually raced), keyed by round. Team-specific, so it
// lives in store.season, not the shared index.
export function seasonRound(roundNum) {
  return store.season?.rounds?.find(r => r.round === roundNum) ?? null
}

// Describe a substitute for one round: who came in, whom they replaced, which
// seat. Null when the round ran the two contracted drivers.
export function subInfo(r) {
  if (!r || !r.swap || !store.season) return null
  const [pa, pb] = store.season.drivers
  if (pa && r.a_abbr !== pa.abbr)
    return { abbr: r.a_abbr, name: r.a_name, replaced: pa.abbr, seat: 'A' }
  if (pb && r.b_abbr !== pb.abbr)
    return { abbr: r.b_abbr, name: r.b_name, replaced: pb.abbr, seat: 'B' }
  return null
}

export async function init() {
  store.index = await fetchJson('data/index.json')
  store.circuits = await fetchJson('data/circuits.json')
  // default to the latest season; prefer McLaren (the reference pairing from
  // the dataset audit), else the first team with any detail data
  const season = store.index.seasons.at(-1)
  store.year = season.year
  const hasDetail = t => season.rounds.some(r => r.detailTeams.includes(t.slug))
  store.teamSlug =
    (season.teams.find(t => t.slug === 'mclaren' && hasDetail(t))
      ?? season.teams.find(hasDetail)
      ?? season.teams[0])?.slug
  pickDefaultRound()
  await load()
}

function pickDefaultRound(targetPage = store.page) {
  const rounds = seasonInfo.value?.rounds ?? []
  const withDetail = rounds.filter(roundHasDetail)
  if (targetPage === 'S') {
    store.round = (withDetail.at(-1) ?? rounds.at(-1))?.round ?? null
  } else {
    store.round = (withDetail[0] ?? rounds[0])?.round ?? null
  }
}

export async function select({ year, teamSlug, round, page }) {
  let pageChanged = false
  if (page !== undefined && page !== store.page) {
    store.page = page
    pageChanged = true
  }
  let yearOrTeamChanged = false
  if (year !== undefined && year !== store.year) {
    store.year = year
    yearOrTeamChanged = true
    // keep the team if it exists in the new season, else fall back
    if (!teamInfo.value) store.teamSlug = seasonInfo.value?.teams[0]?.slug
  }
  if (teamSlug !== undefined && teamSlug !== store.teamSlug) {
    store.teamSlug = teamSlug
    yearOrTeamChanged = true
  }
  if (round !== undefined) {
    store.round = round
  } else if (yearOrTeamChanged || pageChanged) {
    pickDefaultRound()
  }
  await load()
}

async function load() {
  store.loading = true
  store.error = null
  store.hoverDist = null
  try {
    store.season = store.teamSlug
      ? await fetchJson(`data/seasons/${store.year}/${store.teamSlug}.json`)
      : null
    const r = roundInfo.value
    store.event = (r && roundHasDetail(r))
      ? await fetchJson(`data/events/${store.year}/` +
          `${String(r.round).padStart(2, '0')}-${r.slug}/${store.teamSlug}.json`)
      : null
  } catch (e) {
    store.error = e.message
    store.event = null
    store.season = null
  } finally {
    store.loading = false
  }
}
