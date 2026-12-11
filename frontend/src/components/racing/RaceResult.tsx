import type { Bet, Race, RaceEntry } from '../../api/racing'
import { formatChips, formatSignedChips } from '../../format'
import { betOutcome, betTypes, entryById, finishingOrder, formatOdds, formatRaceTime, raceBalance, raceEvents } from '../../racing'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import LaneChip from './LaneChip'
import styles from './RaceResult.module.css'

type RaceResultProps = {
  race: Race // a run race
  onReplay: () => void
  onNewRace: () => void
  opening: boolean // a new race is being drawn
}

const PODIUM = [
  { place: 2, label: '2. miejsce', className: 'second' },
  { place: 1, label: '1. miejsce', className: 'first' },
  { place: 3, label: '3. miejsce', className: 'third' },
] as const

function TrophyIcon() {
  return (
    <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
      <path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0V4ZM7 6H4v2a3 3 0 0 0 3 3M17 6h3v2a3 3 0 0 1-3 3" />
    </svg>
  )
}

function BetCard({ bet, race }: { bet: Bet; race: Race }) {
  const entry = entryById(race, bet.entry)
  const won = bet.status === 'won'
  const net = (bet.payout ?? 0) - bet.amount
  return (
    <li className={`${styles.betCard} ${won ? styles.won : ''}`}>
      <div className={styles.betTop}>
        <span className={styles.betType}>{betTypes[bet.bet_type].label}</span>
        {bet.status === 'pending' ? (
          <Badge>Nierozliczony</Badge>
        ) : (
          <Badge tone={won ? 'green' : 'red'}>{won ? 'Wygrany' : 'Przegrany'}</Badge>
        )}
      </div>
      {entry && (
        <p className={styles.betHorse}>
          <LaneChip lane={entry.lane} />
          {entry.horse.name}
        </p>
      )}
      <p className={styles.betMath}>
        <span>
          {formatChips(bet.amount)} × {formatOdds(bet.odds)}
        </span>
        <span className={net > 0 ? styles.plus : styles.minus}>{formatSignedChips(net)}</span>
      </p>
      <p className={styles.betWhy}>{betOutcome(bet, entry)}</p>
    </li>
  )
}

function eventsOf(race: Race, entry: RaceEntry) {
  return race.events.filter((event) => event.entry === entry.id)
}

// After the race: the podium, the full result with times and events, and what the bets paid.
export default function RaceResult({ race, onReplay, onNewRace, opening }: RaceResultProps) {
  const order = finishingOrder(race)
  const balance = raceBalance(race.bets)

  return (
    <div className={styles.result}>
      <div className={styles.main}>
        <ol className={styles.podium} aria-label="Podium">
          {PODIUM.map(({ place, label, className }) => {
            const entry = order.find((item) => item.final_position === place)
            if (!entry) return null
            return (
              <li key={place} className={`${styles.step} ${styles[className]}`} value={place}>
                <span className={styles.stepLabel}>
                  <TrophyIcon />
                  {label}
                </span>
                <span className={styles.stepHorse}>
                  <LaneChip lane={entry.lane} />
                  {entry.horse.name}
                </span>
                <span className={styles.stepFacts}>
                  {entry.finish_time !== null && formatRaceTime(entry.finish_time)} · kurs {formatOdds(entry.win_odds)}
                </span>
              </li>
            )
          })}
        </ol>

        <section className={styles.panel} aria-label="Wyniki wyścigu">
          <div className={styles.scroll}>
            <table className={styles.table}>
              <thead>
                <tr>
                  <th scope="col">Miejsce</th>
                  <th scope="col">Koń</th>
                  <th scope="col" className={styles.number}>
                    Czas
                  </th>
                  <th scope="col" className={styles.number}>
                    Kurs na wygraną
                  </th>
                  <th scope="col">Zdarzenia</th>
                </tr>
              </thead>
              <tbody>
                {order.map((entry) => {
                  const dnf = entry.status === 'dnf' || entry.final_position === null
                  return (
                    <tr key={entry.id}>
                      <td className={dnf ? styles.dnf : styles.position}>{dnf ? 'DNF' : `${entry.final_position}.`}</td>
                      <th scope="row" className={styles.horseCell}>
                        <span className={styles.horse}>
                          <LaneChip lane={entry.lane} />
                          <span className={dnf ? styles.dnfName : undefined}>{entry.horse.name}</span>
                        </span>
                      </th>
                      <td className={styles.number}>{entry.finish_time === null ? '—' : formatRaceTime(entry.finish_time)}</td>
                      <td className={styles.number}>{formatOdds(entry.win_odds)}</td>
                      <td>
                        {eventsOf(race, entry).length === 0 ? (
                          <span className={styles.none}>—</span>
                        ) : (
                          <span className={styles.badges}>
                            {eventsOf(race, entry).map((event) => (
                              <Badge key={`${event.tick}-${event.type}`} tone={raceEvents[event.type].tone}>
                                {raceEvents[event.type].label}
                              </Badge>
                            ))}
                          </span>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <aside className={styles.side} aria-labelledby="result-bets-title">
        <h3 id="result-bets-title" className={styles.sideTitle}>
          Twoje zakłady
        </h3>
        {race.bets.length === 0 ? (
          <p className={styles.none}>W tym wyścigu nie było zakładów.</p>
        ) : (
          <>
            <ul className={styles.bets}>
              {race.bets.map((bet) => (
                <BetCard key={bet.id} bet={bet} race={race} />
              ))}
            </ul>
            <p className={styles.balance}>
              <span>Bilans wyścigu</span>
              <span className={balance > 0 ? styles.plus : balance < 0 ? styles.minus : undefined}>
                {formatSignedChips(balance)}
              </span>
            </p>
          </>
        )}

        <div className={styles.actions}>
          <Button variant="secondary" fullWidth onClick={onReplay}>
            Obejrzyj powtórkę
          </Button>
          <Button fullWidth onClick={onNewRace} disabled={opening}>
            {opening ? 'Losowanie…' : 'Nowy wyścig'}
          </Button>
        </div>
      </aside>
    </div>
  )
}
