import type { BetType, Race, RaceEntry } from '../../api/racing'
import { betTypes, formatForm, formatOdds, likesTrack, oddsFor, runningStyles, trackLabels } from '../../racing'
import Badge from '../ui/Badge'
import styles from './HorseTable.module.css'
import LaneChip from './LaneChip'

const STATS = [
  { key: 'speed', short: 'S', label: 'Szybkość' },
  { key: 'stamina', short: 'W', label: 'Wytrzymałość' },
  { key: 'consistency', short: 'K', label: 'Regularność' },
] as const

export type Pick = { entry: number; type: BetType }

type HorseTableProps = {
  race: Race
  // While the race is open: the odds are buttons that put the horse on the bet slip.
  picked?: Pick | null
  onPick?: (pick: Pick) => void
}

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


// The field of a race in lane order: who runs, how good they are, how they feel today
// and what the bookmaker (the Monte Carlo simulation) pays for them.
export default function HorseTable({ race, picked = null, onPick }: HorseTableProps) {
  const pickable = race.status === 'open' && onPick !== undefined

  function oddsCell(entry: RaceEntry, type: BetType) {
    const odds = oddsFor(entry, type)
    const className = `${styles.number} ${type === 'win' ? styles.odds : styles.place}`
    if (!pickable || odds === null) return <td className={className}>{formatOdds(odds)}</td>
    const selected = picked?.entry === entry.id && picked.type === type
    return (
      <td className={className}>
        <button
          type="button"
          className={`${styles.pick} ${selected ? styles.picked : ''}`}
          aria-pressed={selected}
          aria-label={`${entry.horse.name}: ${betTypes[type].label.toLowerCase()}, kurs ${formatOdds(odds)}`}
          onClick={() => onPick({ entry: entry.id, type })}
        >
          {formatOdds(odds)}
        </button>
      </td>
    )
  }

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
                <abbr title="Kurs na zwycięstwo">Wygrana</abbr>
              </th>
              <th scope="col" className={styles.number}>
                <abbr title="Kurs na miejsce w pierwszej trójce">Top 3</abbr>
              </th>
            </tr>
          </thead>
          <tbody>
            {race.entries.map((entry) => {
              const style = runningStyles[entry.horse.running_style]
              const likes = likesTrack(entry, race.track_condition)
              return (
                <tr key={entry.id} className={picked?.entry === entry.id ? styles.current : undefined}>
                  <td>
                    <LaneChip lane={entry.lane} />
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
                  {oddsCell(entry, 'win')}
                  {oddsCell(entry, 'place')}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <p className={styles.legend}>
        S — szybkość, W — wytrzymałość, K — regularność. Forma powyżej 1,00 = koń biegnie dziś szybciej niż zwykle;
        kursy już ją uwzględniają. Kurs zawiera stawkę: 3.50 przy stawce 100 to wypłata 350.
        {pickable && ' Kliknij kurs, aby dodać konia do kuponu.'}
      </p>
    </section>
  )
}
