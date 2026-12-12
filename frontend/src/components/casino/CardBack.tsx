import { useId } from 'react'

import styles from './CardBack.module.css'

// The pattern on the back of a card, inside its white edge (90 × 130, the shape of that inner area):
// cream line art on coral — a frame, a diamond with a ringed club in the middle, flowers in the
// corners, rays above and below the diamond and hatching beside it.
const W = 90
const H = 130
const CX = W / 2
const CY = H / 2

const diamond = (top: number, side: number, bottom: number) =>
  `M${CX} ${top} L${W - side} ${CY} L${CX} ${bottom} L${side} ${CY} Z`

const RAYS = [-18, -12, -6, 0, 6, 12, 18] // where the rays meet the frame, from the middle
const HATCH = Array.from({ length: 21 }, (_, index) => 25 + index * 4) // rows of the hatching
const CORNERS = [
  [16, 17],
  [W - 16, 17],
  [16, H - 17],
  [W - 16, H - 17],
]
const PETALS = [0, 45, 90, 135, 180, 225, 270, 315]

export default function CardBack() {
  const band = `card-back-band-${useId().replace(/[^\w-]/g, '')}` // safe inside url(#…)

  return (
    <svg className={styles.pattern} viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
      <defs>
        {/* The strip round the diamond, where the hatching goes. */}
        <clipPath id={band}>
          <path d={`${diamond(-2, -6, H + 2)} ${diamond(12, 10, H - 12)}`} clipRule="evenodd" />
        </clipPath>
      </defs>

      <rect className={styles.line} x="3.5" y="3.5" width={W - 7} height={H - 7} rx="3" />

      <g className={styles.line} clipPath={`url(#${band})`}>
        {HATCH.map((y) => (
          <line key={y} x1="4.5" y1={y} x2={W - 4.5} y2={y} />
        ))}
      </g>

      <g className={styles.line}>
        {RAYS.map((dx) => (
          <g key={dx}>
            <line x1={CX} y1="12" x2={CX + dx} y2="4" />
            <line x1={CX} y1={H - 12} x2={CX + dx} y2={H - 4} />
          </g>
        ))}
      </g>

      <path className={styles.line} d={diamond(12, 10, H - 12)} />
      <circle className={styles.line} cx={CX} cy={CY} r="20" />
      <circle className={styles.dots} cx={CX} cy={CY} r="16.5" />

      {/* The club. */}
      <g className={styles.fill}>
        <circle cx={CX} cy={CY - 6} r="4.6" />
        <circle cx={CX - 5.6} cy={CY + 1.5} r="4.6" />
        <circle cx={CX + 5.6} cy={CY + 1.5} r="4.6" />
        <path d={`M${CX - 1.2} ${CY} L${CX + 1.2} ${CY} L${CX + 3.8} ${CY + 11} L${CX - 3.8} ${CY + 11} Z`} />
      </g>

      {CORNERS.map(([x, y]) => (
        <g key={`${x}-${y}`} className={styles.line}>
          {PETALS.map((angle) => (
            <ellipse key={angle} cx={x + 4.2} cy={y} rx="3" ry="1.6" transform={`rotate(${angle} ${x} ${y})`} />
          ))}
          <circle cx={x} cy={y} r="1.6" />
        </g>
      ))}
    </svg>
  )
}
