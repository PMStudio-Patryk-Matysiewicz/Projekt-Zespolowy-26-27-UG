import { SUIT_SYMBOLS } from '../../cards'
import { DEMAND_RANKS, DEMAND_SUITS, suitLabel } from '../../makao'
import Button from '../ui/Button'
import styles from './Makao.module.css'

type DemandPickerProps = {
  kind: 'rank' | 'suit'
  onPick: (value: string) => void
  onCancel: () => void
  disabled: boolean
}

// After a jack (a rank from 5 to 10) or an ace (a suit): what does the player demand?
export default function DemandPicker({ kind, onPick, onCancel, disabled }: DemandPickerProps) {
  return (
    <div className={styles.picker} role="group" aria-label={kind === 'rank' ? 'Żądana figura' : 'Żądany kolor'}>
      <span className={styles.pickerLabel}>{kind === 'rank' ? 'Jaką figurę żądasz?' : 'Jaki kolor żądasz?'}</span>
      {kind === 'rank'
        ? DEMAND_RANKS.map((rank) => (
            <Button key={rank} variant="secondary" size="small" onClick={() => onPick(rank)} disabled={disabled}>
              {rank}
            </Button>
          ))
        : DEMAND_SUITS.map((suit) => (
            <Button
              key={suit}
              variant="secondary"
              size="small"
              onClick={() => onPick(suit)}
              disabled={disabled}
              aria-label={suitLabel(suit)}
            >
              {SUIT_SYMBOLS[suit]}
            </Button>
          ))}
      <Button variant="ghost" size="small" onClick={onCancel} disabled={disabled}>
        Anuluj
      </Button>
    </div>
  )
}
