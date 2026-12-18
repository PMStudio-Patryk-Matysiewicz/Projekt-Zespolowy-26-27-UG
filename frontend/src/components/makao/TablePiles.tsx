import type { MakaoGame } from '../../api/makao'
import { cardsCount, demandText, playerName } from '../../makao'
import PlayingCard from '../casino/PlayingCard'
import Badge from '../ui/Badge'
import styles from './Makao.module.css'

// The draw pile, the top card of the discard pile and what is pending: a penalty, waiting or a demand.
export default function TablePiles({ game }: { game: MakaoGame }) {
  const { penalty, skip, demand } = game

  return (
    <div className={styles.center}>
      <div className={styles.pileBox}>
        <PlayingCard size="large" />
        <span className={styles.pileLabel}>Talia: {game.pile}</span>
      </div>

      <div className={styles.pileBox}>
        <PlayingCard code={game.top} size="large" />
        <span className={styles.pileLabel}>Stos</span>
      </div>

      <div className={styles.chips} aria-label="Na stole">
        {penalty > 0 && (
          <Badge tone="red" dot={false}>
            Kara: {cardsCount(penalty)}
          </Badge>
        )}
        {skip > 0 && (
          <Badge tone="gold" dot={false}>
            Czwórka: {skip === 1 ? '1 kolejka' : `${skip} kolejki`} pauzy
          </Badge>
        )}
        {demand && (
          <Badge tone="blue" dot={false}>
            Żądanie {demandText(demand.value)}
            {demand.turns_left !== undefined && ` (jeszcze ${demand.turns_left} ${demand.turns_left === 1 ? 'ruch' : 'ruchy'})`}
          </Badge>
        )}
        <Badge dot={false}>{game.turn ? `Ruch: ${playerName(game.turn)}` : 'Koniec partii'}</Badge>
      </div>
    </div>
  )
}
