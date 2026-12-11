import styles from './BotOptions.module.css'

type BotCountPickerProps = {
  counts: readonly number[]
  value: number
  onChange: (count: number) => void
}

// How many bots sit at the table, as radio buttons in a row: arrow keys move between them.
export default function BotCountPicker({ counts, value, onChange }: BotCountPickerProps) {
  return (
    <div className={styles.counts} role="radiogroup" aria-label="Liczba botów">
      {counts.map((count) => (
        <label key={count} className={`${styles.count} ${count === value ? styles.selected : ''}`}>
          <input
            type="radio"
            name="bot_count"
            value={count}
            checked={count === value}
            onChange={() => onChange(count)}
            className={styles.radio}
          />
          {count}
        </label>
      ))}
    </div>
  )
}
