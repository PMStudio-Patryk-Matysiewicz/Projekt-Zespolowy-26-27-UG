import { useEffect, useState } from 'react'

import type { Race, RaceEntry, RaceEvent } from '../../api/racing'
import { formatChips } from '../../format'
import { betTypes, entryById, formatDistance, formatGap, laneColors, liveBetStatus, raceEvents, replayTicks, standingsAt } from '../../racing'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import HorseFigure from './HorseFigure'
import LaneChip from './LaneChip'
import styles from './RaceLive.module.css'

const SPEEDS = [1, 2, 4] as const
const PODIUM = [styles.first, styles.second, styles.third] // tint of the lanes of the first three at the finish
const EVENT_SHOWN_TICKS = 4 // how long a chip stays next to the horse after an event
const FINISH_PAUSE_MS = 1200 // a moment at the finish line before the result

type RaceLiveProps = {
  race: Race // a run race: trajectory and events are set
  onDone: () => void
}

// Advances the replay: `tick` grows by `speed` race seconds per real second, up to `total`.
function useReplay(total: number, tickSeconds: number, speed: number) {
  const [tick, setTick] = useState(0)
  const done = tick >= total

  useEffect(() => {
    if (done) return
    let frame = 0
    let last: number | undefined
    const step = (now: number) => {
      if (last !== undefined) {
        const seconds = Math.min(0.25, (now - last) / 1000) // a background tab does not jump ahead
        setTick((current) => Math.min(total, current + (seconds * speed) / tickSeconds))
      }
      last = now
      frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return () => cancelAnimationFrame(frame)
  }, [done, total, tickSeconds, speed])

  return tick
}

// The chip next to a horse: a fall for good, anything else for a few ticks.
function chipFor(events: RaceEvent[], entry: RaceEntry, tick: number): RaceEvent | undefined {
  return events
    .filter((event) => event.entry === entry.id && event.tick <= tick)
    .filter((event) => event.type === 'fall' || tick - event.tick < EVENT_SHOWN_TICKS)
    .at(-1)
}

// The replay of a race the server has already run: the horses move along the trajectory,
// events pop up as they happen, the order and the bets follow live.
export default function RaceLive({ race, onDone }: RaceLiveProps) {
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>(2)
  const total = replayTicks(race)
  const tick = useReplay(total, race.tick_seconds, speed)
  const atFinish = tick >= total

  useEffect(() => {
    if (!atFinish) return
    const timer = window.setTimeout(onDone, FINISH_PAUSE_MS)
    return () => window.clearTimeout(timer)
  }, [atFinish, onDone])

  const standings = standingsAt(race, tick)
  const leader = standings[0]
  const happened = race.events.filter((event) => event.tick <= tick)
  const marks: number[] = []
  for (let metres = 400; metres < race.distance; metres += 400) marks.push(metres)
  const at = (metres: number) => `${Math.min(100, (metres / race.distance) * 100)}%`

  return (
    <div className={styles.live}>
      <div className={styles.main}>
        <div className={styles.top}>
          <div>
            <p className={styles.kicker}>Prowadzi</p>
            <p className={styles.leader}>
              <LaneChip lane={leader.entry.lane} />
              <span>{leader.entry.horse.name}</span>
            </p>
          </div>

          <div className={styles.progress}>
            <p className={styles.metres}>
              <span className={styles.metresNow}>{formatChips(Math.round(Math.min(leader.metres, race.distance)))}</span>
              {' '}/ {formatDistance(race.distance)}
              <span className={styles.step}>
                {' '}
                · krok {Math.floor(tick)} z {total}
              </span>
            </p>
            <span className={styles.bar} role="progressbar" aria-label="Postęp wyścigu" aria-valuemin={0} aria-valuemax={total} aria-valuenow={Math.floor(tick)}>
              <span className={styles.barFill} style={{ width: at(leader.metres) }} />
            </span>
          </div>

          <div className={styles.controls}>
            <div className={styles.speeds} role="group" aria-label="Prędkość odtwarzania">
              {SPEEDS.map((value) => (
                <button
                  key={value}
                  type="button"
                  className={`${styles.speed} ${speed === value ? styles.speedOn : ''}`}
                  aria-pressed={speed === value}
                  onClick={() => setSpeed(value)}
                >
                  ×{value}
                </button>
              ))}
            </div>
            <Button variant="ghost" size="small" onClick={onDone}>
              Pomiń do wyniku
            </Button>
          </div>
        </div>

        <div className={styles.track} aria-hidden="true">
          <div className={styles.scale}>
            {marks.map((metres) => (
              <span key={metres} className={styles.mark} style={{ left: at(metres) }}>
                {formatDistance(metres)}
              </span>
            ))}
            <span className={`${styles.mark} ${styles.finishMark}`} style={{ left: '100%' }}>
              Meta
            </span>
          </div>
          {race.entries.map((entry) => {
            const runner = standings.find((item) => item.entry.id === entry.id)!
            const chip = chipFor(race.events, entry, tick)
            const lane = { left: at(runner.metres) }
            // Once over the line, the first three get a gold, silver or bronze lane with their place.
            const place = runner.metres >= race.distance ? entry.final_position : null
            const podium = place !== null && place <= PODIUM.length ? place : null
            return (
              <div key={entry.id} className={[styles.lane, runner.out && styles.out, podium && styles.podium, podium && PODIUM[podium - 1]].filter(Boolean).join(' ')}>
                <span className={styles.laneNo}>{entry.lane}</span>
                <div className={styles.lanePath}>
                  {marks.map((metres) => (
                    <span key={metres} className={styles.gridLine} style={{ left: at(metres) }} />
                  ))}
                  <span className={styles.finishLine} />
                  {podium ? (
                    <span className={styles.placing}>
                      {podium}. miejsce · {entry.horse.name}
                    </span>
                  ) : (
                    <span className={styles.trail} style={{ width: lane.left, background: laneColors(entry.lane).background }} />
                  )}
                  <span className={styles.runner} style={lane}>
                    <HorseFigure lane={entry.lane} running={!atFinish && !runner.out && runner.metres < race.distance} />
                    <span className={styles.runnerName}>{entry.horse.name}</span>
                    {chip && (
                      <Badge tone={raceEvents[chip.type].tone} size="small" className={styles.chip}>
                        {raceEvents[chip.type].label}
                        {chip.type === 'fall' && ' · DNF'}
                      </Badge>
                    )}
                  </span>
                </div>
              </div>
            )
          })}
        </div>

        <section className={styles.bets} aria-labelledby="live-bets-title">
          <h3 id="live-bets-title" className={styles.betsTitle}>
            Twoje zakłady
          </h3>
          {race.bets.length === 0 ? (
            <p className={styles.muted}>Bez zakładów — tylko oglądasz.</p>
          ) : (
            <ul className={styles.betList}>
              {race.bets.map((bet) => {
                const status = liveBetStatus(bet, standings)
                return (
                  <li key={bet.id} className={styles.bet}>
                    {betTypes[bet.bet_type].short} · {entryById(race, bet.entry)?.horse.name}
                    <Badge tone={status.tone} size="small">
                      {status.text}
                    </Badge>
                  </li>
                )
              })}
            </ul>
          )}
        </section>
      </div>

      <aside className={styles.side}>
        <section aria-labelledby="order-title">
          <h3 id="order-title" className={styles.sideTitle}>
            Kolejność na żywo
          </h3>
          <ol className={styles.order}>
            {standings.map((runner, index) => (
              <li key={runner.entry.id} className={`${styles.orderRow} ${runner.out ? styles.orderOut : ''}`}>
                <span className={styles.place}>{runner.out ? 'DNF' : index + 1}</span>
                <LaneChip lane={runner.entry.lane} />
                <span className={styles.orderName}>{runner.entry.horse.name}</span>
                <span className={styles.gap}>{runner.out ? 'upadek' : runner.gap === null ? '—' : formatGap(runner.gap)}</span>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="events-title">
          <h3 id="events-title" className={styles.sideTitle}>
            Zdarzenia
          </h3>
          {happened.length === 0 ? (
            <p className={styles.muted}>Na razie spokojnie.</p>
          ) : (
            <ul className={styles.events}>
              {[...happened].reverse().map((event) => {
                const info = raceEvents[event.type]
                return (
                  <li key={`${event.tick}-${event.entry}-${event.type}`} className={styles.event}>
                    <span className={styles.eventTick}>{event.tick}</span>
                    <span>
                      <span className={`${styles.eventLabel} ${styles[info.tone]}`}>
                        {entryById(race, event.entry)?.horse.name} — {info.label.toLowerCase()}
                      </span>
                      <span className={styles.eventDetail}>{info.detail(event.effect)}</span>
                    </span>
                  </li>
                )
              })}
            </ul>
          )}
        </section>
      </aside>
    </div>
  )
}

