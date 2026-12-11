import { api } from './client'

// Contract: docs/api/racing.yaml (SCRUM-111, opening a race and reading it). Betting and running
// a race (SCRUM-113) add their own endpoints. Odds are decimal and include the stake:
// odds 3.5 on a stake of 100 pay back 350. The seed of a race is never sent.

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

export type RaceEvent = {
  tick: number
  entry: number // race entry id, not horse id
  type: 'stumble' | 'burst' | 'injury' | 'fall' | 'bad_start'
  effect: Record<string, number>
}

export type Race = {
  id: number
  status: RaceStatus
  distance: number // metres: 1200, 1600, 2000 or 2400
  track_condition: TrackCondition
  created_at: string // ISO 8601
  finished_at: string | null
  tick_seconds: number // race time between two trajectory frames, for the animation
  entries: RaceEntry[] // lane order, lane 1 first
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
