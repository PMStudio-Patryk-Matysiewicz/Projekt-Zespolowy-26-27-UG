import type { BlackjackTable, BotDifficulty, HandResult, HandView } from '../api/blackjack'
import { botSeatsFor } from '../blackjack'
import { fakeApi, json, type Handlers } from './fakeApi'

export function makeTable(overrides: Partial<BlackjackTable> = {}): BlackjackTable {
  return {
    id: 418,
    seat: 3,
    min_bet: 10,
    max_bet: 1000,
    balance: 12450,
    bot_difficulty: null,
    bots: {},
    phase: 'betting',
    round_no: 0,
    seats: ['3'],
    turn: null,
    actions: [],
    dealer: { cards: [], total: 0 },
    hands: {},
    shoe: { remaining: 312, reshuffled: false },
    ...overrides,
  }
}

const body = (init?: RequestInit) => JSON.parse(String(init?.body ?? '{}'))

export function hand(cards: string[], total: number, bet: number, extra: Partial<HandView> = {}): HandView {
  return { cards, total, soft: false, bet, doubled: false, result: null, payout: null, ...extra }
}

// --- bots ----------------------------------------------------------------------------------
// Bots from the left (Bot 1, Bot 2…) always get the same cards and stakes, so tests know what to
// expect. Against the dealer's 17: Bot 1 (19) wins, Bot 2 (16) loses, Bot 3 (17) pushes, Bot 4 (13) loses.

const BOTS = [
  { cards: ['10C', '9D'], total: 19, medium: 30 },
  { cards: ['8S', '8C'], total: 16, medium: 10 },
  { cards: ['7D', 'QS'], total: 17, medium: 20 },
  { cards: ['KH', '3C'], total: 13, medium: 10 },
] as const

export const BOT_CHIPS = 1000 // like the real server

// The bots of a new table, as the server sends them: by seat, on the lowest free seats.
export function makeBots(seat: number, count: number): BlackjackTable['bots'] {
  return Object.fromEntries(botSeatsFor(seat, count).map((botSeat) => [String(botSeat), { chips: BOT_CHIPS }]))
}

// Seats of the bots from the left; index = which BOTS entry plays there.
const botSeatsOf = (t: BlackjackTable) => Object.keys(t.bots).sort((a, b) => Number(a) - Number(b))

function botBet(index: number, difficulty: BotDifficulty | null) {
  return difficulty === 'medium' ? BOTS[index].medium : 10
}

function botResult(total: number): { result: HandResult; factor: number } {
  if (total > 17) return { result: 'win', factor: 2 }
  if (total === 17) return { result: 'push', factor: 1 }
  return { result: 'loss', factor: 0 }
}

// A fake blackjack server with a fixed deal: the player gets 10♥ 6♠ (16), the dealer 9♣ + hole card.
// Hit draws 5♦ (21) and wins; stand loses to the dealer's 17. Bots (if any) play around the player
// as the real server does: the answer to the bet has them all with two cards and their stakes in
// their hands; the settlement adds their results and pays their chips. Like GAME_SESSION, the table
// lives on the "server", so rendering the page again behaves like a refresh.
export function blackjackServer(initial: BlackjackTable | null, extra: Handlers = {}) {
  const server = { table: initial }
  const seatKey = () => String(server.table!.seat)

  function settle(cards: string[], total: number, result: 'win' | 'loss') {
    const t = server.table!
    const [mine] = t.hands[seatKey()]
    const payout = result === 'win' ? mine.bet * 2 : 0
    const hands: Record<string, HandView[]> = { [seatKey()]: [hand(cards, total, mine.bet, { result, payout })] }
    const bots: BlackjackTable['bots'] = {}
    for (const seat of botSeatsOf(t)) {
      const [botHand] = t.hands[seat]
      const { result: botOutcome, factor } = botResult(botHand.total)
      hands[seat] = [{ ...botHand, result: botOutcome, payout: botHand.bet * factor }]
      bots[seat] = { chips: t.bots[seat].chips + botHand.bet * factor }
    }
    server.table = {
      ...t,
      phase: 'settled',
      turn: null,
      actions: [],
      balance: t.balance + payout,
      dealer: { cards: ['9C', '8D'], total: 17 },
      hands,
      bots,
    }
    return json(server.table)
  }

  const api = fakeApi({
    loggedIn: true,
    handlers: {
      '/api/blackjack/table': (init) => {
        if (init?.method === 'POST') {
          const { seat, bot_count: botCount = 0, difficulty = 'easy' } = body(init)
          if (![1, 2, 3, 4, 5].includes(seat)) return json({ seat: ['Wybierz miejsce od 1 do 5.'] }, 400)
          if (![0, 1, 2, 3, 4].includes(botCount)) return json({ bot_count: ['Ensure this value is less than or equal to 4.'] }, 400)
          const bots = makeBots(seat, botCount)
          const seats = [String(seat), ...Object.keys(bots)].sort((a, b) => Number(a) - Number(b))
          server.table = makeTable({ seat, seats, bot_difficulty: botCount ? difficulty : null, bots })
          return json(server.table, 201)
        }
        return server.table ? json(server.table) : json({ detail: 'Not found.' }, 404)
      },
      '/api/blackjack/table/bet': (init) => {
        const t = server.table!
        const { amount } = body(init)
        if (!Number.isInteger(amount) || amount < t.min_bet || amount > t.max_bet) {
          return json({ amount: ['Stawka musi wynosić od 10 do 1000 żetonów.'] }, 400)
        }
        if (amount > t.balance) return json({ amount: ['Za mało żetonów.'] }, 400)
        const hands: Record<string, HandView[]> = { [seatKey()]: [hand(['10H', '6S'], 16, amount)] }
        const bots: BlackjackTable['bots'] = {}
        botSeatsOf(t).forEach((seat, index) => {
          const stake = botBet(index, t.bot_difficulty)
          const { cards, total } = BOTS[index]
          hands[seat] = [hand([...cards], total, stake)]
          bots[seat] = { chips: t.bots[seat].chips - stake }
        })
        server.table = {
          ...t,
          phase: 'player_turns',
          round_no: t.round_no + 1,
          balance: t.balance - amount,
          turn: { seat: seatKey(), hand: 0 },
          actions: ['hit', 'stand', 'double'],
          dealer: { cards: ['9C', null], total: 9 },
          hands,
          bots,
          shoe: { remaining: t.shoe.remaining - 4 - 2 * Object.keys(bots).length, reshuffled: false },
        }
        return json(server.table)
      },
      '/api/blackjack/table/hit': () => settle(['10H', '6S', '5D'], 21, 'win'),
      '/api/blackjack/table/stand': () => settle(['10H', '6S'], 16, 'loss'),
      '/api/blackjack/table/leave': () => {
        server.table = null
        return new Response(null, { status: 204 })
      },
      ...extra,
    },
  })

  return { ...api, server }
}
