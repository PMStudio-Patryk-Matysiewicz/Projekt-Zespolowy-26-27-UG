import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'

import { openRace } from '../api/racing'
import Button from '../components/ui/Button'
import { openRaceError, racePath } from '../racing'
import styles from './RacingPage.module.css'

// /gry/wyscigi: draws a new race (POST /api/racing/races) and moves to its own address,
// /gry/wyscigi/<id>, so a refresh shows the same horses and odds instead of drawing again.
export default function RacingPage() {
  const navigate = useNavigate()
  const [error, setError] = useState<string>()
  // In development StrictMode mounts the page twice; the race is drawn only once.
  const started = useRef(false)
  const mounted = useRef(false)

  const open = useCallback(() => {
    setError(undefined)
    openRace()
      .then((race) => {
        if (mounted.current) navigate(racePath(race.id), { replace: true, state: { race } })
      })
      .catch((err) => {
        if (mounted.current) setError(openRaceError(err))
      })
  }, [navigate])

  useEffect(() => {
    mounted.current = true
    if (!started.current) {
      started.current = true
      open()
    }
    return () => {
      mounted.current = false
    }
  }, [open])

  return (
    <div className={styles.center}>
      {error ? (
        <>
          <p role="alert" className={styles.error}>
            {error}
          </p>
          <Button onClick={open}>Spróbuj ponownie</Button>
        </>
      ) : (
        <p role="status" className={styles.muted}>
          Losowanie koni i liczenie kursów…
        </p>
      )}
    </div>
  )
}
