import { describe, expect, it } from 'vitest'

import { initials, splitLeaderboard } from './leaderboard'

describe('initials', () => {
  it('takes the first letters of two words', () => {
    expect(initials('marta.w')).toBe('MW')
    expect(initials('kasia_l')).toBe('KL')
    expect(initials('Ania Kowalska')).toBe('AK')
    expect(initials('jan-nowak')).toBe('JN')
  })

  it('takes two letters of a single word', () => {
    expect(initials('Wojtek')).toBe('WO')
    expect(initials('x')).toBe('X')
  })

  it('skips words that start with a digit', () => {
    expect(initials('Tester 11')).toBe('TE')
    expect(initials('gracz 2 nowy')).toBe('GN')
    expect(initials('2137')).toBe('21')
  })

  it('copes with an odd name', () => {
    expect(initials('__')).toBe('?')
  })
})

describe('splitLeaderboard', () => {
  it('puts the first three on the podium and the rest in the table', () => {
    const entries = [1, 2, 3, 4, 5].map((rank) => ({ rank, display_name: `g${rank}`, balance: 100, is_current_player: false }))

    const { podium, rest } = splitLeaderboard(entries)

    expect(podium.map((e) => e.rank)).toEqual([1, 2, 3])
    expect(rest.map((e) => e.rank)).toEqual([4, 5])
  })
})
