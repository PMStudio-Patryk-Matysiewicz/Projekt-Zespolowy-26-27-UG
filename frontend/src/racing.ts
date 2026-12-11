import { ApiError } from './api/client'
import { toFormErrors } from './api/errors'
import { MAX_STAKE, MIN_STAKE, type Bet, type BetType, type Race, type RaceEntry, type RaceEventType, type RunningStyle, type TrackCondition } from './api/racing'
import { formatChips } from './format'

export const RACING_PATH = '/gry/wyscigi'

export function racePath(id: number): string {
  return `${RACING_PATH}/${id}`
}

// Why a race could not be opened: 503 = too few active horses for a field.
export function openRaceError(error: unknown): string {
  if (error instanceof ApiError && error.status === 503) {
    return 'Za mało koni w stajni, aby rozegrać wyścig. Spróbuj ponownie później.'
  }
  return toFormErrors(error, []).form ?? 'Nie udało się wylosować wyścigu.'
}

// "tor mokry" etc.
export const trackLabels: Record<TrackCondition, string> = {
  dry: 'suchy',
  wet: 'mokry',
  muddy: 'błotnisty',
}

export const runningStyles: Record<RunningStyle, { label: string; tone: 'blue' | 'gold' | 'neutral'; hint: string }> = {
  front_runner: { label: 'Prowadzący', tone: 'blue', hint: 'Od startu biegnie z przodu' },
  closer: { label: 'Finiszer', tone: 'gold', hint: 'Najszybszy na ostatniej prostej' },
  stalker: { label: 'Czający się', tone: 'neutral', hint: 'Trzyma się za czołówką i atakuje' },
}

// Does the horse like today's track?
export function likesTrack(entry: RaceEntry, track: TrackCondition): boolean {
  return entry.horse.preferred_track === track
}

// Decimal odds with two decimals, as on a betting slip: "3.40". Null (no odds) is a dash.
export function formatOdds(odds: number | null): string {
  return odds === null ? '—' : odds.toFixed(2)
}

// Day form, e.g. "1.03"; above 1 the horse runs faster than usual today.
export function formatForm(form: number): string {
  return form.toFixed(2)
}

// Distance in metres: "1 600 m" (same grouping as chip amounts).
export function formatDistance(metres: number): string {
  return `${formatChips(metres)} m`
}

// Saddle cloth of each lane (1–8), like at a real racecourse: background and text colour.
const LANE_COLORS: [string, string][] = [
  ['#2fc574', '#06210f'],
  ['#e3b341', '#2b1f00'],
  ['#4d8ef0', '#fff'],
  ['#e5574f', '#fff'],
  ['#f1f1f1', '#111'],
  ['#7d8a85', '#fff'],
  ['#b3263a', '#fff'],
  ['#1f5b3f', '#fff'],
]

export function laneColors(lane: number): { background: string; color: string } {
  const [background, color] = LANE_COLORS[(lane - 1) % LANE_COLORS.length] ?? ['#3a4541', '#fff']
  return { background, color }
}

// ---- Bets ----

export const betTypes: Record<BetType, { label: string; short: string; hint: string }> = {
  win: { label: 'Zwycięstwo', short: 'Wygrana', hint: 'koń musi wygrać wyścig' },
  place: { label: 'Miejsce (top 3)', short: 'Top 3', hint: 'koń musi skończyć w pierwszej trójce' },
}

export function oddsFor(entry: RaceEntry, type: BetType): number | null {
  return type === 'win' ? entry.win_odds : entry.place_odds
}

// Stake times odds, rounded down to whole chips like the server does (stake included).
// The odds have two decimals; rounding to cents first keeps 200 × 14.2 at 2840, not 2839.
export function payoutFor(amount: number, odds: number): number {
  return Math.floor(Math.round(amount * odds * 100) / 100)
}

// What the race brought: everything paid back minus every stake. Pending bets count as nothing paid.
export function raceBalance(bets: Bet[]): number {
  return bets.reduce((sum, bet) => sum + (bet.payout ?? 0) - bet.amount, 0)
}

export function entryById(race: Race, id: number): RaceEntry | undefined {
  return race.entries.find((entry) => entry.id === id)
}

// Why a bet could not be placed, in Polish (the server writes most messages in English).
export function placeBetError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 409) return 'Ten wyścig już się odbył — nie przyjmuje zakładów.'
    if (error.status === 400) {
      const data = error.data as Record<string, unknown> | undefined
      const amount = data?.amount
      if (Array.isArray(amount) && amount[0] === 'Za mało żetonów.') return 'Za mało żetonów na tę stawkę.'
      if (amount) return `Stawka musi wynosić od ${MIN_STAKE} do ${formatChips(MAX_STAKE)} żetonów.`
      if (data?.entry) return 'Tego konia nie ma w wyścigu.'
    }
  }
  return toFormErrors(error, []).form ?? 'Nie udało się postawić zakładu.'
}

// ---- Times ----

// Race time: "1:38,42".
export function formatRaceTime(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
  const rest = seconds - minutes * 60
  const [whole, hundredths] = rest.toFixed(2).split('.')
  return `${minutes}:${whole.padStart(2, '0')},${hundredths}`
}

// Gap to the leader: "+0,2 s".
export function formatGap(seconds: number): string {
  return `+${seconds.toFixed(1).replace('.', ',')} s`
}

// ---- Events ----

const percent = (value: number | undefined) => `${Math.round((value ?? 0) * 100)}%`

export const raceEvents: Record<
  RaceEventType,
  { label: string; tone: 'gold' | 'blue' | 'red' | 'neutral'; detail: (effect: Record<string, number>) => string }
> = {
  burst: {
    label: 'Zryw',
    tone: 'gold',
    detail: (effect) => `+${percent(effect.boost)} prędkości przez ${effect.ticks ?? 0} kroków`,
  },
  stumble: { label: 'Potknięcie', tone: 'blue', detail: () => 'chwilowy spadek prędkości' },
  injury: { label: 'Kontuzja', tone: 'red', detail: () => 'wolniej do końca wyścigu' },
  fall: { label: 'Upadek', tone: 'red', detail: () => 'nie ukończył wyścigu (DNF)' },
  bad_start: { label: 'Zły start', tone: 'neutral', detail: () => 'strata na starcie' },
}

// ---- Replay of a run race ----

// Number of frames (ticks) of the replay; tick 0 is the start, before the first frame.
export function replayTicks(race: Race): number {
  return race.trajectory?.length ?? 0
}

// Metres of one horse at a whole tick: 0 at the start, then the stored frames.
function metresAt(race: Race, entry: RaceEntry, tick: number): number {
  if (tick <= 0) return 0
  const frames = race.trajectory ?? []
  const frame = frames[Math.min(tick, frames.length) - 1]
  return frame?.positions[String(entry.horse.id)] ?? 0
}

// Metres of a horse at any moment of the replay (a fractional tick), between two frames.
export function metresAtTick(race: Race, entry: RaceEntry, tick: number): number {
  const before = Math.floor(tick)
  const share = tick - before
  const from = metresAt(race, entry, before)
  if (share === 0) return from
  return from + (metresAt(race, entry, before + 1) - from) * share
}

// Tick at which a horse that did not finish dropped out (its fall), else the end of the replay.
function dnfTick(race: Race, entry: RaceEntry): number {
  const fall = race.events.find((event) => event.entry === entry.id && event.type === 'fall')
  return fall ? fall.tick : replayTicks(race)
}

export type Runner = {
  entry: RaceEntry
  metres: number
  out: boolean // fell (DNF) by this moment
  gap: number | null // seconds behind the leader; null for the leader and for a horse that is out
}

// The field at a moment of the replay, leader first; horses that are out go last.
export function standingsAt(race: Race, tick: number): Runner[] {
  const seconds = tick * race.tick_seconds
  const runners = race.entries.map((entry) => ({
    entry,
    metres: metresAtTick(race, entry, tick),
    out: entry.status === 'dnf' && tick >= dnfTick(race, entry),
  }))
  // A horse past the finish line keeps its final position.
  const done = (runner: (typeof runners)[number]) => runner.metres >= race.distance && runner.entry.final_position !== null
  runners.sort((a, b) => {
    if (a.out !== b.out) return a.out ? 1 : -1
    if (done(a) && done(b)) return a.entry.final_position! - b.entry.final_position!
    return b.metres - a.metres
  })

  const leader = runners[0]
  return runners.map((runner, index) => {
    if (index === 0 || runner.out) return { ...runner, gap: null }
    if (done(runner) && done(leader) && runner.entry.finish_time !== null && leader.entry.finish_time !== null) {
      return { ...runner, gap: runner.entry.finish_time - leader.entry.finish_time }
    }
    // Metres behind, at the horse's own average speed so far.
    const speed = seconds > 0 ? runner.metres / seconds : 0
    return { ...runner, gap: speed > 0 ? Math.max(0, (leader.metres - runner.metres) / speed) : 0 }
  })
}

// The finishing order of a run race: finished horses by position, then the ones that did not finish.
export function finishingOrder(race: Race): RaceEntry[] {
  return [...race.entries].sort((a, b) => (a.final_position ?? 99) - (b.final_position ?? 99) || a.lane - b.lane)
}

// How a bet stands during the replay: "prowadzi", "obecnie 5.", "upadek".
export function liveBetStatus(bet: Bet, standings: Runner[]): { text: string; tone: 'green' | 'gold' | 'red' } {
  const index = standings.findIndex((runner) => runner.entry.id === bet.entry)
  const runner = standings[index]
  if (!runner || runner.out) return { text: 'upadek', tone: 'red' }
  const place = index + 1
  if (bet.bet_type === 'win') return place === 1 ? { text: 'prowadzi', tone: 'green' } : { text: `obecnie ${place}.`, tone: place <= 3 ? 'gold' : 'red' }
  return place <= 3 ? { text: `w top 3 · obecnie ${place}.`, tone: 'green' } : { text: `obecnie ${place}.`, tone: 'red' }
}

// One line under a settled bet: why it won or lost. Present tense keeps it right for every horse name.
export function betOutcome(bet: Bet, entry: RaceEntry | undefined): string {
  if (!entry) return ''
  const name = entry.horse.name
  if (entry.status === 'dnf' || entry.final_position === null) return `${name} nie kończy wyścigu.`
  const place = entry.final_position
  if (bet.bet_type === 'win') return place === 1 ? `${name} wygrywa wyścig.` : `${name} kończy na ${place}. miejscu.`
  return place <= 3
    ? `${name} kończy na ${place}. miejscu — w pierwszej trójce.`
    : `${name} kończy na ${place}. miejscu, poza pierwszą trójką.`
}
