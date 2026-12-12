import { laneColors } from '../../racing'
import styles from './HorseFigure.module.css'

// A horse on the track, running to the right: a round body with the lane number, the head on its
// neck in front, and a pair of legs in front and behind. Body and head are in the colour of the
// horse's saddle cloth (laneColors), like the lane chips. Read as "Tor N".
// While `running` it gallops in two frames, two a second: legs apart (as drawn), then legs drawn
// together with the head tilted down.
export default function HorseFigure({
  lane,
  running = false,
  className = '',
}: {
  lane: number
  running?: boolean
  className?: string
}) {
  const { background, color } = laneColors(lane)
  return (
    <svg
      className={[styles.horse, running && styles.running, className].filter(Boolean).join(' ')}
      viewBox="0 0 610 546"
      role="img"
      aria-label={`Tor ${lane}`}
    >
      <g className={styles.outline}>
        <g className={styles.front}>
          <line x1="420" y1="338" x2="565" y2="412" />
          <line x1="408" y1="366" x2="553" y2="436" />
        </g>
        <g className={styles.back}>
          <line x1="140" y1="362" x2="43" y2="512" />
          <line x1="150" y1="375" x2="70" y2="512" />
        </g>
        <g className={styles.head}>
          <line x1="383" y1="185" x2="462" y2="115" />
          <circle cx="497" cy="80" r="48" fill={background} />
        </g>
        <circle cx="275" cy="290" r="150" fill={background} />
      </g>
      <text x="275" y="296" className={styles.number} fill={color}>
        {lane}
      </text>
    </svg>
  )
}
