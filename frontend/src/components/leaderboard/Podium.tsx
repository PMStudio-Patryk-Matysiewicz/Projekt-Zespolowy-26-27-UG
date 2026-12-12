import type { LeaderboardEntry } from '../../api/leaderboard'
import { formatChips } from '../../format'
import { TrophyIcon } from '../icons'
import Avatar from './Avatar'
import styles from './Podium.module.css'

const placeStyles: Record<number, string> = { 1: styles.first, 2: styles.second, 3: styles.third }

// The best three players. In the HTML they are in rank order (1, 2, 3);
// on wide screens CSS puts the winner in the middle: 2 · 1 · 3.
export default function Podium({ entries }: { entries: LeaderboardEntry[] }) {
  return (
    <ol className={styles.podium} aria-label="Podium">
      {entries.map((entry) => (
        <li
          key={entry.rank}
          className={`${styles.card} ${placeStyles[entry.rank] ?? ''} ${entry.is_current_player ? styles.me : ''}`}
          aria-current={entry.is_current_player ? 'true' : undefined}
        >
          <p className={styles.place}>
            <TrophyIcon className={styles.trophy} />
            {entry.rank}. miejsce
          </p>
          <Avatar name={entry.display_name} size="large" />
          <p className={styles.name}>
            {entry.display_name}
            {entry.is_current_player && <span className={styles.you}> (Ty)</span>}
          </p>
          <p className={styles.balance}>
            <span className={styles.amount}>{formatChips(entry.balance)}</span> żetonów
          </p>
        </li>
      ))}
    </ol>
  )
}
