import type { MakaoLogEntry } from '../../api/makao'
import { logLine } from '../../makao'
import styles from './Makao.module.css'

const SHOWN = 5

// The last moves, newest at the bottom. Screen readers hear new lines as they appear.
export default function GameLog({ log }: { log: MakaoLogEntry[] }) {
  const lines = log.slice(-SHOWN)
  return (
    <ol className={styles.log} aria-label="Ostatnie ruchy" aria-live="polite">
      {lines.map((entry, index) => (
        <li key={`${log.length - lines.length + index}`}>{logLine(entry)}</li>
      ))}
    </ol>
  )
}
