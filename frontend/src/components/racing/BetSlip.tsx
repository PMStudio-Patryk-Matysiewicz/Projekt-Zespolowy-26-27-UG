import { useState, type FormEvent } from 'react'

import { MAX_STAKE, MIN_STAKE, placeBet, type BetType, type PlacedBet, type Race } from '../../api/racing'
import { formatChips } from '../../format'
import { announceBalance } from '../../hooks/balanceEvents'
import { betTypes, entryById, formatOdds, oddsFor, payoutFor, placeBetError } from '../../racing'
import Button from '../ui/Button'
import styles from './BetSlip.module.css'
import type { Pick } from './HorseTable'
import LaneChip from './LaneChip'

const QUICK_STAKES = [10, 50, 100, 500]
const BET_TYPES: BetType[] = ['win', 'place']

type BetSlipProps = {
  race: Race
  balance: number | undefined // undefined while the wallet loads
  picked: Pick | null
  onPick: (pick: Pick | null) => void
  onPlaced: (bet: PlacedBet) => void
  onRun: () => void
  running: boolean // the run request is on its way
}

// The bet slip of an open race: the picked horse, WIN or TOP 3, the stake and what it can pay;
// below it the bets already placed and the button that starts the race.
export default function BetSlip({ race, balance, picked, onPick, onPlaced, onRun, running }: BetSlipProps) {
  const [stake, setStake] = useState(100)
  const [placing, setPlacing] = useState(false)
  const [error, setError] = useState<string>()

  const entry = picked ? entryById(race, picked.entry) : undefined
  const odds = entry && picked ? oddsFor(entry, picked.type) : null
  const valid = Number.isInteger(stake) && stake >= MIN_STAKE && stake <= MAX_STAKE
  const tooMuch = balance !== undefined && stake > balance
  const totalStake = race.bets.reduce((sum, bet) => sum + bet.amount, 0)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!picked || odds === null || !valid || tooMuch || placing) return
    setPlacing(true)
    setError(undefined)
    try {
      const bet = await placeBet(race.id, { bet_type: picked.type, entry: picked.entry, amount: stake })
      announceBalance(bet.balance)
      onPlaced(bet)
      onPick(null)
    } catch (err) {
      setError(placeBetError(err))
    } finally {
      setPlacing(false)
    }
  }

  return (
    <aside className={styles.slip} aria-labelledby="slip-title">
      <h3 id="slip-title" className={styles.title}>
        Kupon
      </h3>

      {!entry || !picked ? (
        <p className={styles.hint}>Kliknij kurs Wygrana lub Top 3 w tabeli, aby dodać konia do kuponu.</p>
      ) : (
        <form className={styles.form} onSubmit={submit} aria-label="Nowy zakład">
          <div className={styles.horse}>
            <LaneChip lane={entry.lane} />
            <span className={styles.horseName}>{entry.horse.name}</span>
            <button type="button" className={styles.clear} onClick={() => onPick(null)} aria-label="Usuń z kuponu">
              ×
            </button>
          </div>

          <div className={styles.types} role="group" aria-label="Rodzaj zakładu">
            {BET_TYPES.map((type) => {
              const typeOdds = oddsFor(entry, type)
              return (
                <button
                  key={type}
                  type="button"
                  className={`${styles.type} ${picked.type === type ? styles.typeOn : ''}`}
                  aria-pressed={picked.type === type}
                  disabled={typeOdds === null}
                  onClick={() => onPick({ entry: entry.id, type })}
                >
                  <span>{betTypes[type].label}</span>
                  <span className={styles.typeOdds}>{formatOdds(typeOdds)}</span>
                </button>
              )
            })}
          </div>
          <p className={styles.small}>Wygrywa, gdy {betTypes[picked.type].hint}.</p>

          <label className={styles.stakeLabel} htmlFor="stake">
            Stawka
          </label>
          <div className={styles.stakeRow}>
            <input
              id="stake"
              className={styles.stake}
              type="number"
              inputMode="numeric"
              min={MIN_STAKE}
              max={MAX_STAKE}
              step={1}
              value={Number.isNaN(stake) ? '' : stake}
              aria-invalid={!valid || tooMuch}
              aria-describedby="stake-help"
              onChange={(event) => setStake(event.target.valueAsNumber)}
            />
            <span className={styles.unit}>żetonów</span>
          </div>
          <div className={styles.quick}>
            {QUICK_STAKES.map((amount) => (
              <button key={amount} type="button" className={styles.quickButton} onClick={() => setStake(amount)}>
                {amount}
              </button>
            ))}
          </div>
          <p id="stake-help" className={`${styles.small} ${!valid || tooMuch ? styles.warn : ''}`}>
            {tooMuch
              ? 'Masz za mało żetonów na tę stawkę.'
              : `Od ${MIN_STAKE} do ${formatChips(MAX_STAKE)} żetonów.`}
          </p>

          <dl className={styles.payout}>
            <dt>Możliwa wypłata</dt>
            <dd>{valid && odds !== null ? formatChips(payoutFor(stake, odds)) : '—'}</dd>
          </dl>

          {error && (
            <p role="alert" className={styles.error}>
              {error}
            </p>
          )}

          <Button type="submit" fullWidth disabled={!valid || tooMuch || odds === null || placing || running}>
            {placing ? 'Stawianie…' : 'Postaw zakład'}
          </Button>
        </form>
      )}

      <section className={styles.placed} aria-labelledby="placed-title">
        <h4 id="placed-title" className={styles.subtitle}>
          Twoje zakłady {race.bets.length > 0 && `(${race.bets.length})`}
        </h4>
        {race.bets.length === 0 ? (
          <p className={styles.small}>Nie ma jeszcze zakładów. Wyścig można też obejrzeć bez zakładu.</p>
        ) : (
          <ul className={styles.bets}>
            {race.bets.map((bet) => {
              const betEntry = entryById(race, bet.entry)
              return (
                <li key={bet.id} className={styles.bet}>
                  {betEntry && <LaneChip lane={betEntry.lane} />}
                  <span className={styles.betText}>
                    <span className={styles.betHorse}>{betEntry?.horse.name ?? `#${bet.entry}`}</span>
                    <span className={styles.small}>
                      {betTypes[bet.bet_type].short} · {formatChips(bet.amount)} × {formatOdds(bet.odds)}
                    </span>
                  </span>
                  <span className={styles.betPayout}>{formatChips(payoutFor(bet.amount, bet.odds))}</span>
                </li>
              )
            })}
          </ul>
        )}
        {race.bets.length > 0 && (
          <p className={styles.total}>
            <span>Łączna stawka</span>
            <span>{formatChips(totalStake)}</span>
          </p>
        )}
      </section>

      <Button size="large" fullWidth onClick={onRun} disabled={running || placing}>
        {running ? 'Start…' : 'Start wyścigu'}
      </Button>
      <p className={styles.small}>Po starcie zakłady są zamknięte. Wynik i wypłaty liczy serwer.</p>
    </aside>
  )
}
