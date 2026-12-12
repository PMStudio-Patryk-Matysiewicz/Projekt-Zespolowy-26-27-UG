import { Link } from 'react-router'

import type { HistoryEntry } from '../../api/history'
import { formatChips, formatDateTime } from '../../format'
import { entryDetails, entryTitle, resultLabels } from '../../history'
import { gameIcons } from '../player/gameIcons'
import Badge from '../ui/Badge'
import styles from './HistoryTable.module.css'

// One page of the history: game, date, details, stake, payout and result.
// A race bet links to its race, which opens on the result.
export default function HistoryTable({ entries }: { entries: HistoryEntry[] }) {
  return (
    <table className={styles.table} aria-label="Historia gier">
      <thead>
        <tr>
          <th scope="col">Gra</th>
          <th scope="col">Data</th>
          <th scope="col">Szczegóły</th>
          <th scope="col" className={styles.numeric}>
            Stawka
          </th>
          <th scope="col" className={styles.numeric}>
            Wypłata
          </th>
          <th scope="col" className={styles.result}>
            Wynik
          </th>
        </tr>
      </thead>
      <tbody>
        {entries.map((entry) => {
          const Icon = gameIcons[entry.game]
          const result = resultLabels[entry.result] ?? { label: entry.result, tone: 'neutral' }
          return (
            <tr key={`${entry.game}-${entry.id}`}>
              <td>
                <span className={styles.game}>
                  <span className={styles.icon} aria-hidden="true">
                    <Icon />
                  </span>
                  {entry.game === 'racing' ? (
                    <Link to={`/gry/wyscigi/${entry.details.race_id}`} className={styles.gameLink}>
                      {entryTitle(entry)}
                    </Link>
                  ) : (
                    entryTitle(entry)
                  )}
                </span>
              </td>
              <td className={styles.date}>{formatDateTime(new Date(entry.played_at))}</td>
              <td className={styles.details}>{entryDetails(entry)}</td>
              <td className={styles.numeric}>{formatChips(entry.stake)}</td>
              <td className={`${styles.numeric} ${entry.payout === 0 ? styles.zero : ''}`}>{formatChips(entry.payout)}</td>
              <td className={styles.result}>
                <Badge tone={result.tone}>{result.label}</Badge>
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}
