import { useEffect, useState } from 'react'
import { Navigate, useNavigate } from 'react-router'

import { ApiError } from '../api/client'
import { toFormErrors } from '../api/errors'
import {
  drawCards,
  getGame,
  leaveGame,
  playCards,
  PLAYER,
  waitTurn,
  type MakaoGame,
} from '../api/makao'
import Button from '../components/ui/Button'
import DemandPicker from '../components/makao/DemandPicker'
import GameLog from '../components/makao/GameLog'
import Hand from '../components/makao/Hand'
import MakaoHeader from '../components/makao/MakaoHeader'
import Opponents from '../components/makao/Opponents'
import ResultPanel from '../components/makao/ResultPanel'
import TablePiles from '../components/makao/TablePiles'
import { canSelect, drawLabel, playNeeds, SETUP_PATH, statusLine } from '../makao'
import makaoStyles from '../components/makao/Makao.module.css'
import styles from './MakaoTablePage.module.css'

type Load = { status: 'loading' } | { status: 'ready'; game: MakaoGame } | { status: 'missing' } | { status: 'error' }

// The Makao table: the opponents, the piles, the log and the player's hand with its buttons.
// Bots play on the server: each answer already has their moves, so the page just shows them.
// Everything comes from the server (GET /api/makao/game), so a page refresh shows the same game.
export default function MakaoTablePage() {
  const navigate = useNavigate()
  const [load, setLoad] = useState<Load>({ status: 'loading' })
  const [selected, setSelected] = useState<string[]>([])
  const [picking, setPicking] = useState<'rank' | 'suit' | null>(null)
  const [makao, setMakao] = useState(true)
  const [error, setError] = useState<string>()
  const [pending, setPending] = useState(false)

  useEffect(() => {
    let active = true
    getGame()
      .then((game) => active && setLoad({ status: 'ready', game }))
      .catch((err) => {
        if (!active) return
        setLoad(err instanceof ApiError && err.status === 404 ? { status: 'missing' } : { status: 'error' })
      })
    return () => {
      active = false
    }
  }, [])

  // No open game (never started, or closed in another tab): set one up first.
  if (load.status === 'missing') return <Navigate to={SETUP_PATH} replace />

  if (load.status !== 'ready') {
    return (
      <div className={styles.center}>
        {load.status === 'loading' ? (
          <p role="status">Ładowanie gry…</p>
        ) : (
          <p role="alert">Nie udało się wczytać gry. Odśwież stronę, aby spróbować ponownie.</p>
        )}
      </div>
    )
  }

  const { game } = load
  const playing = game.phase === 'playing'
  const myTurn = playing && game.turn === PLAYER
  const needs = playNeeds(game, selected)

  // Sends one request; the answer is the whole new game.
  async function run(request: () => Promise<MakaoGame>) {
    if (pending) return
    setError(undefined)
    setPending(true)
    try {
      const next = await request()
      setLoad({ status: 'ready', game: next })
      setSelected([])
      setPicking(null)
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setLoad({ status: 'missing' })
      } else if (err instanceof ApiError && err.status === 409) {
        // The game is over (e.g. finished in another tab): show it as the server has it.
        getGame()
          .then((fresh) => setLoad({ status: 'ready', game: fresh }))
          .catch(() => setLoad({ status: 'error' }))
      } else {
        const { fields, form } = toFormErrors(err, ['cards', 'demand'])
        setError(fields.cards ?? fields.demand ?? form)
      }
    } finally {
      setPending(false)
    }
  }

  function toggle(code: string) {
    setError(undefined)
    setPicking(null)
    setSelected((current) => {
      if (current.includes(code)) {
        // Taking back the first card clears the choice: the others only fit it.
        return current[0] === code ? [] : current.filter((c) => c !== code)
      }
      return canSelect(game, current, code) ? [...current, code] : current
    })
  }

  function play(demand?: string) {
    void run(() => playCards({ cards: selected, demand, makao: needs.makao && makao }))
  }

  function startPlay() {
    if (selected.length === 0) return
    if (needs.demand) setPicking(needs.demand)
    else play()
  }

  async function leave(next: string) {
    if (pending) return
    setError(undefined)
    setPending(true)
    try {
      await leaveGame()
      navigate(next)
    } catch (err) {
      // 404: already closed somewhere else, so there is nothing left to leave.
      if (err instanceof ApiError && err.status === 404) navigate(next)
      else {
        setError(toFormErrors(err, []).form)
        setPending(false)
      }
    }
  }

  return (
    <div className={styles.page}>
      <MakaoHeader game={game} onLeave={() => leave('/lobby')} pending={pending} />

      <div className={styles.felt}>
        <Opponents game={game} />
        <TablePiles game={game} />
        <GameLog log={game.log} />
      </div>

      <div className={styles.controls}>
        <p className={styles.status} role="status">
          {statusLine(game)}
        </p>

        {error && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}

        {!playing && <ResultPanel game={game} onPlayAgain={() => leave(SETUP_PATH)} onLobby={() => leave('/lobby')} pending={pending} />}

        {playing && (
          <>
            <Hand game={game} selected={selected} onToggle={toggle} disabled={!myTurn || pending} />

            {picking ? (
              <DemandPicker kind={picking} onPick={(value) => play(value)} onCancel={() => setPicking(null)} disabled={pending} />
            ) : (
              <div className={makaoStyles.actions}>
                {needs.makao && (
                  <label className={makaoStyles.makao}>
                    <input type="checkbox" checked={makao} onChange={(event) => setMakao(event.target.checked)} /> Powiedz Makao
                  </label>
                )}
                <Button onClick={startPlay} disabled={!myTurn || pending || selected.length === 0}>
                  Zagraj
                </Button>
                {game.actions.wait ? (
                  <Button variant="secondary" onClick={() => void run(waitTurn)} disabled={!myTurn || pending}>
                    Czekaj
                  </Button>
                ) : (
                  <Button variant="secondary" onClick={() => void run(drawCards)} disabled={!myTurn || pending || !game.actions.draw}>
                    {drawLabel(game)}
                  </Button>
                )}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}
