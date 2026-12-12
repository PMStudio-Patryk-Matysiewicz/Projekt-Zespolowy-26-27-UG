import { laneColors } from '../../racing'
import styles from './LaneChip.module.css'

type LaneChipProps = {
  lane: number
  className?: string
}

// Lane number in the colour of its saddle cloth. Read as "Tor N".
// On the track the horse itself is drawn instead (HorseFigure).
export default function LaneChip({ lane, className = '' }: LaneChipProps) {
  return (
    <span
      className={[styles.chip, className].filter(Boolean).join(' ')}
      style={laneColors(lane)}
      aria-label={`Tor ${lane}`}
      role="img"
    >
      {lane}
    </span>
  )
}
