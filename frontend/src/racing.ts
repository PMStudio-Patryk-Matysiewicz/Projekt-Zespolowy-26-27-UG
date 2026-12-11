import { ApiError } from './api/client'
import { toFormErrors } from './api/errors'
import type { RaceEntry, RunningStyle, TrackCondition } from './api/racing'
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
