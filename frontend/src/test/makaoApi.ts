import type { MakaoGame } from '../api/makao'
import { fakeApi, json, type Handlers } from './fakeApi'

export function makeGame(overrides: Partial<MakaoGame> = {}): MakaoGame {
  return {
    id: 77,
    bot_difficulty: 'medium',
    fee: 100,
    pool: 300,
    balance: 12350,
    phase: 'playing',
    players: [
      { id: 'player', cards: 4 },
      { id: 'bot-1', cards: 5 },
      { id: 'bot-2', cards: 5 },
    ],
    hand: ['5H', '9H', 'JS', '4D'],
    top: '7H',
    pile: 30,
    turn: 'player',
    penalty: 0,
    skip: 0,
    demand: null,
    actions: { play: ['5H', '9H', 'JS'], draw: true, wait: false },
    winner: null,
    log: [{ player: 'bot-2', action: 'play', cards: ['7H'] }],
    result: null,
    ...overrides,
  }
}

const body = (init?: RequestInit) => JSON.parse(String(init?.body ?? '{}'))

// A fake Makao server. It keeps one game like GAME_SESSION does, so rendering the page again
// behaves like a refresh. Playing a card takes it from the hand and puts it on the pile; the bots
// never move (their answer is not what these tests are about). Playing the last card wins the
// game and pays the pool.
export function makaoServer(initial: MakaoGame | null, extra: Handlers = {}) {
  const server = { game: initial }

  const api = fakeApi({
    loggedIn: true,
    handlers: {
      '/api/makao/game': (init) => {
        if (init?.method === 'POST') {
          const { fee, bot_count: botCount, difficulty } = body(init)
          if (fee < 100 || fee > 1000) return json({ fee: ['Wpisowe musi wynosić od 100 do 1000 żetonów.'] }, 400)
          if (server.game && server.game.phase === 'playing') return json({ detail: 'A game is already open.' }, 409)
          server.game = makeGame({
            fee,
            pool: fee * (botCount + 1),
            bot_difficulty: difficulty,
            balance: 12450 - fee,
            players: [
              { id: 'player', cards: 5 },
              ...Array.from({ length: botCount }, (_, i) => ({ id: `bot-${i + 1}`, cards: 5 })),
            ],
          })
          return json(server.game, 201)
        }
        return server.game ? json(server.game) : json({ detail: 'No open makao game.' }, 404)
      },
      '/api/makao/game/play': (init) => {
        const g = server.game!
        const { cards } = body(init) as { cards: string[] }
        if (!cards.every((c) => g.actions.play.includes(c) || cards.length > 1)) {
          return json({ cards: ['Tej karty nie można teraz zagrać.'] }, 400)
        }
        const hand = g.hand.filter((c) => !cards.includes(c))
        const won = hand.length === 0
        server.game = {
          ...g,
          hand,
          top: cards[0],
          players: g.players.map((p) => (p.id === 'player' ? { ...p, cards: hand.length } : p)),
          actions: { play: hand, draw: true, wait: false },
          log: [...g.log, { player: 'player', action: 'play', cards }],
          ...(won
            ? {
                phase: 'finished' as const,
                turn: null,
                winner: 'player',
                balance: g.balance + g.pool,
                result: { won: true, payout: g.pool, net: g.pool - g.fee },
              }
            : {}),
        }
        return json(server.game)
      },
      '/api/makao/game/draw': () => {
        const g = server.game!
        const count = g.penalty || 1
        const hand = [...g.hand, ...Array.from({ length: count }, (_, i) => `${2 + i}C`)]
        server.game = {
          ...g,
          hand,
          penalty: 0,
          players: g.players.map((p) => (p.id === 'player' ? { ...p, cards: hand.length } : p)),
          log: [...g.log, { player: 'player', action: 'draw', count }],
        }
        return json(server.game)
      },
      '/api/makao/game/wait': () => {
        const g = server.game!
        server.game = { ...g, skip: 0, actions: { play: [], draw: false, wait: false }, turn: 'bot-1' }
        return json(server.game)
      },
      '/api/makao/game/leave': () => {
        server.game = null
        return new Response(null, { status: 204 })
      },
      ...extra,
    },
  })

  return { ...api, server }
}
