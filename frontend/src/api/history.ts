import { api } from './client'

// Games in the history (games.services.GAMES).
export type HistoryGame = 'blackjack' | 'makao' | 'racing'

export type HistoryResult = 'win' | 'loss' | 'push' | 'blackjack'

type CommonFields = {
  id: number // GameRound id for blackjack and makao, Bet id for racing
  played_at: string // ISO 8601: when the round was settled or the race was run
  stake: number // chips staked, double and split included
  payout: number // chips returned, stake included; 0 = lost
  result: HistoryResult // racing has only win and loss
}

export type BlackjackHistoryEntry = CommonFields & {
  game: 'blackjack'
  details: { session_id: number; round_no: number }
}

// A whole makao game is one round: stake = the entry fee, payout = the pool or 0.
export type MakaoHistoryEntry = CommonFields & {
  game: 'makao'
  details: { session_id: number; round_no: number }
}

export type RaceHistoryEntry = CommonFields & {
  game: 'racing'
  details: { race_id: number; bet_type: 'win' | 'place'; horse: string | null; odds: number }
}

// One row of GET /api/history (games.HistoryEntrySerializer).
export type HistoryEntry = BlackjackHistoryEntry | MakaoHistoryEntry | RaceHistoryEntry

// Totals of the whole history, or of one game when `game` is set (games.HistorySummarySerializer).
export type HistorySummary = {
  games: number
  wins: number // blackjack counts as a win
  win_rate: number // wins / games, 0–1
  staked: number
  paid_out: number // stakes included
  net: number // paid_out - staked
}

export type HistoryPage = {
  summary: HistorySummary
  count: number // entries on all pages
  next: string | null
  previous: string | null
  results: HistoryEntry[]
}

// Entries per page (games.views.HistoryPagination.page_size).
export const HISTORY_PAGE_SIZE = 20

type HistoryQuery = { game?: HistoryGame; page?: number; pageSize?: number }

// GET /api/history?game=…&page=…&page_size=… -> the logged-in player's settled Blackjack rounds,
// Makao games and race bets, newest first. A page past the last one answers 404. page_size: 1–100, default 20.
export function getHistory({ game, page = 1, pageSize }: HistoryQuery = {}): Promise<HistoryPage> {
  const params = new URLSearchParams()
  if (game) params.set('game', game)
  params.set('page', String(page))
  if (pageSize) params.set('page_size', String(pageSize))
  return api.get<HistoryPage>(`/api/history?${params}`)
}
