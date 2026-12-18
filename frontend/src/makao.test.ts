import { describe, expect, it } from 'vitest'

import { canSelect, cardsCount, isBattleCard, logLine, playNeeds, playerName, poolFor, statusLine, validateFee } from './makao'
import { makeGame } from './test/makaoApi'

describe('validateFee', () => {
  it('accepts a fee in range that the balance covers', () => {
    expect(validateFee(100, 5000)).toBeUndefined()
    expect(validateFee(1000, 1000)).toBeUndefined()
  })

  it('explains the limits and the balance', () => {
    expect(validateFee(50, 5000)).toMatch(/Minimalne wpisowe/)
    expect(validateFee(1500, 5000)).toMatch(/Maksymalne wpisowe/)
    expect(validateFee(500, 300)).toMatch(/Masz tylko 300/)
    expect(validateFee(Number.NaN, 5000)).toMatch(/Minimalne wpisowe/)
    expect(validateFee(150.5, 5000)).toMatch(/Minimalne wpisowe/)
  })

  it('skips the balance check while the wallet is loading', () => {
    expect(validateFee(500, undefined)).toBeUndefined()
  })
})

describe('names and counts', () => {
  it('names the players', () => {
    expect(playerName('player')).toBe('Ty')
    expect(playerName('bot-2')).toBe('Bot 2')
  })

  it('declines the word card', () => {
    expect([1, 2, 4, 5, 12, 22, 25].map(cardsCount)).toEqual(['1 karta', '2 karty', '4 karty', '5 kart', '12 kart', '22 karty', '25 kart'])
  })

  it('adds up the pool', () => {
    expect(poolFor(100, 1)).toBe(200)
    expect(poolFor(250, 3)).toBe(1000)
  })
})

describe('battle cards', () => {
  it('knows the 2, 3 and the kings of hearts and spades', () => {
    expect(['2C', '3D', 'KH', 'KS'].every(isBattleCard)).toBe(true)
    expect(['KD', 'KC', '4H', '10S', 'AS'].some(isBattleCard)).toBe(false)
  })
})

describe('canSelect', () => {
  const game = makeGame()

  it('lets the first card be one the server allows', () => {
    expect(canSelect(game, [], '5H')).toBe(true)
    expect(canSelect(game, [], '4D')).toBe(false)
  })

  it('adds cards of the same rank only', () => {
    const stacked = makeGame({ hand: ['5H', '5D', '9H'], actions: { play: ['5H', '9H'], draw: true, wait: false } })
    expect(canSelect(stacked, ['5H'], '5D')).toBe(true)
    expect(canSelect(stacked, ['5H'], '9H')).toBe(false)
  })

  it('adds only battle cards of the rank under a penalty', () => {
    const penalty = makeGame({ hand: ['2C', '2D', '3C'], penalty: 2, actions: { play: ['2C', '2D', '3C'], draw: true, wait: false } })
    expect(canSelect(penalty, ['2C'], '2D')).toBe(true)
    expect(canSelect(penalty, ['2C'], '3C')).toBe(false)
  })

  it('selects nothing when it is not the player turn', () => {
    expect(canSelect(makeGame({ turn: 'bot-1' }), [], '5H')).toBe(false)
    expect(canSelect(makeGame({ phase: 'finished', turn: null }), [], '5H')).toBe(false)
  })
})

describe('playNeeds', () => {
  const game = makeGame({ hand: ['JS', 'AH', '5D', '6D'] })

  it('asks for a rank after a jack and a suit after an ace', () => {
    expect(playNeeds(game, ['JS']).demand).toBe('rank')
    expect(playNeeds(game, ['AH']).demand).toBe('suit')
    expect(playNeeds(game, ['5D']).demand).toBeNull()
  })

  it('needs no demand when the card is the last one', () => {
    expect(playNeeds(makeGame({ hand: ['JS'] }), ['JS']).demand).toBeNull()
  })

  it('says Makao when exactly one card stays in hand', () => {
    expect(playNeeds(makeGame({ hand: ['5D', '6D'] }), ['5D']).makao).toBe(true)
    expect(playNeeds(game, ['5D']).makao).toBe(false)
    expect(playNeeds(makeGame({ hand: ['5D'] }), ['5D']).makao).toBe(false)
  })
})

describe('statusLine', () => {
  it('describes what the player has to do', () => {
    expect(statusLine(makeGame())).toBe('Twój ruch')
    expect(statusLine(makeGame({ turn: 'bot-1' }))).toBe('Ruch: Bot 1')
    expect(statusLine(makeGame({ penalty: 5 }))).toMatch(/dobierasz 5 kart/)
    expect(statusLine(makeGame({ demand: { kind: 'rank', value: '7', turns_left: 2 } }))).toMatch(/figura 7/)
    expect(statusLine(makeGame({ demand: { kind: 'suit', value: 'S' } }))).toMatch(/♠ pik/)
    expect(statusLine(makeGame({ phase: 'finished', turn: null, winner: 'bot-2' }))).toBe('Bot 2 wygrywa partię.')
    expect(statusLine(makeGame({ phase: 'finished', turn: null, winner: 'player' }))).toBe('Wygrałeś partię!')
  })
})

describe('logLine', () => {
  it('writes the moves of the player and of the bots', () => {
    expect(logLine({ player: 'player', action: 'play', cards: ['5H'] })).toBe('Zagrywasz 5♥')
    expect(logLine({ player: 'bot-1', action: 'play', cards: ['JS'], demand: '7' })).toBe('Bot 1 zagrywa J♠ i żąda figury 7')
    expect(logLine({ player: 'bot-2', action: 'play', cards: ['AD'], demand: 'H' })).toBe('Bot 2 zagrywa A♦ i żąda koloru ♥ kier')
    expect(logLine({ player: 'bot-1', action: 'draw', count: 3 })).toBe('Bot 1 dobiera 3 karty')
    expect(logLine({ player: 'player', action: 'wait' })).toBe('Czekasz na czwórkę')
    expect(logLine({ player: 'bot-2', action: 'forgot-makao' })).toBe('Bot 2 zapomniał o Makao i dobiera 5 kart')
    expect(logLine({ player: 'bot-1', action: 'win' })).toBe('Bot 1 wygrywa partię')
  })
})
