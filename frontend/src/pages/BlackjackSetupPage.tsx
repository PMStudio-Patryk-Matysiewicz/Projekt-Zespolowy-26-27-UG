import { useEffect, useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router'

import { getTable, MAX_BOTS, openTable, SEATS, type BotDifficulty } from '../api/blackjack'
import { ApiError } from '../api/client'
import { toFormErrors } from '../api/errors'
import { botCountLabel, botSeatsFor, difficultyLabel, TABLE_PATH } from '../blackjack'
import BotCountPicker from '../components/blackjack/BotCountPicker'
import DifficultyPicker from '../components/blackjack/DifficultyPicker'
import SeatPicker from '../components/blackjack/SeatPicker'
import TableRules from '../components/blackjack/TableRules'
import Button from '../components/ui/Button'
import styles from './BlackjackSetupPage.module.css'

type Check = 'checking' | 'open-table' | 'no-table'

const BOT_COUNTS = Array.from({ length: MAX_BOTS }, (_, i) => i + 1) // 1–4

// Page 09: open a blackjack table. The player picks how many bots (1–4), their level
// (EASY or MEDIUM) and a seat (1–5); the bots take the free seats.
// A player who already has an open table goes straight back to it.
export default function BlackjackSetupPage() {
  const navigate = useNavigate()
  const [check, setCheck] = useState<Check>('checking')
  const [botCount, setBotCount] = useState(3)
  const [difficulty, setDifficulty] = useState<BotDifficulty>('medium')
  const [seat, setSeat] = useState<number>(3)
  const [error, setError] = useState<string>()
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    let active = true
    getTable()
      .then(() => active && setCheck('open-table'))
      // 404 = no open table. Other errors: let the player try to open one; that shows the error.
      .catch(() => active && setCheck('no-table'))
    return () => {
      active = false
    }
  }, [])

  if (check === 'open-table') return <Navigate to={TABLE_PATH} replace />

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return
    setError(undefined)
    setSubmitting(true)
    try {
      await openTable({ seat, bot_count: botCount, bot_difficulty: difficulty })
      navigate(TABLE_PATH)
    } catch (err) {
      // 409 = a table is already open (e.g. in another tab): go to it.
      if (err instanceof ApiError && err.status === 409) {
        navigate(TABLE_PATH)
        return
      }
      const { fields, form } = toFormErrors(err, ['seat', 'bot_count', 'bot_difficulty'])
      setError(fields.seat ?? fields.bot_count ?? fields.bot_difficulty ?? form)
      setSubmitting(false)
    }
  }

  return (
    <>
      <header className={styles.header}>
        <h1 className={styles.title}>Blackjack</h1>
        <p className={styles.subtitle}>Ustaw stół: liczba botów, poziom trudności i Twoje miejsce</p>
      </header>

      {check === 'checking' ? (
        <p role="status" className={styles.loading}>
          Sprawdzanie stołu…
        </p>
      ) : (
        <form className={styles.layout} onSubmit={handleSubmit}>
          <section className={styles.panel}>
            <fieldset className={styles.steps} disabled={submitting}>
              <section className={styles.step} aria-labelledby="step-bots">
                <h2 id="step-bots" className={styles.stepTitle}>
                  <span className={styles.stepNumber} aria-hidden="true">
                    1
                  </span>
                  Liczba botów
                </h2>
                <p className={styles.stepHint}>Boty siadają na wolnych miejscach i grają z Tobą przeciwko krupierowi.</p>
                <BotCountPicker counts={BOT_COUNTS} value={botCount} onChange={setBotCount} />
              </section>

              <section className={styles.step} aria-labelledby="step-level">
                <h2 id="step-level" className={styles.stepTitle}>
                  <span className={styles.stepNumber} aria-hidden="true">
                    2
                  </span>
                  Poziom trudności botów
                </h2>
                <DifficultyPicker value={difficulty} onChange={setDifficulty} />
              </section>

              <div className={styles.step}>
                <SeatPicker
                  seats={SEATS}
                  value={seat}
                  onChange={setSeat}
                  botSeats={botSeatsFor(seat, botCount)}
                  before={
                    <span className={styles.stepNumber} aria-hidden="true">
                      3
                    </span>
                  }
                />
              </div>
            </fieldset>
          </section>

          <aside className={`${styles.panel} ${styles.side}`}>
            <TableRules />

            <div className={styles.summary}>
              <p className={styles.summaryLabel}>Przy stole</p>
              <p className={styles.summaryValue}>
                Ty (miejsce {seat}) + {botCountLabel(botCount)} {difficultyLabel(difficulty)}
              </p>
            </div>

            {error && (
              <p className={styles.error} role="alert">
                {error}
              </p>
            )}

            <Button type="submit" size="large" fullWidth disabled={submitting}>
              {submitting ? 'Otwieranie stołu…' : 'Usiądź przy stole'}
            </Button>
          </aside>
        </form>
      )}
    </>
  )
}
