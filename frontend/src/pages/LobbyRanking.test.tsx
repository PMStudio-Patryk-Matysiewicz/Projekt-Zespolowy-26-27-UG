import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { LeaderboardEntry } from '../api/leaderboard'
import { fakeApi, json, type Handler } from '../test/fakeApi'
import { renderRoute } from '../test/renderRoute'

// Intl puts non-breaking spaces between thousands; compare with plain ones.
const plain = (text: string | null) => (text ?? '').replace(/\s+/g, ' ').trim()

const entry = (rank: number, display_name: string, balance: number, is_current_player = false): LeaderboardEntry => ({
  rank,
  display_name,
  balance,
  is_current_player,
})

const players = [
  entry(1, 'Wojtek', 48920),
  entry(2, 'kasia_l', 31400),
  entry(3, 'Zosia', 27055),
  entry(4, 'marta.w', 19870),
  entry(5, 'Kuba', 16300),
]

async function openLobby(leaderboard: Handler) {
  fakeApi({ loggedIn: true, handlers: { '/api/leaderboard': leaderboard } })
  renderRoute('/lobby')
  await screen.findByRole('heading', { name: 'Lobby' })
  return screen.getByRole('region', { name: 'Ranking — top 3' })
}

describe('Lobby: ranking panel', () => {
  it('shows the best three players with their balance and links to the full ranking', async () => {
    const panel = await openLobby(() => json(players))

    const rows = within(await within(panel).findByRole('list', { name: 'Top 3 graczy' })).getAllByRole('listitem')
    expect(rows.map((row) => plain(row.textContent))).toEqual([
      '1WOWojtek48 920',
      '2KLkasia_l31 400',
      '3ZOZosia27 055',
    ])
    expect(within(panel).getByRole('link', { name: 'Pełny ranking' })).toHaveAttribute('href', '/ranking')
  })

  it('highlights the logged-in player when they are in the top 3', async () => {
    const panel = await openLobby(() => json([players[0], entry(2, 'Kamil', 31400, true), players[2]]))

    const rows = within(await within(panel).findByRole('list')).getAllByRole('listitem')
    expect(rows[1]).toHaveAttribute('aria-current', 'true')
    expect(plain(rows[1].textContent)).toContain('Kamil (Ty)')
    expect(rows.filter((row) => row.hasAttribute('aria-current'))).toHaveLength(1)
  })

  it('shows fewer rows when fewer players are ranked', async () => {
    const panel = await openLobby(() => json(players.slice(0, 1)))

    expect(within(await within(panel).findByRole('list')).getAllByRole('listitem')).toHaveLength(1)
  })

  it('says when nobody is ranked yet', async () => {
    const panel = await openLobby(() => json([]))

    expect(await within(panel).findByText('Ranking pojawi się, gdy gracze rozegrają pierwsze gry.')).toBeInTheDocument()
  })

  it('says when the ranking cannot be loaded', async () => {
    const panel = await openLobby(() => json({ detail: 'Błąd' }, 500))

    expect(await within(panel).findByText('Ranking jest chwilowo niedostępny.')).toBeInTheDocument()
  })
})
