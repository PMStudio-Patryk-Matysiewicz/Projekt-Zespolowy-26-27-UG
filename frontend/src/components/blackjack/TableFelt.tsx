import { useEffect, useState } from 'react'

import { SEATS, type BlackjackTable } from '../../api/blackjack'
import {
  betUnits,
  cardKey,
  botAt,
  dealerCardKey,
  dealerOutcome,
  DISCARD_STEP,
  discardDuration,
  handStatus,
  handTotal,
  playerHands,
  resultDelay,
  roundNet,
  roundSummary,
  scheduleDeal,
  seatHands,
  tableBots,
} from '../../blackjack'
import { formatChips } from '../../format'
import { motionAllowed } from '../../motion'
import PlayingCard from '../casino/PlayingCard'
import Badge from '../ui/Badge'
import PlayerSpot from './PlayerSpot'
import styles from './TableFelt.module.css'

function statusText(table: BlackjackTable): string {
  if (table.phase === 'betting') {
    // Bots choose their stakes when the player bets; their bets appear with the deal.
    return tableBots(table).length > 0 ? 'Postaw zakład — boty zagrają razem z Tobą' : 'Postaw zakład, aby rozdać karty'
  }
  if (table.turn?.seat === String(table.seat)) return 'Twój ruch'
  const bot = table.turn ? botAt(table, table.turn.seat) : undefined
  return bot ? `${bot.name} gra…` : 'Krupier gra…'
}

function cardCount(table: BlackjackTable): number {
  const hands = Object.values(table.hands).flat()
  return table.dealer.cards.length + hands.reduce((sum, hand) => sum + hand.cards.length, 0)
}

// "Stawka ×3" over a bot that bets more than the minimum (MEDIUM bots follow the count).
function betBadge(table: BlackjackTable, bet: number | undefined): string | undefined {
  if (bet === undefined) return undefined
  const units = betUnits(bet, table.min_bet)
  return units > 1 ? `Stawka ×${units}` : undefined
}

// The green table: dealer at the top, the five seats along the edge: the player's, the bots'
// (cards, bets, chips and results, all from the server) and the free ones.
// `labels` is the table whose chip counts (the player's balance, the bots' chips) are shown under
// the seats: the page holds the new ones back until the result is revealed.
export default function TableFelt({ table, labels = table }: { table: BlackjackTable; labels?: BlackjackTable }) {
  // When the next round arrives, the previous one stays on the felt for a moment while its
  // cards fly to the discard tray; then the new round is shown and its cards are dealt.
  const [previous, setPrevious] = useState(table)
  const [discarding, setDiscarding] = useState<BlackjackTable | null>(null)
  // When each card lands: the new cards of every answer are dealt one after another (see scheduleDeal).
  const [schedule, setSchedule] = useState(() => scheduleDeal(table))
  if (previous !== table) {
    setPrevious(table)
    setSchedule(scheduleDeal(table, schedule))
    if (table.round_no !== previous.round_no && cardCount(previous) > 0 && motionAllowed()) setDiscarding(previous)
  }

  useEffect(() => {
    if (!discarding) return
    const timer = setTimeout(() => setDiscarding(null), discardDuration(cardCount(discarding)))
    return () => clearTimeout(timer)
  }, [discarding])

  const shown = discarding ?? table
  const clearing = discarding !== null
  const dealerCards = shown.dealer.cards
  const myTurn = shown.phase === 'player_turns' && shown.turn?.seat === String(shown.seat)
  const settled = shown.phase === 'settled'
  const dealerBust = settled && shown.dealer.total > 21
  const dealerBlackjack = settled && shown.dealer.total === 21 && dealerCards.length === 2
  const net = roundNet(playerHands(shown))
  const dealerDelays = dealerCards.map((code, index) => schedule.delays[dealerCardKey(index, code)] ?? 0)
  const showResultAfter = resultDelay(schedule)

  function dealerAnimation(index: number, code: string | null) {
    if (clearing) return 'discard'
    return index === 1 && code !== null && settled ? 'flip' : 'deal'
  }

  return (
    <section className={`${styles.felt} ${clearing ? styles.clearing : ''}`} aria-label="Stół">
      {/* Discard tray and shoe in the corners, as on a real table. */}
      <div className={`${styles.pile} ${styles.discard}`} aria-hidden="true">
        <PlayingCard size="small" />
        <span>Odrzucone</span>
      </div>
      <div className={`${styles.pile} ${styles.shoe}`} aria-hidden="true">
        <PlayingCard size="small" />
        <span>Shoe · 6 talii</span>
      </div>

      <div className={styles.dealer}>
        <h2 className={styles.dealerLabel}>Krupier</h2>
        <div className={styles.cards}>
          {dealerCards.length === 0 ? (
            <span className={styles.placeholder}>czeka na zakłady</span>
          ) : (
            dealerCards.map((code, index) => (
              // The key changes when the hole card is revealed, so it mounts again and flips.
              <PlayingCard
                key={`${shown.round_no}-${index}-${code ?? 'back'}`}
                code={code}
                animation={dealerAnimation(index, code)}
                delay={clearing ? index * DISCARD_STEP : dealerDelays[index]}
              />
            ))
          )}
        </div>
        {dealerCards.length > 0 && (
          <div
            // Mounts again when the round ends, so the new total waits for the dealer's draws.
            key={`${shown.round_no}-${shown.phase}`}
            className={styles.dealerTotal}
            style={
              clearing
                ? undefined
                : { animationDelay: `${Math.max(...dealerDelays) + 300}ms` }
            }
          >
            <span className={styles.total} aria-label={`Suma krupiera: ${shown.dealer.total}`}>
              {handTotal({ total: shown.dealer.total, soft: false })}
            </span>
            {dealerBust && <Badge tone="red">Fura</Badge>}
            {dealerBlackjack && <Badge tone="gold">Blackjack</Badge>}
          </div>
        )}
      </div>

      <div className={styles.middle}>
        {settled ? (
          // Screen 12: the result of the round in the middle of the table.
          <div
            className={`${styles.result} ${net > 0 ? styles.resultWin : net < 0 ? styles.resultLoss : ''}`}
            style={clearing ? undefined : { animationDelay: `${showResultAfter}ms` }}
            role="status"
          >
            <span className={styles.resultReason}>{dealerOutcome(shown)}</span>
            <strong className={styles.resultText}>{roundSummary(playerHands(shown))}</strong>
          </div>
        ) : (
          <p className={`${styles.status} ${myTurn ? styles.statusTurn : ''}`} role="status">
            {statusText(shown)}
          </p>
        )}
        <p className={styles.rule}>Blackjack płaci 3:2</p>
        <p className={styles.ruleSmall}>Krupier dobiera do 16 i staje na miękkim 17</p>
      </div>

      <ol className={styles.seats} aria-label="Miejsca przy stole">
        {SEATS.map((seat) => {
          const key = String(seat)
          const bot = botAt(shown, key)
          const hands = seatHands(shown, key)
          const firstHand = hands[0]
          const baseBet = firstHand ? (firstHand.doubled ? firstHand.bet / 2 : firstHand.bet) : undefined
          const cardDelay = (hand: number, index: number, code: string) => schedule.delays[cardKey(key, hand, index, code)] ?? 0
          return (
            <li
              key={seat}
              className={`${styles.seat} ${styles[`seat${seat}`]} ${seat === shown.seat ? styles.mine : ''}`}
              aria-label={seat === shown.seat ? `Miejsce ${seat}: Ty` : bot ? `Miejsce ${seat}: ${bot.name}` : undefined}
            >
              {seat === shown.seat ? (
                <PlayerSpot
                  // A new round mounts a new spot, so its cards are dealt again.
                  key={shown.round_no}
                  hands={hands}
                  activeHand={myTurn ? shown.turn!.hand : undefined}
                  label={`Ty · ${formatChips(labels.balance)}`}
                  discarding={clearing}
                  resultDelay={showResultAfter}
                  cardDelay={cardDelay}
                />
              ) : bot ? (
                <PlayerSpot
                  key={shown.round_no}
                  bot={bot.name}
                  hands={hands}
                  handStatuses={
                    shown.phase === 'player_turns'
                      ? hands.map((hand, index) => handStatus(shown, key, hand, index).status)
                      : undefined
                  }
                  betBadge={betBadge(shown, baseBet)}
                  label={bot.left ? `${bot.name} · odszedł` : `${bot.name} · ${formatChips(botAt(labels, key)?.chips ?? bot.chips)}`}
                  discarding={clearing}
                  resultDelay={showResultAfter}
                  cardDelay={cardDelay}
                />
              ) : (
                <span className={styles.empty}>
                  <span className={styles.emptyCircle} aria-hidden="true">
                    {seat}
                  </span>
                  Wolne miejsce
                </span>
              )}
            </li>
          )
        })}
      </ol>
    </section>
  )
}
