import { getHistory } from '../../api/history'
import { formatDateTime, formatSignedChips } from '../../format'
import { entryDetails, entryTitle } from '../../history'
import { useApiData } from '../../hooks/useApiData'
import { gameIcons } from '../player/gameIcons'
import styles from './RecentGames.module.css'

// Games shown in the lobby panel.
const RECENT_GAMES = 5

const loadRecent = () => getHistory({ pageSize: RECENT_GAMES })

// Body of the lobby's "Ostatnie gry" panel: the newest settled games from GET /api/history,
// each with what it won or lost (payout minus stake).
export default function RecentGames() {
  const history = useApiData(loadRecent)

  if (history.status === 'loading') {
    return (
      <p className={styles.empty} role="status">
        Ładowanie gier…
      </p>
    )
  }
  if (history.status === 'error') {
    return <p className={styles.empty}>Historia gier jest chwilowo niedostępna.</p>
  }

  const entries = history.data.results.slice(0, RECENT_GAMES)
  if (entries.length === 0) {
    return <p className={styles.empty}>Nie masz jeszcze rozegranych gier.</p>
  }

  return (
    <ul className={styles.list} aria-label="Ostatnie gry">
      {entries.map((entry) => {
        const Icon = gameIcons[entry.game]
        const net = entry.payout - entry.stake
        return (
          <li key={`${entry.game}-${entry.id}`} className={styles.row}>
            <span className={styles.icon} aria-hidden="true">
              <Icon />
            </span>
            <span className={styles.text}>
              <span className={styles.title}>{entryTitle(entry)}</span>
              <span className={styles.details}>
                {formatDateTime(new Date(entry.played_at))} · {entryDetails(entry)}
              </span>
            </span>
            <span className={`${styles.net} ${net > 0 ? styles.plus : net < 0 ? styles.minus : ''}`}>
              {formatSignedChips(net)}
            </span>
          </li>
        )
      })}
    </ul>
  )
}
