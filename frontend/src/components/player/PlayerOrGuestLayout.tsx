import { Outlet } from 'react-router'

import { useAuth } from '../../auth/AuthContext'
import { usePageHandle } from '../../hooks/usePageHandle'
import SiteHeader from '../home/SiteHeader'
import styles from './PlayerOrGuestLayout.module.css'
import PlayerLayout from './PlayerLayout'

// Layout of public pages (the ranking): a logged-in player keeps the sidebar and the top bar,
// a guest gets the site header of the home page and the page title under it.
export default function PlayerOrGuestLayout() {
  const auth = useAuth()
  const page = usePageHandle()

  if (auth.status === 'loading') {
    return (
      <p role="status" className={styles.loading}>
        Ładowanie…
      </p>
    )
  }

  if (auth.status === 'authenticated') return <PlayerLayout />

  return (
    <div className={styles.guest}>
      <SiteHeader />
      {page && (
        <header className={styles.header}>
          <h1 className={styles.title}>{page.title}</h1>
          {page.subtitle && <p className={styles.subtitle}>{page.subtitle}</p>}
        </header>
      )}
      <Outlet />
    </div>
  )
}
