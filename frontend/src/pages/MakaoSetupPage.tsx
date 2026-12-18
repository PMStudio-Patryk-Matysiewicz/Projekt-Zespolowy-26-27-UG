import { useEffect, useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router'

import { ApiError } from '../api/client'
import { toFormErrors } from '../api/errors'
import { getGame, MAX_BOTS, MAX_FEE, MIN_BOTS, MIN_FEE, startGame, type MakaoDifficulty } from '../api/makao'
import BotCountPicker from '../components/blackjack/BotCountPicker'
import DifficultyPicker from '../components/blackjack/DifficultyPicker'
import TextField from '../components/form/TextField'
import Button from '../components/ui/Button'
import { formatChips } from '../format'
import { useWallet } from '../hooks/useWallet'
import { GAME_PATH, makaoDifficulties, makaoDifficultyLabel, poolFor, validateFee } from '../makao'
import styles from './BlackjackSetupPage.module.css'
import makaoStyles from './MakaoSetupPage.module.css'

type Check = 'checking' | 'open-game' | 'no-game'

const BOT_COUNTS = Array.from({ length: MAX_BOTS - MIN_BOTS + 1 }, (_, i) => MIN_BOTS + i) // 1–3
const FEE_PRESETS = [100, 250, 500, 1000]

// Set up a Makao game: the entry fee, how many bots (1–3) and their level (EASY, MEDIUM or HARD).
// A player who already has a game in progress goes straight back to it.
export default function MakaoSetupPage() {
  const navigate = useNavigate()
  const wallet = useWallet()
  const [check, setCheck] = useState<Check>('checking')
  const [fee, setFee] = useState('100')
  const [botCount, setBotCount] = useState(2)
  const [difficulty, setDifficulty] = useState<MakaoDifficulty>('medium')
  const [error, setError] = useState<string>()
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    let active = true
    getGame()
      // A finished game only waits for its result to be closed: starting a new one does that.
      .then((game) => active && setCheck(game.phase === 'playing' ? 'open-game' : 'no-game'))
      // 404 = no open game. Other errors: let the player try to start one; that shows the error.
      .catch(() => active && setCheck('no-game'))
    return () => {
      active = false
    }
  }, [])

  if (check === 'open-game') return <Navigate to={GAME_PATH} replace />

  const feeNumber = Number(fee)
  const balance = wallet.status === 'ready' ? wallet.balance : undefined
  const pool = Number.isInteger(feeNumber) && feeNumber > 0 ? poolFor(feeNumber, botCount) : 0

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return
    const message = validateFee(feeNumber, balance)
    if (message) {
      setError(message)
      return
    }
    setError(undefined)
    setSubmitting(true)
    try {
      await startGame({ fee: feeNumber, bot_count: botCount, difficulty })
      navigate(GAME_PATH)
    } catch (err) {
      // 409 = a game is already in progress (e.g. in another tab): go to it.
      if (err instanceof ApiError && err.status === 409) {
        navigate(GAME_PATH)
        return
      }
      const { fields, form } = toFormErrors(err, ['fee', 'bot_count', 'difficulty'])
      setError(fields.fee ?? fields.bot_count ?? fields.difficulty ?? form)
      setSubmitting(false)
    }
  }

  return (
    <>
      <header className={styles.header}>
        <h1 className={styles.title}>Makao</h1>
        <p className={styles.subtitle}>Ustaw grę: wpisowe, liczba botów i poziom trudności</p>
      </header>

      {check === 'checking' ? (
        <p role="status" className={styles.loading}>
          Sprawdzanie gry…
        </p>
      ) : (
        <form className={styles.layout} onSubmit={handleSubmit} noValidate>
          <section className={styles.panel}>
            <fieldset className={styles.steps} disabled={submitting}>
              <section className={styles.step} aria-labelledby="step-fee">
                <h2 id="step-fee" className={styles.stepTitle}>
                  <span className={styles.stepNumber} aria-hidden="true">
                    1
                  </span>
                  Wpisowe
                </h2>
                <p className={styles.stepHint}>
                  Każdy bot wpłaca tyle samo. Zwycięzca partii zabiera całą pulę.
                </p>
                <div className={makaoStyles.fee}>
                  <TextField
                    label="Wpisowe (żetony)"
                    type="number"
                    inputMode="numeric"
                    min={MIN_FEE}
                    max={MAX_FEE}
                    step={10}
                    value={fee}
                    onChange={(event) => {
                      setFee(event.target.value)
                      setError(undefined)
                    }}
                  />
                  <div className={makaoStyles.presets} role="group" aria-label="Szybki wybór wpisowego">
                    {FEE_PRESETS.map((preset) => (
                      <button
                        key={preset}
                        type="button"
                        className={makaoStyles.preset}
                        aria-pressed={feeNumber === preset}
                        onClick={() => {
                          setFee(String(preset))
                          setError(undefined)
                        }}
                      >
                        {formatChips(preset)}
                      </button>
                    ))}
                  </div>
                </div>
              </section>

              <section className={styles.step} aria-labelledby="step-bots">
                <h2 id="step-bots" className={styles.stepTitle}>
                  <span className={styles.stepNumber} aria-hidden="true">
                    2
                  </span>
                  Liczba botów
                </h2>
                <p className={styles.stepHint}>Boty grają z Tobą o jedną pulę. Im ich więcej, tym większa pula.</p>
                <BotCountPicker counts={BOT_COUNTS} value={botCount} onChange={setBotCount} />
              </section>

              <section className={styles.step} aria-labelledby="step-level">
                <h2 id="step-level" className={styles.stepTitle}>
                  <span className={styles.stepNumber} aria-hidden="true">
                    3
                  </span>
                  Poziom trudności botów
                </h2>
                <DifficultyPicker value={difficulty} onChange={setDifficulty} levels={makaoDifficulties} />
              </section>
            </fieldset>
          </section>

          <aside className={`${styles.panel} ${styles.side}`}>
            <section aria-labelledby="makao-rules">
              <h2 id="makao-rules" className={makaoStyles.rulesTitle}>
                Zasady w skrócie
              </h2>
              <ul className={makaoStyles.rules}>
                <li>Po 5 kart, zagrywasz kartę w kolorze lub figurze karty ze stosu.</li>
                <li>2 i 3 oraz król kier i pik: następny dobiera 2, 3 lub 5 kart, kary można przebić.</li>
                <li>4: następny czeka kolejkę (czwórką można odpowiedzieć).</li>
                <li>Walet żąda figury 5 do 10, as żąda koloru. Dama pasuje na wszystko.</li>
                <li>Przedostatnią kartę ogłaszasz słowem Makao. Kto pierwszy skończy, wygrywa.</li>
                <li>Wyjście z gry przed końcem traci wpisowe.</li>
              </ul>
            </section>

            <div className={styles.summary}>
              <p className={styles.summaryLabel}>Pula do wygrania</p>
              <p className={styles.summaryValue}>
                {formatChips(pool)} żetonów
              </p>
              <p className={makaoStyles.summaryNote}>
                Ty + {botCount} {botCount === 1 ? 'bot' : 'boty'} {makaoDifficultyLabel(difficulty)}
              </p>
            </div>

            {error && (
              <p className={styles.error} role="alert">
                {error}
              </p>
            )}

            <Button type="submit" size="large" fullWidth disabled={submitting}>
              {submitting ? 'Rozdawanie kart…' : 'Zapłać wpisowe i graj'}
            </Button>
          </aside>
        </form>
      )}
    </>
  )
}
