import { PLAYER, type MakaoGame } from '../../api/makao'
import { cardsCount, playerName } from '../../makao'
import PlayingCard from '../casino/PlayingCard'
import styles from './Makao.module.css'

const SHOWN_BACKS = 5

// The bots: how many cards each holds (their cards stay face down) and whose turn it is.
export default function Opponents({ game }: { game: MakaoGame }) {
  const bots = game.players.filter((p) => p.id !== PLAYER)

  return (
    <ul className={styles.opponents} aria-label="Przeciwnicy">
      {bots.map((bot) => (
        <li key={bot.id} className={styles.opponent} aria-current={game.turn === bot.id ? 'true' : undefined}>
          <span className={styles.opponentName}>{playerName(bot.id)}</span>
          <span className={styles.fan} aria-hidden="true">
            {Array.from({ length: Math.min(bot.cards, SHOWN_BACKS) }, (_, index) => (
              <PlayingCard key={index} size="small" />
            ))}
          </span>
          <span className={styles.opponentCount}>{cardsCount(bot.cards)}</span>
          {bot.cards === 1 && game.phase === 'playing' && <span className={styles.opponentWarning}>Makao!</span>}
          {game.winner === bot.id && <span className={styles.opponentWarning}>Wygrywa</span>}
        </li>
      ))}
    </ul>
  )
}
