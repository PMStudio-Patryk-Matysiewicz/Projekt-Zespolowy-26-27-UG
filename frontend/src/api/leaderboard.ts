import { api } from './client'

// One row of GET /api/leaderboard (leaderboard.LeaderboardEntrySerializer).
export type LeaderboardEntry = {
  rank: number // place on the list, starting at 1
  display_name: string // the player's display name, or the username if none is set
  balance: number // chips on the wallet
  is_current_player: boolean // true only for the logged-in player; always false for a guest
}

// Players on the list (leaderboard.services.TOP_LIMIT).
export const LEADERBOARD_SIZE = 20

// GET /api/leaderboard -> the top 20 players by balance, best first. Public: no login needed.
// A logged-in player outside the top 20 is not added to the list.
export function getLeaderboard(): Promise<LeaderboardEntry[]> {
  return api.get<LeaderboardEntry[]>('/api/leaderboard')
}
