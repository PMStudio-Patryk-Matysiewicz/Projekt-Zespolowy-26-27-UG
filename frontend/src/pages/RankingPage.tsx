import { getLeaderboard, LEADERBOARD_SIZE } from '../api/leaderboard'
import { useAuth } from '../auth/AuthContext'
import LeaderboardTable from '../components/leaderboard/LeaderboardTable'
import Podium from '../components/leaderboard/Podium'
import Button from '../components/ui/Button'
import { useApiData } from '../hooks/useApiData'
import { splitLeaderboard } from '../leaderboard'
import styles from './RankingPage.module.css'

// "Ranking": the top 20 players by balance. Public: guests see it too.
// The title comes from the route's handle (top bar for a player, page header for a guest).
export default function RankingPage() {
  const leaderboard = useApiData(getLeaderboard)
  const auth = useAuth()

  if (leaderboard.status === 'loading') {
    return (
      <p className={styles.message} role="status">
        Ładowanie rankingu…
      </p>
    )
  }
  if (leaderboard.status === 'error') {
    return <p className={styles.message}>Ranking jest chwilowo niedostępny. Spróbuj odświeżyć stronę.</p>
  }

  const entries = leaderboard.data
  if (entries.length === 0) {
    return <p className={styles.message}>Ranking jest jeszcze pusty — nikt nie ma jeszcze żetonów.</p>
  }

  const { podium, rest } = splitLeaderboard(entries)
  const listed = entries.some((entry) => entry.is_current_player)

  return (
    <>
      <Podium entries={podium} />
      {rest.length > 0 && <LeaderboardTable entries={rest} />}

      {auth.status === 'authenticated' && !listed && (
        <p className={styles.note}>
          Nie ma Cię jeszcze w top {LEADERBOARD_SIZE}. Graj dalej, aby awansować.
        </p>
      )}
      {auth.status === 'anonymous' && (
        <div className={styles.guest}>
          <p>Załóż konto, odbierz 5 000 żetonów na start i powalcz o miejsce w rankingu.</p>
          <Button to="/rejestracja" size="small">
            Załóż konto
          </Button>
        </div>
      )}
    </>
  )
}
