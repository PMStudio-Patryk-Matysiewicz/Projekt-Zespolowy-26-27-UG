import type { Bet, BetType, Horse, Race, RaceEntry, RaceEvent, RaceFrame } from '../api/racing'
import { fakeApi, json, player, type Handlers } from './fakeApi'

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
    bets: [],
    trajectory: null,
    events: [],
    ...overrides,
  }
}

// How the fake run ends: metres per second of every lane, and Iskra (lane 4) falls on tick 10.
// Result: 1. Burza, 2. Kometa, 3. Wicher, 4. Grom, 5. Lotna, Iskra DNF.
const SPEEDS: Record<number, number> = { 1: 17, 2: 16.9, 3: 16.5, 4: 16, 5: 16.7, 6: 16.2 }
const FALL_LANE = 4
const FALL_TICK = 10

const EVENTS = (race: Race): RaceEvent[] => [
  { tick: 0, entry: race.entries[5].id, type: 'bad_start', effect: { speed_penalty: 0.5, ticks: 2 } },
  { tick: FALL_TICK, entry: race.entries[FALL_LANE - 1].id, type: 'fall', effect: {} },
  { tick: 15, entry: race.entries[2].id, type: 'stumble', effect: { speed_penalty: 0.2, ticks: 2 } },
  { tick: 20, entry: race.entries[1].id, type: 'burst', effect: { boost: 0.08, ticks: 6 } },
]

function settle(bet: Bet, race: Race): Bet {
  const horse = race.entries.find((item) => item.id === bet.entry)!
  const place = horse.final_position
  const won = place !== null && (bet.bet_type === 'win' ? place === 1 : place <= 3)
  return { ...bet, status: won ? 'won' : 'lost', payout: won ? Math.floor(Math.round(bet.amount * bet.odds * 100) / 100) : 0 }
}

// The same race after the server ran it: places, times, trajectory, events and settled bets.
export function runFakeRace(race: Race): Race {
  const fell = race.entries[FALL_LANE - 1]
  const finishers = race.entries.filter((item) => item !== fell).sort((a, b) => SPEEDS[b.lane] - SPEEDS[a.lane])
  const slowest = race.distance / Math.min(...finishers.map((item) => SPEEDS[item.lane]))
  const ticks = Math.ceil(slowest / race.tick_seconds)

  const trajectory: RaceFrame[] = []
  for (let tick = 1; tick <= ticks; tick++) {
    const positions: Record<string, number> = {}
    for (const item of race.entries) {
      const runTicks = item === fell ? Math.min(tick, FALL_TICK) : tick
      positions[String(item.horse.id)] = Math.min(race.distance, SPEEDS[item.lane] * race.tick_seconds * runTicks)
    }
    trajectory.push({ tick, positions })
  }

  const entries: RaceEntry[] = race.entries.map((item) => {
    if (item === fell) return { ...item, status: 'dnf' }
    return {
      ...item,
      status: 'finished',
      final_position: finishers.indexOf(item) + 1,
      finish_time: Math.round((race.distance / SPEEDS[item.lane]) * 100) / 100,
    }
  })
  const finished: Race = {
    ...race,
    status: 'finished',
    finished_at: '2026-12-10T17:42:00.000Z',
    entries,
    trajectory,
    events: EVENTS(race),
  }
  return { ...finished, bets: race.bets.map((bet) => settle(bet, finished)) }
}

export function makeBet(race: Race, lane: number, bet_type: BetType, amount: number, id = 1): Bet {
  const horse = race.entries[lane - 1]
  return {
    id,
    bet_type,
    entry: horse.id,
    amount,
    odds: (bet_type === 'win' ? horse.win_odds : horse.place_odds)!,
    status: 'pending',
    payout: null,
    created_at: '2026-12-10T17:41:00.000Z',
  }
}

// A fake racing server: POST opens races 12, 13, …; GET reads them back (404 for unknown ids);
// bets take the stake from a fake wallet; a run settles the bets and pays the wallet.
export function racingServer(extra: Handlers = {}) {
  const races = new Map<number, Race>()
  const wallet = { balance: player.balance }
  let nextId = 12
  let nextBet = 1

  const api = fakeApi({
    loggedIn: true,
    handlers: {
      '/api/wallet': () => json({ balance: wallet.balance }),
      '/api/racing/races': (init) => {
        if (init?.method !== 'POST') return json({ detail: 'Method not allowed.' }, 405)
        const race = makeRace({ id: nextId++ })
        races.set(race.id, race)
        return json(race, 201)
      },
      ...extra,
    },
  })

  // fakeApi answers by exact URL; race ids are in the path, so those URLs are matched here.
  const routed = api.fetchMock.getMockImplementation()!
  api.fetchMock.mockImplementation(async (input, init) => {
    const url = String(input)
    const match = /^\/api\/racing\/races\/(\d+)(\/bets|\/run)?$/.exec(url)
    if (!match || extra[url]) return routed(input, init)

    const race = races.get(Number(match[1]))
    if (!race) return json({ detail: 'Not found.' }, 404)
    if (!match[2]) return json(race)
    if (race.status !== 'open') return json({ detail: 'This race has already been run.' }, 409)

    if (match[2] === '/run') {
      const finished = runFakeRace(race)
      wallet.balance += finished.bets.reduce((sum, bet) => sum + (bet.payout ?? 0), 0)
      races.set(race.id, finished)
      return json(finished)
    }

    const body = JSON.parse(String(init?.body)) as { bet_type: BetType; entry: number; amount: number }
    if (body.amount > wallet.balance) return json({ amount: ['Za mało żetonów.'] }, 400)
    if (body.amount < 10 || body.amount > 1000) return json({ amount: ['The stake must be between 10 and 1000 chips.'] }, 400)
    const lane = race.entries.findIndex((item) => item.id === body.entry) + 1
    if (lane === 0) return json({ entry: ['This horse is not in the race.'] }, 400)
    const bet = makeBet(race, lane, body.bet_type, body.amount, nextBet++)
    wallet.balance -= bet.amount
    races.set(race.id, { ...race, bets: [...race.bets, bet] })
    return json({ ...bet, balance: wallet.balance }, 201)
  })

  return { ...api, races, wallet }
}
