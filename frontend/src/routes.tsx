import { Navigate, type RouteObject } from 'react-router'

import App from './App'
import ProtectedRoute, { LOGIN_PATH } from './auth/ProtectedRoute'
import PlayerLayout from './components/player/PlayerLayout'
import PlayerOrGuestLayout from './components/player/PlayerOrGuestLayout'
import BlackjackSetupPage from './pages/BlackjackSetupPage'
import BlackjackTablePage from './pages/BlackjackTablePage'
import type { PageHandle } from './components/player/TopBar'
import HistoryPage from './pages/HistoryPage'
import HomePage from './pages/HomePage'
import LobbyPage from './pages/LobbyPage'
import LoginPage from './pages/LoginPage'
import MakaoSetupPage from './pages/MakaoSetupPage'
import MakaoTablePage from './pages/MakaoTablePage'
import NotFoundPage from './pages/NotFoundPage'
import ProfilePage from './pages/ProfilePage'
import RacePage from './pages/RacePage'
import RacingPage from './pages/RacingPage'
import RankingPage from './pages/RankingPage'
import RegisterPage from './pages/RegisterPage'
import WalletPage from './pages/WalletPage'

const racingHandle: PageHandle = {
  title: 'Wyścigi konne',
  subtitle: 'Konie, warunki na torze i kursy z symulacji Monte Carlo',
}

// One list of routes for the app (createBrowserRouter) and tests (createMemoryRouter).
export const routes: RouteObject[] = [
  {
    path: '/',
    Component: App,
    children: [
      { index: true, Component: HomePage },
      { path: 'rejestracja', Component: RegisterPage },
      { path: 'logowanie', Component: LoginPage },
      // English alias, so /login from the task description also works.
      { path: 'login', element: <Navigate to={LOGIN_PATH} replace /> },
      {
        // Public pages: a player sees them with the sidebar and top bar, a guest with the site header.
        Component: PlayerOrGuestLayout,
        children: [
          {
            path: 'ranking',
            Component: RankingPage,
            handle: { title: 'Ranking', subtitle: 'Top 20 graczy według salda — widoczny także dla gości' } satisfies PageHandle,
          },
        ],
      },
      {
        // Pages of a logged-in player: anonymous visitors are sent to the login page.
        Component: ProtectedRoute,
        children: [
          {
            // They share the sidebar and the top bar with the balance.
            Component: PlayerLayout,
            children: [
              { path: 'lobby', Component: LobbyPage },
              { path: 'gry/blackjack', Component: BlackjackSetupPage },
              { path: 'gry/makao', Component: MakaoSetupPage },
              {
                path: 'portfel',
                Component: WalletPage,
                handle: { title: 'Portfel', subtitle: 'Saldo, bonus dzienny i historia transakcji' } satisfies PageHandle,
              },
              {
                path: 'profil',
                Component: ProfilePage,
                handle: { title: 'Profil', subtitle: 'Nazwa wyświetlana i hasło' } satisfies PageHandle,
              },
              {
                path: 'historia',
                Component: HistoryPage,
                handle: {
                  title: 'Historia gier',
                  subtitle: 'Wszystkie rozegrane rundy Blackjacka, partie Makao i zakłady na wyścigach',
                } satisfies PageHandle,
              },
              {
                // Opens a new race and moves to its address; /:raceId shows one race after a refresh too.
                path: 'gry/wyscigi',
                handle: racingHandle,
                children: [
                  { index: true, Component: RacingPage },
                  { path: ':raceId', Component: RacePage },
                ],
              },
            ],
          },
          // The table fills the whole screen: no sidebar.
          { path: 'gry/blackjack/stol', Component: BlackjackTablePage },
          { path: 'gry/makao/stol', Component: MakaoTablePage },
        ],
      },
      { path: '*', Component: NotFoundPage },
    ],
  },
]
