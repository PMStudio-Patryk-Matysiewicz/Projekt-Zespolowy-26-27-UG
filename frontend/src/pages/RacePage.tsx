import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'

import { ApiError } from '../api/client'
import { getRace, openRace, type Race } from '../api/racing'
import HorseTable from '../components/racing/HorseTable'
import RaceHeader from '../components/racing/RaceHeader'
import Button from '../components/ui/Button'
import { openRaceError, racePath, RACING_PATH } from '../racing'
import styles from './RacingPage.module.css'

type Load = { status: 'loading' } | { status: 'ready'; race: Race } | { status: 'missing' } | { status: 'error' }

// /gry/wyscigi/<id>: one race — the horses, the track and the odds. The race comes with the
// navigation right after it was drawn; after a refresh it is read again (GET /api/racing/races/<id>).
export default function RacePage() {
  const { raceId } = useParams()
  const id = Number(raceId)
  // A new id mounts a new view, so its state starts fresh.
  return <RaceView key={raceId} id={Number.isInteger(id) && id > 0 ? id : null} />
}

function RaceView({ id }: { id: number | null }) {
  const navigate = useNavigate()
  const location = useLocation()
  const passed = (location.state as { race?: Race } | null)?.race
  const [load, setLoad] = useState<Load>(() =>
    id === null ? { status: 'missing' } : passed?.id === id ? { status: 'ready', race: passed } : { status: 'loading' },
  )
  const [opening, setOpening] = useState(false)
  const [error, setError] = useState<string>()

  const needsLoad = load.status === 'loading'
  useEffect(() => {
    if (!needsLoad || id === null) return
    let active = true
    getRace(id)
      .then((race) => active && setLoad({ status: 'ready', race }))
      .catch((err) => {
        if (!active) return
        setLoad(err instanceof ApiError && err.status === 404 ? { status: 'missing' } : { status: 'error' })
      })
    return () => {
      active = false
    }
  }, [id, needsLoad])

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

  return (
    <>
      <RaceHeader race={load.race} onNewRace={newRace} opening={opening} />
      {error && (
        <p role="alert" className={`${styles.error} ${styles.banner}`}>
          {error}
        </p>
      )}
      <HorseTable race={load.race} />
    </>
  )
}
