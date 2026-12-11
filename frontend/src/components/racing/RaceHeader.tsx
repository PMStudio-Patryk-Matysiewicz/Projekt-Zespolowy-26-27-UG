import { ODDS_SIMULATIONS, type Race } from '../../api/racing'
import { formatChips } from '../../format'
import { formatDistance, trackLabels } from '../../racing'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import styles from './RaceHeader.module.css'

type RaceHeaderProps = {
  race: Race
  phase: 'betting' | 'live' | 'result'
  onNewRace?: () => void // only while betting; the result has its own button
  opening?: boolean // a new race is being drawn
}

// The race card: its number, distance, track and field size, where the race is (betting, live,
// result) and, while betting, a button to draw a new race.
export default function RaceHeader({ race, phase, onNewRace, opening = false }: RaceHeaderProps) {
  const facts: [string, string][] = [
    ['Dystans', formatDistance(race.distance)],
    ['Tor', trackLabels[race.track_condition]],
    ['Konie', String(race.entries.length)],
  ]

  return (
    <section className={styles.header} aria-labelledby="race-title">
      <div className={styles.titleBlock}>
        <h2 id="race-title" className={styles.title}>
          Wyścig #{race.id}
        </h2>
        <p className={styles.subtitle}>Kursy z {formatChips(ODDS_SIMULATIONS)} symulacji Monte Carlo</p>
      </div>

      <dl className={styles.facts}>
        {facts.map(([term, value]) => (
          <div key={term} className={styles.fact}>
            <dt>{term}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>

      {phase === 'betting' && <Badge tone="green">Wyścig otwarty</Badge>}
      {phase === 'live' && <Badge tone="red">Na żywo</Badge>}
      {phase === 'result' && <Badge>Wyścig zakończony</Badge>}

      {onNewRace && (
        <Button variant="secondary" onClick={onNewRace} disabled={opening}>
          {opening ? 'Losowanie…' : 'Losuj nowy'}
        </Button>
      )}
    </section>
  )
}
