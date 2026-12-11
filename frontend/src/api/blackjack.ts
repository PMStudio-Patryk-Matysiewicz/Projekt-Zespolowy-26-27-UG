import { api } from './client'

// Contract: docs/api/blackjack.yaml. The table is BlackjackGame.view_for(<player's seat>)
// plus a few fields of GAME_SESSION.
//
// BOTS (SCRUM-99), ASSUMED CONTRACT: the backend does not seat bots yet, so this extends the
// contract without breaking it. A table without `bots` is a table where the player sits alone.
// - POST /api/blackjack/table takes { seat, bot_count: 1–4, bot_difficulty: 'easy' | 'medium' };
//   the bots take free seats (the page shows them on the lowest free ones until the table answers).
// - The table has `bot_difficulty` and `bots`: the bots still at the table. Their seats are in
//   `seats` and their hands in `hands`, like the player's.
// - Bots act on the server, in seat order: the answer to the bet already has the moves of the bots
//   before the player, the answer to the player's last move has those after the player, the dealer
//   and the settlement. The page only shows the result; it never moves for a bot.
// - A bot's chips live in GAME_SESSION.state. A bot without chips leaves: it is no longer in
//   `bots` or `seats`, and its seat is free.

// Card code from the engine (Card.code): rank + suit, e.g. '10H', 'AS', 'QD'. null = face down.
export type CardCode = string

export type Phase = 'betting' | 'player_turns' | 'settled'
export type Action = 'hit' | 'stand' | 'double' | 'split'
export type HandResult = 'win' | 'loss' | 'push' | 'blackjack'

export type HandView = {
  cards: CardCode[]
  total: number
  soft: boolean
  bet: number // chips on this hand, doubled after a double
  doubled: boolean
  result: HandResult | null // set when the round is settled
  payout: number | null // chips returned for this hand, stake included (0 = lost)
}

export type BlackjackTable = {
  id: number // GAME_SESSION.id
  seat: number // the player's seat, 1–5; String(seat) is the key in `seats`, `hands` and `turn`
  min_bet: number // 10
  max_bet: number // 1000
  balance: number // the player's wallet after the last action, so the page needs no extra request
  // --- view_for(seat) ---
  phase: Phase
  round_no: number
  seats: string[] // seats taking part, in playing order
  turn: { seat: string; hand: number } | null
  actions: Action[] // what the player may do now
  dealer: { cards: (CardCode | null)[]; total: number } // hole card null until settled
  hands: Record<string, HandView[]>
  shoe: { remaining: number; reshuffled: boolean }
  // --- bots (assumed, see above); missing = no bots ---
  bot_difficulty?: BotDifficulty | null
  bots?: Bot[]
}

export type BotDifficulty = 'easy' | 'medium'

export type Bot = {
  seat: string // key in `seats` and `hands`
  name: string // e.g. 'Bot Ada'
  chips: number // the bot's chips after its bet, kept in GAME_SESSION.state
  // The bot's stake. In the betting phase: the stake it has already chosen for the next round
  // (MEDIUM from the Hi-Lo true count), shown before the player bets; null when not chosen yet.
  // During and after a round the stake is in the bot's hands, like the player's.
  bet: number | null
}

export const SEATS = [1, 2, 3, 4, 5] as const
export const MAX_BOTS = SEATS.length - 1
export const SHOE_CARDS = 6 * 52
export const SHUFFLE_AT = 0.75 // cut card at ~75% of the shoe

// The player's open table, or 404 when there is none. Loading it again restores the table
// after a page refresh (the state lives in GAME_SESSION.state on the server).
export function getTable(): Promise<BlackjackTable> {
  return api.get('/api/blackjack/table')
}

export type OpenTableRequest = {
  seat: number
  bot_count: number // 1–4
  bot_difficulty: BotDifficulty
}

// Opens a table with bots. 400 { seat | bot_count | bot_difficulty: [...] } for a bad value.
export function openTable(request: OpenTableRequest): Promise<BlackjackTable> {
  return api.post('/api/blackjack/table', request)
}

// Bets and deals a new round; the stake is taken from the wallet.
// 400 { amount: [...] } when the amount is outside min_bet–max_bet or above the balance.
export function placeBet(amount: number): Promise<BlackjackTable> {
  return api.post('/api/blackjack/table/bet', { amount })
}

// hit / stand / double / split on the hand whose turn it is. Double and split take
// another stake from the wallet.
export function playAction(action: Action, hand: number): Promise<BlackjackTable> {
  return api.post(`/api/blackjack/table/${action}`, { hand })
}

// Closes the table (between rounds). 204.
export function leaveTable(): Promise<void> {
  return api.post('/api/blackjack/table/leave')
}
