import { getLeaderboard } from '../../api/leaderboard'
import { formatChips } from '../../format'
import { useApiData } from '../../hooks/useApiData'
import { PODIUM_SIZE } from '../../leaderboard'
import Avatar from '../leaderboard/Avatar'
import styles from './RankingTop.module.css'

const placeStyles: Record<number, string> = { 1: styles.first, 2: styles.second, 3: styles.third }

// Body of the lobby's "Ranking — top 3" panel: the best three players from GET /api/leaderboard.
export default function RankingTop() {
  const leaderboard = useApiData(getLeaderboard)

  if (leaderboard.status === 'loading') {
    return (
      <p className={styles.empty} role="status">
        Ładowanie rankingu…
      </p>
    )
  }
  if (leaderboard.status === 'error') {
    return <p className={styles.empty}>Ranking jest chwilowo niedostępny.</p>
  }

  const top = leaderboard.data.slice(0, PODIUM_SIZE)
  if (top.length === 0) {
    return <p className={styles.empty}>Ranking pojawi się, gdy gracze rozegrają pierwsze gry.</p>
  }

  return (
    <ol className={styles.list} aria-label="Top 3 graczy">
      {top.map((entry) => (
        <li
          key={entry.rank}
          className={`${styles.row} ${entry.is_current_player ? styles.me : ''}`}
          aria-current={entry.is_current_player ? 'true' : undefined}
        >
          <span className={`${styles.place} ${placeStyles[entry.rank] ?? ''}`}>{entry.rank}</span>
          <Avatar name={entry.display_name} />
          <span className={styles.name}>
            {entry.display_name}
            {entry.is_current_player && ' (Ty)'}
          </span>
          <span className={styles.balance}>{formatChips(entry.balance)}</span>
        </li>
      ))}
    </ol>
  )
}
