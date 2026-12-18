import { MAX_FEE, MIN_FEE, PLAYER, type MakaoDifficulty, type MakaoGame, type MakaoLogEntry } from './api/makao'
import { cardShort, parseCard, SUIT_SYMBOLS, type Suit } from './cards'
import { formatChips } from './format'

export const SETUP_PATH = '/gry/makao'
export const GAME_PATH = '/gry/makao/stol'

// --- bots ----------------------------------------------------------------------------------

export const makaoDifficulties: { id: MakaoDifficulty; label: string; description: string; tag: string }[] = [
  {
    id: 'easy',
    label: 'EASY',
    description: 'Gra losową kartą, którą wolno zagrać. Czasem dobiera mimo ruchu i zapomina powiedzieć Makao.',
    tag: 'Losowe ruchy',
  },
  {
    id: 'medium',
    label: 'MEDIUM',
    description: 'Gra, gdy może. Przebija kary, żąda figury i koloru, które ma w ręce, i nie zapomina o Makao.',
    tag: 'Proste reguły',
  },
  {
    id: 'hard',
    label: 'HARD',
    description:
      'Przeszukuje partię (ISMCTS): losuje karty rywali, rozgrywa setki symulacji i wybiera najlepszy ruch. Myśli chwilę dłużej.',
    tag: 'ISMCTS',
  },
]

export function makaoDifficultyLabel(difficulty: MakaoDifficulty): string {
  return makaoDifficulties.find((d) => d.id === difficulty)?.label ?? difficulty.toUpperCase()
}

// "Ty", "Bot 1".
export function playerName(id: string): string {
  if (id === PLAYER) return 'Ty'
  const number = id.replace('bot-', '')
  return `Bot ${number}`
}

// The pool for a fee and a number of bots: every bot puts in the same fee.
export function poolFor(fee: number, botCount: number): number {
  return fee * (botCount + 1)
}

// Checks the entry fee before it is sent. The server checks it again; this only saves a round trip
// and explains the limits. Returns the message to show, or undefined when the fee is fine.
export function validateFee(fee: number, balance: number | undefined): string | undefined {
  if (!Number.isInteger(fee) || fee < MIN_FEE) return `Minimalne wpisowe to ${formatChips(MIN_FEE)} żetonów.`
  if (fee > MAX_FEE) return `Maksymalne wpisowe to ${formatChips(MAX_FEE)} żetonów.`
  if (balance !== undefined && fee > balance) return `Masz tylko ${formatChips(balance)} żetonów.`
  return undefined
}

// --- cards ---------------------------------------------------------------------------------

export const DEMAND_RANKS = ['5', '6', '7', '8', '9', '10'] as const
export const DEMAND_SUITS: Suit[] = ['C', 'D', 'H', 'S']

const SUIT_LABELS: Record<Suit, string> = { C: 'trefl', D: 'karo', H: 'kier', S: 'pik' }

export function suitLabel(suit: string): string {
  return `${SUIT_SYMBOLS[suit as Suit] ?? suit} ${SUIT_LABELS[suit as Suit] ?? ''}`.trim()
}

// 2 and 3 and the king of hearts and the king of spades make the next player draw.
export function isBattleCard(code: string): boolean {
  const card = parseCard(code)
  if (!card) return false
  return card.rank === '2' || card.rank === '3' || (card.rank === 'K' && (card.suit === 'H' || card.suit === 'S'))
}

function rankOf(code: string): string {
  return code.slice(0, -1)
}

// May this card be added to the cards the player has already chosen? The first one has to be one
// the server lists in `actions.play`; the rest must have the same rank (and, while a penalty
// is pending, be battle cards too).
export function canSelect(game: MakaoGame, selected: string[], code: string): boolean {
  if (game.phase !== 'playing' || game.turn !== PLAYER) return false
  if (selected.length === 0) return game.actions.play.includes(code)
  if (selected.includes(code)) return true
  if (rankOf(code) !== rankOf(selected[0])) return false
  return game.penalty === 0 || isBattleCard(code)
}

// What a play of these cards still needs from the player.
export type PlayNeeds = {
  demand: 'rank' | 'suit' | null // a jack needs a rank, an ace a suit; not when the play ends the game
  makao: boolean // the play leaves one card
}

export function playNeeds(game: MakaoGame, selected: string[]): PlayNeeds {
  const left = game.hand.length - selected.length
  const rank = selected.length > 0 ? rankOf(selected[0]) : ''
  let demand: PlayNeeds['demand'] = null
  if (left > 0 && rank === 'J') demand = 'rank'
  if (left > 0 && rank === 'A') demand = 'suit'
  return { demand, makao: left === 1 }
}

// --- the table -----------------------------------------------------------------------------

export function drawLabel(game: MakaoGame): string {
  if (game.penalty > 0) return `Dobierz ${game.penalty} ${cardsWord(game.penalty)}`
  return 'Dobierz kartę'
}

// "1 karta", "2 karty", "5 kart"
export function cardsCount(count: number): string {
  return `${count} ${cardsWord(count)}`
}

function cardsWord(count: number): string {
  if (count === 1) return 'karta'
  const lastTwo = count % 100
  const last = count % 10
  if (last >= 2 && last <= 4 && !(lastTwo >= 12 && lastTwo <= 14)) return 'karty'
  return 'kart'
}

// One line about what is going on, shown above the player's hand.
export function statusLine(game: MakaoGame): string {
  if (game.phase === 'finished') return game.winner === PLAYER ? 'Wygrałeś partię!' : `${playerName(game.winner ?? '')} wygrywa partię.`
  if (game.turn !== PLAYER) return `Ruch: ${playerName(game.turn ?? '')}`
  if (game.penalty > 0) return `Kara: dobierasz ${cardsCount(game.penalty)} albo przebijasz kartą bojową.`
  if (game.skip > 0) return `Czwórka: czekasz ${game.skip === 1 ? 'jedną kolejkę' : `${game.skip} kolejki`} albo kładziesz czwórkę.`
  if (game.demand?.kind === 'rank') return `Żądanie: figura ${game.demand.value}. Zagraj ją, waleta albo dobierz.`
  if (game.demand?.kind === 'suit') return `Żądanie: ${suitLabel(game.demand.value)}. Zagraj ten kolor, asa albo dobierz.`
  return 'Twój ruch'
}

// A line of the game log: "Zagrywasz 5♥" for the player, "Bot 1 zagrywa 5♥" for a bot.
export function logLine(entry: MakaoLogEntry): string {
  const you = entry.player === PLAYER
  const say = (forYou: string, forBot: string) => (you ? forYou : `${playerName(entry.player)} ${forBot}`)
  const cards = (entry.cards ?? []).map(cardShort).join(' ')

  switch (entry.action) {
    case 'play': {
      const demand = entry.demand ? ` i żąda ${demandText(entry.demand)}` : ''
      return say(`Zagrywasz ${cards}${demand}`, `zagrywa ${cards}${demand}`)
    }
    case 'draw':
      return entry.count
        ? say(`Dobierasz ${cardsCount(entry.count)}`, `dobiera ${cardsCount(entry.count)}`)
        : say('Nie masz czego dobrać', 'nie ma czego dobrać')
    case 'wait':
      return say('Czekasz na czwórkę', 'czeka na czwórkę')
    case 'waits':
      return say('Pauzujesz kolejkę', 'pauzuje kolejkę')
    case 'makao':
      return say('Makao!', 'mówi Makao!')
    case 'forgot-makao':
      return say('Zapomniałeś o Makao i dobierasz 5 kart', 'zapomniał o Makao i dobiera 5 kart')
    case 'win':
      return say('Wygrywasz partię', 'wygrywa partię')
  }
}

// "koloru ♠ pik" or "figury 7" for the value of a demand.
export function demandText(value: string): string {
  return value.length === 1 && 'CDHS'.includes(value) ? `koloru ${suitLabel(value)}` : `figury ${value}`
}
