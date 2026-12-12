import { Link } from 'react-router'

import BonusBanner from '../components/lobby/BonusBanner'
import RecentGames from '../components/lobby/RecentGames'
import GameCard from '../components/lobby/GameCard'
import RankingTop from '../components/lobby/RankingTop'
import { games } from '../games'
import styles from './LobbyPage.module.css'

// Recent games are not connected yet, so they show their layout with an empty state
// instead of made-up numbers. The ranking panel shows the top 3 from GET /api/leaderboard.
export default function LobbyPage() {
  return (
    <>
      <h1 className={styles.srOnly}>Lobby</h1>

      <BonusBanner />

      <section aria-labelledby="games-title">
        <div className={styles.sectionHeader}>
          <h2 id="games-title" className={styles.sectionTitle}>
            Gry
          </h2>
          <span className={styles.sectionHint}>Grasz wyłącznie wirtualnymi żetonami</span>
        </div>
        <div className={styles.games}>
          {games.map((game) => (
            <GameCard key={game.id} game={game} />
          ))}
        </div>
      </section>

      <div className={styles.panels}>
        <section className={styles.panel} aria-labelledby="recent-title">
          <div className={styles.panelHeader}>
            <h2 id="recent-title" className={styles.panelTitle}>
              Ostatnie gry
            </h2>
            <Link to="/historia" className={styles.panelLink}>
              Pełna historia
            </Link>
          </div>
          <RecentGames />
        </section>

        <section className={styles.panel} aria-labelledby="ranking-title">
          <div className={styles.panelHeader}>
            <h2 id="ranking-title" className={styles.panelTitle}>
              Ranking — top 3
            </h2>
            <Link to="/ranking" className={styles.panelLink}>
              Pełny ranking
            </Link>
          </div>
          <RankingTop />
        </section>
      </div>
    </>
  )
}
