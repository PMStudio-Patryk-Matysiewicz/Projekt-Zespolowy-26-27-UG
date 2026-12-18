import { useState } from 'react'

import type { MakaoGame } from '../../api/makao'
import { makaoDifficultyLabel } from '../../makao'
import { formatChips } from '../../format'
import { ArrowLeftIcon, CardsIcon, CoinIcon } from '../icons'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import styles from './Makao.module.css'

type MakaoHeaderProps = {
  game: MakaoGame
  onLeave: () => void
  pending: boolean
}

export default function MakaoHeader({ game, onLeave, pending }: MakaoHeaderProps) {
  const [confirming, setConfirming] = useState(false)
  const over = game.phase === 'finished'
  const bots = game.players.length - 1

  return (
    <header className={styles.header}>
      <div className={styles.left}>
        <Button to="/lobby" variant="secondary" size="small" onClick={(event) => {
          // A game in progress is only left on purpose: the entry fee is lost.
          if (!over) {
            event.preventDefault()
            setConfirming(true)
          }
        }}>
          <ArrowLeftIcon className={styles.backIcon} />
          Lobby
        </Button>
        <h1 className={styles.title}>
          <CardsIcon className={styles.titleIcon} />
          Makao
        </h1>
        <ul className={styles.tags}>
          <li>
            <Badge dot={false}>Partia #{game.id}</Badge>
          </li>
          <li>
            <Badge tone="gold" dot={false}>
              Pula {formatChips(game.pool)}
            </Badge>
          </li>
          <li>
            <Badge dot={false}>Wpisowe {formatChips(game.fee)}</Badge>
          </li>
          <li>
            <Badge tone="blue" dot={false}>
              {bots} {bots === 1 ? 'bot' : 'boty'}: {makaoDifficultyLabel(game.bot_difficulty)}
            </Badge>
          </li>
        </ul>
      </div>

      <div className={styles.right}>
        <p className={styles.balance}>
          <CoinIcon className={styles.coin} />
          <span className={styles.amount}>{formatChips(game.balance)}</span>
          <span className={styles.unit}>żetonów</span>
        </p>

        {confirming ? (
          <p className={styles.leaveConfirm} role="alert">
            Wyjście z gry traci wpisowe ({formatChips(game.fee)}).
            <Button variant="danger" size="small" onClick={onLeave} disabled={pending}>
              Wyjdź i strać wpisowe
            </Button>
            <Button variant="secondary" size="small" onClick={() => setConfirming(false)}>
              Zostań w grze
            </Button>
          </p>
        ) : (
          <Button
            variant="secondary"
            size="small"
            onClick={() => (over ? onLeave() : setConfirming(true))}
            disabled={pending}
          >
            {over ? 'Zamknij grę' : 'Opuść grę'}
          </Button>
        )}
      </div>
    </header>
  )
}
