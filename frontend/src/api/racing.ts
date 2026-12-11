import { api } from './client'

// Contract: docs/api/racing.yaml (SCRUM-111: opening a race and reading it; SCRUM-113: betting on it
// and running it). Odds are decimal and include the stake: odds 3.5 on a stake of 100 pay back 350.
// The seed of a race is never sent.

export type TrackCondition = 'dry' | 'wet' | 'muddy'
export type RunningStyle = 'front_runner' | 'closer' | 'stalker'
export type RaceStatus = 'open' | 'finished'
export type EntryStatus = 'running' | 'finished' | 'dnf'

export type Horse = {
  id: number
  name: string
  speed: number // 1–100
  stamina: number // 1–100
  consistency: number // 1–100
  running_style: RunningStyle
  preferred_track: TrackCondition
}

export type RaceEntry = {
  id: number
  lane: number // from 1
  horse: Horse
  day_form: number // 0.85–1.15; above 1 the horse runs faster than usual (already in the odds)
  win_odds: number | null // 1.01–100
  place_odds: number | null // to finish in the first three, 1.01–100
  status: EntryStatus
  final_position: number | null // only for a horse that finished
  finish_time: number | null // seconds, only for a horse that finished
}

export type RaceFrame = { tick: number; positions: Record<string, number> } // metres, keyed by horse id

export type RaceEventType = 'stumble' | 'burst' | 'injury' | 'fall' | 'bad_start'

export type RaceEvent = {
  tick: number // 0 is the start of the race
  entry: number // race entry id, not horse id
  type: RaceEventType
  effect: Record<string, number> // e.g. { speed_penalty: 0.2, ticks: 2 } or { boost: 0.06, ticks: 3 }; empty for a fall
}

// WIN: the horse finishes first. PLACE: it finishes in the first three. A horse that does not finish loses both.
export type BetType = 'win' | 'place'
export type BetStatus = 'pending' | 'won' | 'lost'

export type Bet = {
  id: number
  bet_type: BetType
  entry: number // race entry id, not horse id
  amount: number // stake in chips
  odds: number // the odds when the bet was placed
  status: BetStatus
  payout: number | null // paid back including the stake; 0 for a lost bet, null while pending
  created_at: string // ISO 8601
}

export type PlacedBet = Bet & { balance: number } // wallet balance after the stake was taken

export type Race = {
  id: number
  status: RaceStatus
  distance: number // metres: 1200, 1600, 2000 or 2400
  track_condition: TrackCondition
  created_at: string // ISO 8601
  finished_at: string | null
  tick_seconds: number // race time between two trajectory frames, for the animation
  entries: RaceEntry[] // lane order, lane 1 first
  bets: Bet[] // the player's bets on this race, oldest first; settled when the race is run
  trajectory: RaceFrame[] | null // null until the race has been run
  events: RaceEvent[] // empty until the race has been run
}

// Number of Monte Carlo simulations behind the odds (docs/api/racing.yaml).
export const ODDS_SIMULATIONS = 1000

// POST /api/racing/races: opens a new race (6–8 horses) with its odds. No body. Takes about a
// second because of the simulation. 503 { detail } when there are not enough active horses.
export function openRace(): Promise<Race> {
  return api.post<Race>('/api/racing/races')
}

// GET /api/racing/races/{id}: one of the player's races; 404 for another player's or a missing one.
export function getRace(id: number): Promise<Race> {
  return api.get<Race>(`/api/racing/races/${id}`)
}

// Stake limits of one bet, in chips (docs/api/racing.yaml, BetRequest.amount).
export const MIN_STAKE = 10
export const MAX_STAKE = 1000

export type BetRequest = { bet_type: BetType; entry: number; amount: number }

// POST /api/racing/races/{id}/bets: takes the stake from the wallet and keeps the current odds.
// 400 { field: [message] } (amount, bet_type, entry; "Za mało żetonów." when the balance is too low),
// 404 { detail } for an unknown race, 409 { detail } when the race has already been run.
export function placeBet(raceId: number, bet: BetRequest): Promise<PlacedBet> {
  return api.post<PlacedBet>(`/api/racing/races/${raceId}/bets`, bet)
}

// POST /api/racing/races/{id}/run: runs the race once and settles every bet in the same step. No body.
// 200 = the finished race with trajectory, events and paid bets; 409 { detail } if it was already run.
export function runRace(raceId: number): Promise<Race> {
  return api.post<Race>(`/api/racing/races/${raceId}/run`)
}
