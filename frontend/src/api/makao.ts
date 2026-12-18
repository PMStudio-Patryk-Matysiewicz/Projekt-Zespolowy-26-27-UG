import { api } from './client'

// Contract: docs/api/makao.yaml. The game is MakaoGame.view_for('player') plus a few fields of
// GAME_SESSION: the player sees their own hand and only the number of cards of the others.
//
// - One open game per player, against 1-3 bots (EASY, MEDIUM or HARD). The entry fee is taken when the
//   game starts; every bot puts in the same fee, so the pool is fee * (bots + 1) and the winner
//   takes all of it.
// - Bots play on the server: the answer to the player's move already has the moves of the bots
//   that came after it, so the page only shows the result and never moves for a bot.
// - A finished game stays open (phase 'finished', with `result`) until the player leaves it or
//   starts a new one.

// Card code from the engine: rank + suit, e.g. '5H', '10S', 'QD'.
export type CardCode = string

export type MakaoPhase = 'playing' | 'finished'
export type MakaoDifficulty = 'easy' | 'medium' | 'hard'

export type MakaoPlayer = {
  id: string // 'player' is the logged-in player; 'bot-1', 'bot-2', 'bot-3' are bots, in turn order
  cards: number // cards in hand
}

// A jack demands a rank (5-10) for one round of turns, an ace demands a suit (C, D, H or S).
export type MakaoDemand = {
  kind: 'rank' | 'suit'
  value: string
  turns_left?: number // rank demands only
}

export type MakaoActions = {
  play: CardCode[] // cards that may start a play now; empty when it is not the player's turn
  draw: boolean
  wait: boolean // true when a 4 was played on the player
}

export type MakaoLogAction = 'play' | 'draw' | 'wait' | 'waits' | 'makao' | 'forgot-makao' | 'win'

export type MakaoLogEntry = {
  player: string
  action: MakaoLogAction
  cards?: CardCode[]
  demand?: string
  count?: number // cards drawn
  turns?: number // turns waited
}

export type MakaoResult = {
  won: boolean
  payout: number // the whole pool for the winner, otherwise 0
  net: number // payout - fee
}

export type MakaoGame = {
  id: number // GAME_SESSION.id
  bot_difficulty: MakaoDifficulty
  fee: number
  pool: number // fee * (bots + 1)
  balance: number // the player's wallet after the last action, so the page needs no extra request
  phase: MakaoPhase
  players: MakaoPlayer[] // in turn order
  hand: CardCode[]
  top: CardCode // the top card of the discard pile
  pile: number // cards left in the draw pile
  turn: string | null // who moves; null when the game is over
  penalty: number // cards the next draw takes; 0 when nothing is pending
  skip: number // turns the player has to wait because of 4s
  demand: MakaoDemand | null
  actions: MakaoActions
  winner: string | null
  log: MakaoLogEntry[] // the last moves, oldest first
  result: MakaoResult | null
}

export const PLAYER = 'player'
export const MIN_FEE = 100
export const MAX_FEE = 1000
export const MIN_BOTS = 1
export const MAX_BOTS = 3

// The player's open game, or 404 when there is none. Loading it again restores the game after a
// page refresh (the state lives in GAME_SESSION.state on the server).
export function getGame(): Promise<MakaoGame> {
  return api.get('/api/makao/game')
}

export type StartGameRequest = {
  fee: number // 100-1000
  bot_count: number // 1-3
  difficulty: MakaoDifficulty
}

// Pays the entry fee and starts a game. 400 { fee | bot_count | difficulty: [...] } for a bad value
// or a balance that is too low, 409 when the player already has a game that is not over.
export function startGame(request: StartGameRequest): Promise<MakaoGame> {
  return api.post('/api/makao/game', request)
}

export type PlayRequest = {
  cards: CardCode[] // one or more cards of one rank, the one that fits the pile first
  demand?: string // jack: a rank from 5 to 10; ace: a suit
  makao: boolean // say Makao when one card is left; forgetting it costs 5 cards
}

// 400 { cards | demand: [...] } when the play is not allowed, 409 when the game is over.
export function playCards(request: PlayRequest): Promise<MakaoGame> {
  return api.post('/api/makao/game/play', request)
}

// Draws the pending penalty, or one card. The turn passes.
export function drawCards(): Promise<MakaoGame> {
  return api.post('/api/makao/game/draw')
}

// Waits out a 4 that was played on the player.
export function waitTurn(): Promise<MakaoGame> {
  return api.post('/api/makao/game/wait')
}

// Closes the game. Leaving a game that is not over loses the entry fee. 204.
export function leaveGame(): Promise<void> {
  return api.post('/api/makao/game/leave')
}
