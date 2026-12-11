import { laneColors } from '../../racing'
import styles from './LaneChip.module.css'

type LaneChipProps = {
  lane: number
  round?: boolean // the runner on the track instead of the saddle cloth
  className?: string
}

// Lane number in the colour of its saddle cloth. Read as "Tor N".
export default function LaneChip({ lane, round = false, className = '' }: LaneChipProps) {
  return (
    <span
      className={[styles.chip, round ? styles.round : '', className].filter(Boolean).join(' ')}
      style={laneColors(lane)}
      aria-label={`Tor ${lane}`}
      role="img"
    >
      {lane}
    </span>
  )
}
