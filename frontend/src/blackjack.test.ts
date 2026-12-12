import { describe, expect, it } from 'vitest'

import type { HandView } from './api/blackjack'
import {
  answerResultDelay,
  cardKey,
  DEAL_STEP,
  dealerCardKey,
  discardDuration,
  handTotal,
  lastBaseBet,
  resultDelay,
  roundSummary,
  scheduleDeal,
  shoeDealt,
  validateBet,
  type DealSchedule,
} from './blackjack'
import { hand as tableHand, makeTable } from './test/blackjackApi'

const limits = { min_bet: 10, max_bet: 1000, balance: 5000 }

function hand(bet: number, payout: number | null, extra: Partial<HandView> = {}): HandView {
  return { cards: [], total: 0, soft: false, bet, doubled: false, result: null, payout, ...extra }
}

describe('validateBet', () => {
  it('accepts 10 to 1000 chips', () => {
    expect(validateBet(10, limits)).toBeUndefined()
    expect(validateBet(150, limits)).toBeUndefined()
    expect(validateBet(1000, limits)).toBeUndefined()
  })

  it('rejects other amounts', () => {
    expect(validateBet(0, limits)).toBe('Minimalna stawka to 10 żetonów.')
    expect(validateBet(9, limits)).toBe('Minimalna stawka to 10 żetonów.')
    expect(validateBet(10.5, limits)).toBe('Minimalna stawka to 10 żetonów.')
    expect(validateBet(1001, limits)).toMatch(/^Maksymalna stawka to 1\s000 żetonów\.$/)
  })

  it('rejects more than the balance', () => {
    expect(validateBet(500, { ...limits, balance: 499 })).toBe('Masz tylko 499 żetonów.')
  })
})

describe('round helpers', () => {
  it('sums up a settled round', () => {
    expect(roundSummary([hand(100, 200)])).toBe('Wygrywasz 100 żetonów')
    expect(roundSummary([hand(100, 250)])).toBe('Wygrywasz 150 żetonów') // blackjack 3:2
    expect(roundSummary([hand(200, 0, { doubled: true })])).toBe('Przegrywasz 200 żetonów')
    expect(roundSummary([hand(100, 100)])).toBe('Remis — stawka wraca do Ciebie')
    expect(roundSummary([hand(100, 200), hand(100, 0)])).toBe('Remis — stawka wraca do Ciebie') // split
  })

  it('shows a soft total as both values', () => {
    expect(handTotal({ total: 17, soft: true })).toBe('7/17')
    expect(handTotal({ total: 17, soft: false })).toBe('17')
  })

  it('repeats the last bet without the double', () => {
    expect(lastBaseBet(makeTable())).toBeUndefined()
    expect(lastBaseBet(makeTable({ hands: { '3': [hand(300, 0, { doubled: true })] } }))).toBe(150)
  })

  it('tells how much of the shoe is dealt', () => {
    expect(shoeDealt(makeTable({ shoe: { remaining: 312, reshuffled: false } }))).toBe(0)
    expect(shoeDealt(makeTable({ shoe: { remaining: 78, reshuffled: false } }))).toBe(0.75)
  })
})

describe('dealing animation timing', () => {
  // The order in which the cards of one schedule land, as "seat:hand:index:card" keys.
  const landingOrder = (schedule: DealSchedule) =>
    Object.entries(schedule.delays)
      .sort(([, a], [, b]) => a - b)
      .map(([key]) => key)

  // Seats 1 and 2: bots before the player, seat 3: the player, seat 5: a bot after the player.
  const dealt = makeTable({
    phase: 'player_turns',
    round_no: 4,
    seats: ['1', '2', '3', '5'],
    turn: { seat: '3', hand: 0 },
    dealer: { cards: ['9S', null], total: 9 },
    hands: {
      '1': [tableHand(['10C', '9D'], 19, 10)],
      '2': [tableHand(['5S', '3C', 'KD'], 18, 10)], // Bot 2 has already hit
      '3': [tableHand(['7H', '4D'], 11, 100)],
      '5': [tableHand(['KH', '6C'], 16, 10)],
    },
  })

  it('deals the opening cards round the table: dealer, every seat from the left, twice', () => {
    expect(landingOrder(scheduleDeal(dealt))).toEqual([
      cardKey('dealer', 0, 0, '9S'),
      cardKey('1', 0, 0, '10C'),
      cardKey('2', 0, 0, '5S'),
      cardKey('3', 0, 0, '7H'),
      cardKey('5', 0, 0, 'KH'),
      dealerCardKey(1, null),
      cardKey('1', 0, 1, '9D'),
      cardKey('2', 0, 1, '3C'),
      cardKey('3', 0, 1, '4D'),
      cardKey('5', 0, 1, '6C'),
      // then the moves of the bots before the player
      cardKey('2', 0, 2, 'KD'),
    ])
    const delays = scheduleDeal(dealt).delays
    expect(delays[cardKey('dealer', 0, 0, '9S')]).toBe(0)
    expect(delays[cardKey('1', 0, 0, '10C')]).toBe(DEAL_STEP)
    expect(delays[cardKey('5', 0, 1, '6C')]).toBe(9 * DEAL_STEP)
  })

  it('works with any number of seats', () => {
    for (const seats of [['3'], ['1', '3'], ['1', '2', '3', '4', '5']]) {
      const table = makeTable({
        phase: 'player_turns',
        round_no: 1,
        seats,
        dealer: { cards: ['9S', null], total: 9 },
        hands: Object.fromEntries(seats.map((seat) => [seat, [tableHand([`${seat}H`, `${seat}C`], 2 * Number(seat), 10)]])),
      })

      const order = landingOrder(scheduleDeal(table))

      expect(order).toEqual([
        cardKey('dealer', 0, 0, '9S'),
        ...seats.map((seat) => cardKey(seat, 0, 0, `${seat}H`)),
        dealerCardKey(1, null),
        ...seats.map((seat) => cardKey(seat, 0, 1, `${seat}C`)),
      ])
    }
  })

  it('gives the two opening cards of a bot that split to its two hands', () => {
    const table = makeTable({
      phase: 'player_turns',
      round_no: 2,
      seats: ['1', '3'],
      dealer: { cards: ['9S', null], total: 9 },
      hands: { '1': [tableHand(['8S', '2D'], 10, 10), tableHand(['8C', 'AH'], 19, 10)], '3': [tableHand(['7H', '4D'], 11, 100)] },
    })

    expect(landingOrder(scheduleDeal(table))).toEqual([
      cardKey('dealer', 0, 0, '9S'),
      cardKey('1', 0, 0, '8S'),
      cardKey('3', 0, 0, '7H'),
      dealerCardKey(1, null),
      cardKey('1', 1, 0, '8C'),
      cardKey('3', 0, 1, '4D'),
      cardKey('1', 0, 1, '2D'),
      cardKey('1', 1, 1, 'AH'),
    ])
  })

  it('keeps the cards already dealt and deals only the new ones: player, bots after, then the dealer', () => {
    const opening = scheduleDeal(dealt)
    const settled = makeTable({
      ...dealt,
      phase: 'settled',
      turn: null,
      dealer: { cards: ['9S', '7C', '2H'], total: 18 },
      hands: { ...dealt.hands, '3': [tableHand(['7H', '4D', '9C'], 20, 100)], '5': [tableHand(['KH', '6C', '3D'], 19, 10)] },
    })

    const next = scheduleDeal(settled, opening)

    for (const [key, delay] of Object.entries(opening.delays)) {
      if (key !== dealerCardKey(1, null)) expect(next.delays[key]).toBe(delay)
    }
    const fresh = Object.keys(next.delays).filter((key) => !(key in opening.delays))
    expect(fresh.sort((a, b) => next.delays[a] - next.delays[b])).toEqual([
      cardKey('3', 0, 2, '9C'),
      cardKey('5', 0, 2, '3D'),
      dealerCardKey(1, '7C'),
      dealerCardKey(2, '2H'),
    ])
    expect(next.delays[cardKey('3', 0, 2, '9C')]).toBe(0)
    expect(resultDelay(next)).toBeGreaterThan(next.delays[dealerCardKey(2, '2H')])
  })

  it('shows a card drawn by the player at once', () => {
    const hit = makeTable({ ...dealt, hands: { ...dealt.hands, '3': [tableHand(['7H', '4D', '2S'], 13, 100)] } })

    const next = scheduleDeal(hit, scheduleDeal(dealt))

    expect(next.delays[cardKey('3', 0, 2, '2S')]).toBe(0)
  })

  it('starts the opening deal again in a new round', () => {
    const nextRound = makeTable({ ...dealt, round_no: 5 })

    expect(scheduleDeal(nextRound, scheduleDeal(dealt)).delays).toEqual(scheduleDeal(dealt).delays)
  })

  it('holds the result until the new cards of the answer have landed', () => {
    const settled = makeTable({ ...dealt, phase: 'settled', dealer: { cards: ['9S', '7C', '2H'], total: 18 } })

    expect(answerResultDelay(dealt, settled)).toBe(resultDelay(scheduleDeal(settled, scheduleDeal(dealt))))
    expect(answerResultDelay(dealt, dealt)).toBeGreaterThan(0)
  })
})

describe('discard animation timing', () => {
  it('waits longer when more cards have to fly to the discard tray', () => {
    expect(discardDuration(4)).toBeGreaterThan(discardDuration(2))
    expect(discardDuration(1)).toBeGreaterThan(0)
  })
})
