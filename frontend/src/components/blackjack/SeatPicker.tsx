import type { ReactNode } from 'react'

import { BotIcon, UserIcon } from '../icons'
import styles from './SeatPicker.module.css'

type SeatPickerProps = {
  seats: readonly number[]
  value: number
  onChange: (seat: number) => void
  botSeats?: readonly number[] // where the bots will sit; they move when the player takes their seat
  disabled?: boolean
  before?: ReactNode // shown before the title, e.g. the step number on the setup page
}

// Seats around the half-round table, as radio buttons: arrow keys move between them.
export default function SeatPicker({ seats, value, onChange, botSeats = [], disabled, before }: SeatPickerProps) {
  return (
    <fieldset className={styles.fieldset} disabled={disabled}>
      <legend className={styles.legend}>
        {before}
        Wybierz miejsce przy stole
      </legend>
      <p className={styles.hint}>
        Ruchy wykonuje się w kolejności miejsc, od 1 do 5.{botSeats.length > 0 && ' Boty zajmą wolne miejsca.'}
      </p>

      <div className={styles.table}>
        <div className={styles.felt}>
          <span className={styles.dealer}>Krupier</span>
        </div>

        {seats.map((seat) => {
          const chosen = seat === value
          const bot = !chosen && botSeats.includes(seat)
          return (
            <label
              key={seat}
              className={`${styles.seat} ${styles[`seat${seat}`]} ${chosen ? styles.chosen : ''} ${bot ? styles.bot : ''}`}
            >
              <input
                type="radio"
                name="seat"
                value={seat}
                checked={chosen}
                onChange={() => onChange(seat)}
                className={styles.radio}
                aria-label={`Miejsce ${seat}${chosen ? ', Ty' : bot ? ', bot' : ''}`}
              />
              <span className={styles.circle} aria-hidden="true">
                {chosen ? <UserIcon /> : bot ? <BotIcon /> : seat}
              </span>
              <span className={styles.seatLabel}>
                Miejsce {seat}
                {(chosen || bot) && <span className={styles.separator}> · </span>}
                {chosen && <span className={styles.you}>Ty</span>}
                {bot && <span className={styles.botLabel}>Bot</span>}
              </span>
            </label>
          )
        })}
      </div>
    </fieldset>
  )
}
