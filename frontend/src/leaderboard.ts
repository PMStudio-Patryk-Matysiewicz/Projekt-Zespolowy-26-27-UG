import type { LeaderboardEntry } from './api/leaderboard'

// Places shown on the podium above the table.
export const PODIUM_SIZE = 3

// Two letters for the avatar: "marta.w" -> "MW", "Ania Kowalska" -> "AK", "Wojtek" -> "WO".
// Words that start with a digit are skipped when there is a choice: "Tester 11" -> "TE".
export function initials(name: string): string {
  const all = name.split(/[\s._\-@]+/).filter(Boolean)
  const lettered = all.filter((word) => /^\p{L}/u.test(word))
  const words = lettered.length > 0 ? lettered : all
  const letters = words.length > 1 ? words[0][0] + words[1][0] : (words[0] ?? '?').slice(0, 2)
  return letters.toUpperCase()
}

// The best three go on the podium, the rest into the table.
export function splitLeaderboard(entries: LeaderboardEntry[]) {
  return { podium: entries.slice(0, PODIUM_SIZE), rest: entries.slice(PODIUM_SIZE) }
}
