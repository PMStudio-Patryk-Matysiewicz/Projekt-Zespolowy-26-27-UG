import type { LeaderboardEntry } from '../../api/leaderboard'
import { formatChips } from '../../format'
import Avatar from './Avatar'
import styles from './LeaderboardTable.module.css'

// Places below the podium: rank, player and balance. The logged-in player's row is highlighted.
export default function LeaderboardTable({ entries }: { entries: LeaderboardEntry[] }) {
  return (
    <div className={styles.tableBox}>
      <table className={styles.table} aria-label="Ranking graczy">
        <thead>
          <tr>
            <th scope="col" className={styles.rank}>
              #
            </th>
            <th scope="col">Gracz</th>
            <th scope="col" className={styles.numeric}>
              Saldo
            </th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => (
            <tr
              key={entry.rank}
              className={entry.is_current_player ? styles.me : undefined}
              aria-current={entry.is_current_player ? 'true' : undefined}
            >
              <td className={styles.rank}>{entry.rank}</td>
              <td>
                <span className={styles.player}>
                  <Avatar name={entry.display_name} />
                  <span className={styles.name}>
                    {entry.display_name}
                    {entry.is_current_player && ' (Ty)'}
                  </span>
                </span>
              </td>
              <td className={styles.numeric}>{formatChips(entry.balance)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
