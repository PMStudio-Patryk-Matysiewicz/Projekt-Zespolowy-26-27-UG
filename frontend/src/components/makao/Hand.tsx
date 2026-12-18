import type { MakaoGame } from '../../api/makao'
import { cardName, parseCard } from '../../cards'
import { canSelect } from '../../makao'
import PlayingCard from '../casino/PlayingCard'
import styles from './Makao.module.css'

type HandProps = {
  game: MakaoGame
  selected: string[]
  onToggle: (code: string) => void
  disabled: boolean
}

// The player's cards as buttons. The ones that can be played now are enabled; a chosen card is raised.
export default function Hand({ game, selected, onToggle, disabled }: HandProps) {
  return (
    <ul className={styles.hand} aria-label="Twoja ręka">
      {game.hand.map((code) => {
        const card = parseCard(code)
        const chosen = selected.includes(code)
        return (
          <li key={code}>
            <button
              type="button"
              className={styles.cardButton}
              aria-pressed={chosen}
              aria-label={card ? cardName(card) : code}
              disabled={disabled || !canSelect(game, selected, code)}
              onClick={() => onToggle(code)}
            >
              <PlayingCard code={code} size="medium" />
            </button>
          </li>
        )
      })}
    </ul>
  )
}
