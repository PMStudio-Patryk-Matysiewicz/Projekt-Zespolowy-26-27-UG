import { useCallback, useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'

import { ApiError } from '../api/client'
import { toFormErrors } from '../api/errors'
import { getRace, openRace, runRace, type PlacedBet, type Race } from '../api/racing'
import BetSlip from '../components/racing/BetSlip'
import HorseTable, { type Pick } from '../components/racing/HorseTable'
import RaceHeader from '../components/racing/RaceHeader'
import RaceLive from '../components/racing/RaceLive'
import RaceResult from '../components/racing/RaceResult'
import Button from '../components/ui/Button'
import { reloadBalance, useAnnouncedBalance } from '../hooks/balanceEvents'
import { useWallet } from '../hooks/useWallet'
import { openRaceError, racePath, RACING_PATH } from '../racing'
import styles from './RacingPage.module.css'

type Load = { status: 'loading' } | { status: 'ready'; race: Race } | { status: 'missing' } | { status: 'error' }

// betting: the field, the odds and the bet slip. live: the replay of the run. result: places and payouts.
type Phase = 'betting' | 'live' | 'result'

const phaseOf = (race: Race): Phase => (race.status === 'open' ? 'betting' : 'result')

// /gry/wyscigi/<id>: one race. The race comes with the navigation right after it was drawn;
// after a refresh it is read again (GET /api/racing/races/<id>). A race that has already been
// run opens on its result.
export default function RacePage() {
  const { raceId } = useParams()
  const id = Number(raceId)
  // A new id mounts a new view, so its state starts fresh.
  return <RaceView key={raceId} id={Number.isInteger(id) && id > 0 ? id : null} />
}

function RaceView({ id }: { id: number | null }) {
  const navigate = useNavigate()
  const location = useLocation()
  const wallet = useAnnouncedBalance(useWallet())
  const passed = (location.state as { race?: Race } | null)?.race
  const [load, setLoad] = useState<Load>(() =>
    id === null ? { status: 'missing' } : passed?.id === id ? { status: 'ready', race: passed } : { status: 'loading' },
  )
  const [phase, setPhase] = useState<Phase>(() => (passed?.id === id && passed ? phaseOf(passed) : 'betting'))
  const [replay, setReplay] = useState(0) // a new number restarts the replay from the start
  const [picked, setPicked] = useState<Pick | null>(null)
  const [running, setRunning] = useState(false)
  const [opening, setOpening] = useState(false)
  const [error, setError] = useState<string>()
  // The payouts are in the wallet as soon as the race is run; the top bar shows them only
  // after the replay, so the balance does not give the result away.
  const payoutsHidden = useRef(false)

  // The race in the history entry is a snapshot from the moment it was drawn. The browser keeps it
  // for a reload and for Back, when it is stale (bets, the run), so it is used once and dropped.
  const hasPassed = passed !== undefined
  useEffect(() => {
    if (hasPassed) navigate(location.pathname, { replace: true, state: null })
  }, [hasPassed, navigate, location.pathname])

  const needsLoad = load.status === 'loading'
  useEffect(() => {
    if (!needsLoad || id === null) return
    let active = true
    getRace(id)
      .then((race) => {
        if (!active) return
        setLoad({ status: 'ready', race })
        setPhase(phaseOf(race))
      })
      .catch((err) => {
        if (!active) return
        setLoad(err instanceof ApiError && err.status === 404 ? { status: 'missing' } : { status: 'error' })
      })
    return () => {
      active = false
    }
  }, [id, needsLoad])

  const showResult = useCallback(() => {
    setPhase('result')
    if (payoutsHidden.current) {
      payoutsHidden.current = false
      void reloadBalance()
    }
  }, [])

  async function newRace() {
    if (opening) return
    setOpening(true)
    setError(undefined)
    try {
      const race = await openRace()
      navigate(racePath(race.id), { state: { race } })
    } catch (err) {
      setError(openRaceError(err))
      setOpening(false)
    }
  }

  function placed(bet: PlacedBet) {
    if (load.status !== 'ready') return
    const { balance: _balance, ...stored } = bet
    setLoad({ status: 'ready', race: { ...load.race, bets: [...load.race.bets, stored] } })
  }

  async function start() {
    if (id === null || running) return
    setRunning(true)
    setError(undefined)
    try {
      const race = await runRace(id)
      payoutsHidden.current = true
      setLoad({ status: 'ready', race })
      setPicked(null)
      setPhase('live')
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        // Run already (e.g. in another tab): show how it ended.
        try {
          const race = await getRace(id)
          setLoad({ status: 'ready', race })
          setPhase(phaseOf(race))
        } catch {
          setError('Ten wyścig już się odbył. Odśwież stronę, aby zobaczyć wynik.')
        }
      } else {
        setError(toFormErrors(err, []).form ?? 'Nie udało się rozpocząć wyścigu.')
      }
    } finally {
      setRunning(false)
    }
  }

  if (load.status !== 'ready') {
    return (
      <div className={styles.center}>
        {load.status === 'loading' && (
          <p role="status" className={styles.muted}>
            Ładowanie wyścigu…
          </p>
        )}
        {load.status === 'missing' && (
          <>
            <p role="alert" className={styles.error}>
              Nie znaleziono tego wyścigu.
            </p>
            <Button to={RACING_PATH}>Losuj nowy wyścig</Button>
          </>
        )}
        {load.status === 'error' && (
          <p role="alert" className={styles.error}>
            Nie udało się wczytać wyścigu. Odśwież stronę, aby spróbować ponownie.
          </p>
        )}
      </div>
    )
  }

  const race = load.race
  const errorBanner = error && (
    <p role="alert" className={`${styles.error} ${styles.banner}`}>
      {error}
    </p>
  )

  return (
    <>
      <RaceHeader
        race={race}
        phase={phase}
        onNewRace={phase === 'betting' ? newRace : undefined}
        opening={opening}
      />
      {errorBanner}

      {phase === 'betting' && (
        <div className={styles.betting}>
          <HorseTable race={race} picked={picked} onPick={setPicked} />
          <BetSlip
            race={race}
            balance={wallet.status === 'ready' ? wallet.balance : undefined}
            picked={picked}
            onPick={setPicked}
            onPlaced={placed}
            onRun={start}
            running={running}
          />
        </div>
      )}

      {phase === 'live' && <RaceLive key={replay} race={race} onDone={showResult} />}

      {phase === 'result' && (
        <RaceResult
          race={race}
          onReplay={() => {
            setReplay((count) => count + 1)
            setPhase('live')
          }}
          onNewRace={newRace}
          opening={opening}
        />
      )}
    </>
  )
}
