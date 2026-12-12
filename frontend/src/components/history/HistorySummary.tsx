import type { HistorySummary as Summary } from '../../api/history'
import { formatChips, formatSignedChips } from '../../format'
import { formatWinRate } from '../../history'
import type { ApiData } from '../../hooks/useApiData'
import styles from './HistorySummary.module.css'

type Card = { title: string; value: string; hint: string; tone?: 'positive' | 'negative' }

function cards(summary: Summary): Card[] {
  return [
    { title: 'Rozegrane', value: formatChips(summary.games), hint: `Wygrane: ${formatChips(summary.wins)}` },
    { title: 'Win-rate', value: formatWinRate(summary.win_rate), hint: 'Wygrane / rozegrane' },
    { title: 'Postawione', value: formatChips(summary.staked), hint: `Wypłacono ${formatChips(summary.paid_out)}` },
    {
      title: 'Bilans ogółem',
      value: formatSignedChips(summary.net),
      hint: 'Wypłaty minus stawki',
      tone: summary.net > 0 ? 'positive' : summary.net < 0 ? 'negative' : undefined,
    },
  ]
}

const placeholders = ['Rozegrane', 'Win-rate', 'Postawione', 'Bilans ogółem']

// Totals over the whole history of the chosen game (not only the current page).
export default function HistorySummary({ summary }: { summary: ApiData<Summary> }) {
  const list: Card[] =
    summary.status === 'ready'
      ? cards(summary.data)
      : placeholders.map((title) => ({ title, value: summary.status === 'loading' ? '…' : '—', hint: '' }))

  return (
    <div className={styles.cards}>
      {list.map((card) => (
        <section key={card.title} className={styles.card} aria-label={card.title}>
          <h2 className={styles.title}>{card.title}</h2>
          <p className={`${styles.value} ${card.tone ? styles[card.tone] : ''}`}>{card.value}</p>
          {card.hint && <p className={styles.hint}>{card.hint}</p>}
        </section>
      ))}
    </div>
  )
}
