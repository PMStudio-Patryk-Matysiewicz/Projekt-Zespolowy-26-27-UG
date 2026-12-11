import type { Horse, Race, RaceEntry } from '../api/racing'
import { fakeApi, json, type Handlers } from './fakeApi'

function entry(lane: number, horse: Partial<Horse> & Pick<Horse, 'name'>, extra: Partial<RaceEntry> = {}): RaceEntry {
  return {
    id: 70 + lane,
    lane,
    horse: {
      id: lane,
      speed: 70,
      stamina: 70,
      consistency: 70,
      running_style: 'stalker',
      preferred_track: 'dry',
      ...horse,
    },
    day_form: 1,
    win_odds: 6,
    place_odds: 2,
    status: 'running',
    final_position: null,
    finish_time: null,
    ...extra,
  }
}

// An open race in the shape of docs/api/racing.yaml: 1 600 m on a wet track, six horses.
export function makeRace(overrides: Partial<Race> = {}): Race {
  return {
    id: 12,
    status: 'open',
    distance: 1600,
    track_condition: 'wet',
    created_at: '2026-12-10T17:40:12.481Z',
    finished_at: null,
    tick_seconds: 2,
    entries: [
      entry(1, { name: 'Burza', speed: 82, stamina: 64, consistency: 71, running_style: 'front_runner', preferred_track: 'wet' }, { day_form: 1.034, win_odds: 3.4, place_odds: 1.45 }),
      entry(2, { name: 'Kometa', running_style: 'closer' }, { day_form: 0.98, win_odds: 4.8, place_odds: 1.7 }),
      entry(3, { name: 'Grom', preferred_track: 'muddy' }, { day_form: 1.01, win_odds: 6.1, place_odds: 1.95 }),
      entry(4, { name: 'Iskra', running_style: 'front_runner' }, { day_form: 1.04, win_odds: 7.5, place_odds: 2.3 }),
      entry(5, { name: 'Wicher', running_style: 'closer', preferred_track: 'wet' }, { day_form: 0.97, win_odds: 8.2, place_odds: 2.4 }),
      entry(6, { name: 'Lotna' }, { day_form: 1, win_odds: null, place_odds: null }),
    ],
    trajectory: null,
    events: [],
    ...overrides,
  }
}

// A fake racing server: POST opens races 12, 13, …; GET reads them back (404 for unknown ids).
export function racingServer(extra: Handlers = {}) {
  const races = new Map<number, Race>()
  let nextId = 12

  const api = fakeApi({
    loggedIn: true,
    handlers: {
      '/api/racing/races': (init) => {
        if (init?.method !== 'POST') return json({ detail: 'Method not allowed.' }, 405)
        const race = makeRace({ id: nextId++ })
        races.set(race.id, race)
        return json(race, 201)
      },
      ...extra,
    },
  })

  // fakeApi answers by exact URL; race ids are in the path, so GETs are matched here.
  const routed = api.fetchMock.getMockImplementation()!
  api.fetchMock.mockImplementation(async (input, init) => {
    const match = /^\/api\/racing\/races\/(\d+)$/.exec(String(input))
    if (match && !extra[String(input)]) {
      const race = races.get(Number(match[1]))
      return race ? json(race) : json({ detail: 'Not found.' }, 404)
    }
    return routed(input, init)
  })

  return { ...api, races }
}
