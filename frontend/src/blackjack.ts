import type { BlackjackTable, BotDifficulty, CardCode, HandResult, HandView } from './api/blackjack'
import { SEATS, SHOE_CARDS } from './api/blackjack'
import { formatChips, formatSignedChips } from './format'

// --- bots ----------------------------------------------------------------------------------

export const botDifficulties: { id: BotDifficulty; label: string; description: string; tag: string }[] = [
  {
    id: 'easy',
    label: 'EASY',
    description: 'Podstawowa strategia i stała stawka. Nie liczą kart.',
    tag: 'Stała stawka',
  },
  {
    id: 'medium',
    label: 'MEDIUM',
    description: 'Podstawowa strategia, a stawka rośnie razem z true count (Hi-Lo).',
    tag: 'Liczą karty',
  },
  {
    id: 'hard',
    label: 'HARD',
    description: 'Strategia wyuczona przez Q-learning, a stawka rośnie z true count (Hi-Lo).',
    tag: 'Q-learning',
  },
]

export function difficultyLabel(difficulty: BotDifficulty): string {
  return botDifficulties.find((d) => d.id === difficulty)?.label ?? difficulty.toUpperCase()
}

// "1 bot", "2 boty", "4 boty".
export function botCountLabel(count: number): string {
  return `${count} ${count === 1 ? 'bot' : 'boty'}`
}

// Seats the bots will take: the lowest free ones. Only a preview on the setup page;
// once the table is open, the seats come from the server.
export function botSeatsFor(playerSeat: number, count: number): number[] {
  return SEATS.filter((seat) => seat !== playerSeat).slice(0, count)
}

// A bot as the page shows it. The server only knows bots by seat; the page numbers them
// from the left ("Bot 1", "Bot 2"…).
export type Bot = {
  seat: string // key in `seats` and `hands`
  name: string
  chips: number // chips outside the current bets
  left: boolean // ran out of chips at the last settlement; only its last hand is still shown
}

// Seats of bots this round: the ones at the table and the ones that just left (their hand stays).
function botSeats(table: BlackjackTable): string[] {
  const seats = new Set(Object.keys(table.bots))
  for (const seat of Object.keys(table.hands)) if (seat !== String(table.seat)) seats.add(seat)
  return [...seats].sort((a, b) => Number(a) - Number(b))
}

function botsOf(table: BlackjackTable): Bot[] {
  return botSeats(table).map((seat, index) => {
    const atTable = table.bots[seat]
    return { seat, name: `Bot ${index + 1}`, chips: atTable?.chips ?? 0, left: atTable === undefined }
  })
}

// Bots still at the table, from the left.
export function tableBots(table: BlackjackTable): Bot[] {
  return botsOf(table).filter((bot) => !bot.left)
}

// The bot on a seat, also one that has just left.
export function botAt(table: BlackjackTable, seat: string): Bot | undefined {
  return botsOf(table).find((bot) => bot.seat === seat)
}

// Hands of any seat in this round.
export function seatHands(table: BlackjackTable, seat: string): HandView[] {
  return table.hands[seat] ?? []
}

// How many minimum bets a stake is: MEDIUM bots raise it when the count is good ("Stawka ×3").
export function betUnits(bet: number, minBet: number): number {
  return minBet > 0 ? Math.round(bet / minBet) : 1
}

export const SETUP_PATH = '/gry/blackjack'
export const TABLE_PATH = '/gry/blackjack/stol'

// Checks a bet before it is sent. The server checks it again; this only saves a round trip
// and explains the limits. Returns the message to show, or undefined when the bet is fine.
export function validateBet(amount: number, { min_bet, max_bet, balance }: Pick<BlackjackTable, 'min_bet' | 'max_bet' | 'balance'>) {
  if (!Number.isInteger(amount) || amount < min_bet) return `Minimalna stawka to ${formatChips(min_bet)} żetonów.`
  if (amount > max_bet) return `Maksymalna stawka to ${formatChips(max_bet)} żetonów.`
  if (amount > balance) return `Masz tylko ${formatChips(balance)} żetonów.`
  return undefined
}

// The player's hands in this round (two after a split).
export function playerHands(table: BlackjackTable): HandView[] {
  return seatHands(table, String(table.seat))
}

// Bet of the last round without doubles, for "Powtórz" (bet the same again).
export function lastBaseBet(table: BlackjackTable): number | undefined {
  const first = playerHands(table)[0]
  if (!first) return undefined
  return first.doubled ? first.bet / 2 : first.bet
}

export const resultLabels: Record<HandResult, string> = {
  blackjack: 'Blackjack!',
  win: 'Wygrana',
  push: 'Remis',
  loss: 'Przegrana',
}

// "Wygrywasz 150 żetonów" etc. for a settled round.
export function roundSummary(hands: HandView[]): string {
  const net = roundNet(hands)
  if (net > 0) return `Wygrywasz ${formatChips(net)} żetonów`
  if (net < 0) return `Przegrywasz ${formatChips(-net)} żetonów`
  return 'Remis — stawka wraca do Ciebie'
}

// How much of the shoe has been dealt, 0–1.
export function shoeDealt(table: BlackjackTable): number {
  return Math.min(1, Math.max(0, 1 - table.shoe.remaining / SHOE_CARDS))
}

// "17" or, for a soft hand, "7/17" (ace counted as 1 or 11).
export function handTotal(hand: Pick<HandView, 'total' | 'soft'>): string {
  return hand.soft && hand.total <= 21 ? `${hand.total - 10}/${hand.total}` : String(hand.total)
}

// Chips won (+) or lost (-) in a settled round, over all the player's hands.
export function roundNet(hands: HandView[]): number {
  return hands.reduce((sum, h) => sum + (h.payout ?? 0) - h.bet, 0)
}

// How the dealer's hand ended, for the result banner and the round panel.
export function dealerOutcome(table: BlackjackTable): string | undefined {
  if (table.phase !== 'settled' || table.dealer.cards.length === 0) return undefined
  const { cards, total } = table.dealer
  if (total > 21) return 'Krupier przekroczył 21'
  if (total === 21 && cards.length === 2) return 'Krupier ma blackjacka'
  return `Krupier ma ${total}`
}

export type HandStatus = { status: string; tone: 'win' | 'loss' | 'turn' | 'muted' }

// Is this hand still to play in the current round? Seats play in the order of `seats`.
function waiting(table: BlackjackTable, seat: string, index: number): boolean {
  if (table.phase !== 'player_turns' || !table.turn) return false
  const order = table.seats.indexOf(seat) - table.seats.indexOf(table.turn.seat)
  return order > 0 || (order === 0 && index > table.turn.hand)
}

// Where one hand of any seat (the player's or a bot's) stands now.
export function handStatus(table: BlackjackTable, seat: string, hand: HandView, index: number): HandStatus {
  if (table.phase === 'settled' && hand.result) {
    const net = (hand.payout ?? 0) - hand.bet
    return {
      status: net === 0 ? resultLabels[hand.result] : formatSignedChips(net),
      tone: net > 0 ? 'win' : net < 0 ? 'loss' : 'muted',
    }
  }
  if (hand.total > 21) return { status: 'fura', tone: 'loss' }
  if (table.turn?.seat === seat && table.turn.hand === index) {
    return { status: seat === String(table.seat) ? 'Twój ruch' : 'gra', tone: 'turn' }
  }
  if (waiting(table, seat, index)) return { status: 'czeka', tone: 'muted' }
  return { status: hand.doubled ? 'podwojona' : 'stoi', tone: 'muted' }
}

// "twarda" (no ace counted as 11) or "miękka" (an ace counts as 11).
export function handKind(hand: Pick<HandView, 'soft'>): string {
  return hand.soft ? 'miękka' : 'twarda'
}

// --- dealing animation timing (ms) ---------------------------------------------------------
// Every answer from the server can bring several new cards at once (the deal, the moves of the
// bots, the dealer's draws). They are shown one after another, in the order they were dealt:
// - the opening deal goes round the table twice: dealer, every seat from the left
//   (bots and the player, in playing order), then the dealer's hole card and every seat again;
// - then the cards drawn since, seat by seat in playing order (the bots before the player
//   right after the deal, the bots after the player once the player has finished);
// - then the dealer: the hole card flips and the dealer draws.
// A card keeps its delay for the whole round, so cards already on the table never move again.

export const DEAL_STEP = 180 // between cards of the opening deal
const DRAW_PAUSE = 250 // after the opening deal, before the first drawn card
const DRAW_STEP = 320 // between cards drawn by the seats
const FLIP_STEP = 450 // the hole card flips, then the dealer draws
const DEALER_DRAW_STEP = 380
const RESULT_PAUSE = 200 // the result shows up after the last card has landed
const MIN_RESULT_DELAY = 450

const DEALER = 'dealer'

// The delay of each card of the round, by cardKey / dealerCardKey, and when the cards of the
// latest answer have all been dealt (`end`, ms after that answer arrived).
export type DealSchedule = { round: number; delays: Record<string, number>; end: number }

export function cardKey(seat: string, hand: number, index: number, code: CardCode | null): string {
  return `${seat}:${hand}:${index}:${code ?? 'back'}`
}

export function dealerCardKey(index: number, code: CardCode | null): string {
  return cardKey(DEALER, 0, index, code)
}

// Seats that have cards this round, from the left: the playing order. A bot that left after the
// settlement is no longer in `seats`, but its hand of the round still is in `hands`.
export function dealOrder(table: BlackjackTable): string[] {
  return Object.keys(table.hands)
    .filter((seat) => seatHands(table, seat).some((hand) => hand.cards.length > 0))
    .sort((a, b) => Number(a) - Number(b))
}

// Delays for the cards of `table` that `previous` (the schedule of the table before this answer)
// does not have yet. A new round, or the first cards of a round, start with the opening deal.
export function scheduleDeal(table: BlackjackTable, previous?: DealSchedule): DealSchedule {
  const opening = !previous || previous.round !== table.round_no || Object.keys(previous.delays).length === 0
  const delays: Record<string, number> = opening ? {} : { ...previous.delays }
  const order = dealOrder(table)
  let time = 0

  function add(key: string, step: number) {
    if (key in delays) return
    delays[key] = time
    time += step
  }

  if (opening) {
    for (const round of [0, 1]) {
      const dealerCard = table.dealer.cards[round]
      // A hole card that is already face up (the round ended at the deal) flips with the dealer's turn.
      if (round === 0 && dealerCard !== undefined) add(dealerCardKey(0, dealerCard), DEAL_STEP)
      if (round === 1 && dealerCard === null) add(dealerCardKey(1, null), DEAL_STEP)
      for (const seat of order) {
        // After a split (a bot before the player), each opening card is the first card of a hand.
        const hands = seatHands(table, seat)
        const [hand, index] = hands.length > 1 ? [round, 0] : [0, round]
        const code = hands[hand]?.cards[index]
        if (code !== undefined) add(cardKey(seat, hand, index, code), DEAL_STEP)
      }
    }
    if (time > 0) time += DRAW_PAUSE - DEAL_STEP
  }

  for (const seat of order) {
    seatHands(table, seat).forEach((hand, h) => {
      hand.cards.forEach((code, i) => add(cardKey(seat, h, i, code), DRAW_STEP))
    })
  }
  table.dealer.cards.forEach((code, i) => add(dealerCardKey(i, code), i === 1 ? FLIP_STEP : DEALER_DRAW_STEP))

  return { round: table.round_no, delays, end: time }
}

// When the result of the round shows up, after the answer that settled it: once its cards
// (the bots after the player, the hole card, the dealer's draws) have all landed.
export function resultDelay(schedule: DealSchedule): number {
  return Math.max(MIN_RESULT_DELAY, schedule.end + RESULT_PAUSE)
}

// When `next` (the answer to a move at `table`) has shown all its new cards and the result.
export function answerResultDelay(table: BlackjackTable, next: BlackjackTable): number {
  return resultDelay(scheduleDeal(next, scheduleDeal(table)))
}

// Clearing the table before the next round: the old cards fly to the discard tray one after
// another (DISCARD_STEP apart); the next round is shown once the last one is gone.
export const DISCARD_STEP = 60
const DISCARD_FLIGHT = 450

export function discardDuration(cardCount: number): number {
  return DISCARD_FLIGHT + Math.max(0, cardCount - 1) * DISCARD_STEP + 100
}
