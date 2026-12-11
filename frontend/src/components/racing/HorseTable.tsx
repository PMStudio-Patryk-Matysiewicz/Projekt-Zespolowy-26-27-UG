import type { Race, RaceEntry } from '../../api/racing'
import { formatForm, formatOdds, likesTrack, runningStyles, trackLabels } from '../../racing'
import Badge from '../ui/Badge'
import styles from './HorseTable.module.css'

const STATS = [
  { key: 'speed', short: 'S', label: 'Szybkość' },
  { key: 'stamina', short: 'W', label: 'Wytrzymałość' },
  { key: 'consistency', short: 'K', label: 'Regularność' },
] as const

function Stats({ entry }: { entry: RaceEntry }) {
  return (
    <ul className={styles.stats}>
      {STATS.map(({ key, short, label }) => {
        const value = entry.horse[key]
        return (
          <li key={key} className={`${styles.stat} ${styles[key]}`}>
            <abbr title={label} className={styles.statShort}>
              {short}
            </abbr>
            <span
              className={styles.bar}
              role="meter"
              aria-label={label}
              aria-valuemin={1}
              aria-valuemax={100}
              aria-valuenow={value}
            >
              <span className={styles.fill} style={{ width: `${value}%` }} />
            </span>
            <span className={styles.statValue}>{value}</span>
          </li>
        )
      })}
    </ul>
  )
}

function result(entry: RaceEntry): string {
  if (entry.status === 'dnf') return 'nie ukończył'
  return entry.final_position ? `${entry.final_position}.` : '—'
}

// The field of a race in lane order: who runs, how good they are, how they feel today
// and what the bookmaker (the Monte Carlo simulation) pays for them.
export default function HorseTable({ race }: { race: Race }) {
  const finished = race.status === 'finished'

  return (
    <section className={styles.panel} aria-label="Konie w wyścigu">
      <div className={styles.scroll}>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Tor</th>
              <th scope="col">Koń</th>
              <th scope="col">Statystyki</th>
              <th scope="col" className={styles.number}>
                <abbr title="Forma dnia: powyżej 1 koń biegnie dziś szybciej niż zwykle">Forma</abbr>
              </th>
              <th scope="col" className={styles.number}>
                <abbr title="Kurs na zwycięstwo">Win</abbr>
              </th>
              <th scope="col" className={styles.number}>
                <abbr title="Kurs na miejsce w pierwszej trójce">Top 3</abbr>
              </th>
              {finished && (
                <th scope="col" className={styles.number}>
                  Wynik
                </th>
              )}
            </tr>
          </thead>
          <tbody>
            {race.entries.map((entry) => {
              const style = runningStyles[entry.horse.running_style]
              const likes = likesTrack(entry, race.track_condition)
              return (
                <tr key={entry.id}>
                  <td>
                    <span className={`${styles.lane} ${styles[`lane${entry.lane}`] ?? ''}`} aria-label={`Tor ${entry.lane}`}>
                      {entry.lane}
                    </span>
                  </td>
                  <th scope="row" className={styles.horse}>
                    <span className={styles.nameLine}>
                      <span className={styles.name}>{entry.horse.name}</span>
                      <span title={style.hint}>
                        <Badge tone={style.tone} size="small">
                          {style.label}
                        </Badge>
                      </span>
                    </span>
                    <span className={`${styles.track} ${likes ? styles.likes : ''}`}>
                      lubi tor {trackLabels[entry.horse.preferred_track]}
                      {likes && ' · dziś pasuje'}
                    </span>
                  </th>
                  <td>
                    <Stats entry={entry} />
                  </td>
                  <td className={`${styles.number} ${entry.day_form > 1 ? styles.good : ''}`}>
                    {formatForm(entry.day_form)}
                  </td>
                  <td className={`${styles.number} ${styles.odds}`}>{formatOdds(entry.win_odds)}</td>
                  <td className={`${styles.number} ${styles.place}`}>{formatOdds(entry.place_odds)}</td>
                  {finished && <td className={styles.number}>{result(entry)}</td>}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <p className={styles.legend}>
        S — szybkość, W — wytrzymałość, K — regularność. Forma powyżej 1,00 = koń biegnie dziś szybciej niż zwykle;
        kursy już ją uwzględniają. Kurs zawiera stawkę: 3.50 przy stawce 100 to wypłata 350.
      </p>
    </section>
  )
}
