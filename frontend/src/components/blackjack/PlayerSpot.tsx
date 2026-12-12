import type { HandView } from '../../api/blackjack'
import { DISCARD_STEP, handTotal, resultLabels } from '../../blackjack'
import { formatChips } from '../../format'
import Chip from '../casino/Chip'
import { toChips } from '../casino/chipValues'
import PlayingCard from '../casino/PlayingCard'
import { BotIcon, UserIcon } from '../icons'
import Badge from '../ui/Badge'
import styles from './PlayerSpot.module.css'

type PlayerSpotProps = {
  hands: HandView[]
  activeHand?: number // index of the player's hand whose turn it is
  label: string // "Ty · 12 450" or "Bot Ada · 1 840"
  bot?: string // the bot's name; missing = the player's own spot
  handStatuses?: string[] // a bot's hands during the round: "stoi", "czeka", "fura"…
  betBadge?: string // "Stawka ×3": a MEDIUM bot raising its stake on a good count
  discarding?: boolean // the round is over and its cards fly to the discard tray
  resultDelay?: number // ms before the result label shows up: together with the banner in the middle
  // ms before a card lands, so the cards go round the table in dealing order (see scheduleDeal)
  cardDelay?: (hand: number, index: number, code: string) => number
}

function BetStack({ amount, doubled }: { amount: number; doubled?: boolean }) {
  return (
    <div className={styles.bet}>
      <span className={styles.stack} aria-hidden="true">
        {toChips(amount)
          .slice(0, 4)
          .map((value, i) => (
            <span key={i} className={styles.stackChip} style={{ bottom: `${i * 4}px` }}>
              <Chip value={value} size="small" />
            </span>
          ))}
      </span>
      <span className={styles.betAmount}>
        Stawka {formatChips(amount)}
        {doubled && ' (x2)'}
      </span>
    </div>
  )
}

// A place at the table: cards, total, the bet as a stack of chips and the result.
// The player's own spot and the bots' look alike; after a split there are two hands side by side.
export default function PlayerSpot({
  hands,
  activeHand,
  label,
  bot,
  handStatuses,
  betBadge,
  discarding = false,
  resultDelay = 0,
  cardDelay = () => 0,
}: PlayerSpotProps) {
  function handName(index: number) {
    if (bot) return hands.length > 1 ? `${bot} · ręka ${index + 1}` : bot
    return hands.length > 1 ? `Ręka ${index + 1}` : 'Twoja ręka'
  }

  return (
    <div className={`${styles.spot} ${bot ? styles.botSpot : ''} ${discarding ? styles.clearing : ''}`}>
      {betBadge && (
        <Badge tone="gold" size="small">
          {betBadge}
        </Badge>
      )}

      {hands.length > 0 && (
        <div className={styles.hands}>
          {hands.map((hand, index) => {
            const delays = hand.cards.map((code, i) => cardDelay(index, i, code))
            return (
            <div
              key={index}
              className={`${styles.hand} ${index === activeHand ? styles.active : ''}`}
              aria-label={handName(index)}
              role="group"
              aria-current={index === activeHand ? 'true' : undefined}
            >
              <div className={styles.cards}>
                {hand.cards.map((code, i) => (
                  // The key includes the card, so a card that replaces another after a split is dealt too.
                  <PlayingCard
                    key={`${i}-${code}`}
                    code={code}
                    size="small"
                    className={styles.card}
                    animation={discarding ? 'discard' : 'deal'}
                    delay={discarding ? i * DISCARD_STEP : delays[i]}
                  />
                ))}
              </div>
              <span
                className={`${styles.total} ${hand.total > 21 ? styles.bust : ''}`}
                style={discarding ? undefined : { animationDelay: `${Math.max(0, ...delays) + 300}ms` }}
                aria-label={`Suma: ${hand.total}`}
              >
                {hand.total > 21 ? `${hand.total} · fura` : handTotal(hand)}
              </span>
              {index === activeHand && <Badge tone="green">Twój ruch</Badge>}
              {!hand.result && handStatuses?.[index] && (
                <Badge tone={handStatuses[index] === 'czeka' ? 'neutral' : 'blue'} size="small">
                  {handStatuses[index]}
                </Badge>
              )}
              <BetStack amount={hand.bet} doubled={hand.doubled} />
              {hand.result && (
                <span
                  className={`${styles.result} ${styles[hand.result]}`}
                  style={discarding ? undefined : { animationDelay: `${resultDelay}ms` }}
                >
                  {resultLabels[hand.result]}
                  {hand.payout !== null && hand.payout > hand.bet && ` +${formatChips(hand.payout - hand.bet)}`}
                </span>
              )}
            </div>
            )
          })}
        </div>
      )}

      <span className={styles.label}>
        {bot ? <BotIcon className={styles.icon} /> : <UserIcon className={styles.icon} />}
        {label}
      </span>
    </div>
  )
}
