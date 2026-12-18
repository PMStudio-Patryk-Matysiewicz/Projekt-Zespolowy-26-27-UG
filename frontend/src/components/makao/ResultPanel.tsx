import type { MakaoGame } from '../../api/makao'
import { formatChips, formatSignedChips } from '../../format'
import { playerName } from '../../makao'
import Button from '../ui/Button'
import styles from './Makao.module.css'

type ResultPanelProps = {
  game: MakaoGame
  onPlayAgain: () => void
  onLobby: () => void
  pending: boolean
}

// Shown under the table when the game is over: who won and what it did to the balance.
export default function ResultPanel({ game, onPlayAgain, onLobby, pending }: ResultPanelProps) {
  const result = game.result
  if (!result) return null

  return (
    <section className={styles.result} aria-labelledby="makao-result">
      <h2 id="makao-result" className={`${styles.resultTitle} ${result.won ? styles.won : styles.lost}`}>
        {result.won ? 'Wygrałeś!' : 'Przegrana'}
      </h2>
      <p className={styles.resultText}>
        {result.won
          ? `Zabierasz całą pulę: ${formatChips(result.payout)} żetonów (${formatSignedChips(result.net)} względem wpisowego).`
          : `${playerName(game.winner ?? '')} zabiera pulę ${formatChips(game.pool)} żetonów. Tracisz wpisowe: ${formatChips(game.fee)}.`}
      </p>
      <div className={styles.resultActions}>
        <Button onClick={onPlayAgain} disabled={pending}>
          Zagraj ponownie
        </Button>
        <Button variant="secondary" onClick={onLobby} disabled={pending}>
          Wróć do lobby
        </Button>
      </div>
    </section>
  )
}
