import type { BlackjackTable } from '../../api/blackjack'
import { botAt, handStatus, handTotal, seatHands, type HandStatus } from '../../blackjack'
import { cardShort } from '../../cards'
import { formatChips } from '../../format'
import styles from './RoundPanel.module.css'

type Entry = { key: string; who: string; detail: string } & HandStatus

function cardsText(cards: (string | null)[]): string {
  return cards.map(cardShort).join(' + ')
}

// Who sits at a seat, for the lines of the panel.
function seatName(table: BlackjackTable, seat: string): string {
  return seat === String(table.seat) ? 'Ty' : (botAt(table, seat)?.name ?? `Miejsce ${seat}`)
}

function entries(table: BlackjackTable): Entry[] {
  const seats = table.seats.filter((seat) => seatHands(table, seat).length > 0)
  if (seats.length === 0) return []

  const { cards, total } = table.dealer
  const dealer: Entry = {
    key: 'dealer',
    who: 'Krupier',
    detail: cardsText(cards),
    status: table.phase === 'settled' ? (total > 21 ? `${total} · fura` : String(total)) : `pokazuje ${total}`,
    tone: table.phase === 'settled' && total > 21 ? 'loss' : 'muted',
  }

  // Everyone at the table in playing order: bots before the player, the player, bots after.
  const hands = seats.flatMap((seat) => {
    const list = seatHands(table, seat)
    const name = seatName(table, seat)
    return list.map((hand, index) => ({
      key: `${seat}-${index}`,
      who: list.length > 1 ? `${name} · ręka ${index + 1}` : name,
      detail: `${cardsText(hand.cards)} = ${handTotal(hand)} · stawka ${formatChips(hand.bet)}`,
      ...handStatus(table, seat, hand, index),
    }))
  })

  return [dealer, ...hands]
}

// Right-hand panel: how the round goes ("Przebieg rundy") or how it ended ("Wyniki rundy"),
// one line per hand: the dealer, then every seat in playing order (bots and the player).
export default function RoundPanel({ table }: { table: BlackjackTable }) {
  const settled = table.phase === 'settled'
  const list = entries(table)

  return (
    <aside className={styles.panel} aria-labelledby="round-title">
      <h2 id="round-title" className={styles.title}>
        {settled ? 'Wyniki rundy' : 'Przebieg rundy'}
      </h2>

      {list.length === 0 ? (
        <p className={styles.empty}>Postaw zakład, aby zacząć rundę.</p>
      ) : (
        <ul className={styles.list}>
          {list.map((entry) => (
            <li
              key={entry.key}
              className={`${styles.entry} ${styles[entry.tone]} ${entry.who.startsWith('Ty') ? styles.mine : ''}`}
            >
              <span className={styles.who}>{entry.who}</span>
              <span className={styles.status}>{entry.status}</span>
              <span className={styles.detail}>{entry.detail}</span>
            </li>
          ))}
        </ul>
      )}
    </aside>
  )
}
