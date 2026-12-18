import { describe, expect, it } from 'vitest'

import type { HistoryEntry } from './api/history'
import { entryDetails, entryTitle, historyFilters } from './history'

const makao: HistoryEntry = {
  game: 'makao',
  id: 5,
  played_at: '2026-12-18T12:00:00Z',
  stake: 100,
  payout: 300,
  result: 'win',
  details: { session_id: 31, round_no: 1 },
}

describe('history of a Makao game', () => {
  it('names the game and the session', () => {
    expect(entryTitle(makao)).toBe('Makao')
    expect(entryDetails(makao)).toBe('Partia #31')
  })

  it('has its own filter with an empty-state text', () => {
    const filter = historyFilters.find((f) => f.id === 'makao')
    expect(filter?.label).toBe('Makao')
    expect(filter?.empty).toMatch(/partii Makao/)
  })
})
