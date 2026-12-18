import type { BotDifficulty } from '../../api/blackjack'
import { botDifficulties } from '../../blackjack'
import Badge from '../ui/Badge'
import styles from './BotOptions.module.css'

type DifficultyPickerProps = {
  value: BotDifficulty
  onChange: (difficulty: BotDifficulty) => void
}

// The bots' level as cards with radio buttons.
export default function DifficultyPicker({ value, onChange }: DifficultyPickerProps) {
  return (
    <div className={styles.levels} role="radiogroup" aria-label="Poziom trudności botów">
      {botDifficulties.map((level) => {
        const selected = level.id === value
        return (
          <label key={level.id} className={`${styles.level} ${selected ? styles.selected : ''}`}>
            <span className={styles.levelHead}>
              <input
                type="radio"
                name="difficulty"
                value={level.id}
                checked={selected}
                onChange={() => onChange(level.id)}
                className={styles.levelRadio}
              />
              <span className={styles.levelName}>{level.label}</span>
            </span>
            <span className={styles.levelText}>{level.description}</span>
            <Badge tone={selected ? 'green' : 'neutral'} size="small">
              {level.tag}
            </Badge>
          </label>
        )
      })}
    </div>
  )
}
