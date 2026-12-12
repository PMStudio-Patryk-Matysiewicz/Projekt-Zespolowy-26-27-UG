import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { LeaderboardEntry } from '../api/leaderboard'
import { fakeApi, json } from '../test/fakeApi'
import { renderRoute } from '../test/renderRoute'

const URL = '/api/leaderboard'

// Intl puts non-breaking spaces between thousands; compare with plain ones.
const plain = (text: string | null) => (text ?? '').replace(/\s+/g, ' ').trim()

const names = ['Wojtek', 'kasia_l', 'Zosia', 'marta.w', 'Kuba', 'ania_z', 'Kamil', 'Tomek', 'Ola']

// The top 20: the names above first, then gracz10…gracz20; balances go down by place.
function leaderboard(me?: number): LeaderboardEntry[] {
  return Array.from({ length: 20 }, (_, index) => ({
    rank: index + 1,
    display_name: names[index] ?? `gracz${index + 1}`,
    balance: 50000 - index * 2000,
    is_current_player: index + 1 === me,
  }))
}

function apiWith(entries: LeaderboardEntry[] | (() => Response), loggedIn = false) {
  return fakeApi({
    loggedIn,
    handlers: { [URL]: typeof entries === 'function' ? entries : () => json(entries) },
  })
}

async function openRanking() {
  renderRoute('/ranking')
  return screen.findByRole('heading', { level: 1, name: 'Ranking' })
}

function podiumCards() {
  return within(screen.getByRole('list', { name: 'Podium' })).getAllByRole('listitem')
}

function tableRows() {
  const [, ...rows] = within(screen.getByRole('table', { name: 'Ranking graczy' })).getAllByRole('row')
  return rows
}

const cells = (row: HTMLElement) => within(row).getAllByRole('cell').map((cell) => plain(cell.textContent))

describe('RankingPage', () => {
  it('is public: a guest sees it with the site header, not the login page', async () => {
    apiWith(leaderboard())
    const { router } = renderRoute('/ranking')

    expect(await screen.findByRole('heading', { level: 1, name: 'Ranking' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/ranking')
    expect(screen.getByText('Top 20 graczy według salda — widoczny także dla gości')).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Główna nawigacja' })).toBeInTheDocument()
    expect(screen.queryByRole('navigation', { name: 'Menu gracza' })).not.toBeInTheDocument()
  })

  it('puts the best three on the podium in rank order', async () => {
    apiWith(leaderboard())
    await openRanking()
    await screen.findByRole('list', { name: 'Podium' })

    expect(podiumCards().map((card) => plain(card.textContent))).toEqual([
      '1. miejsceWOWojtek50 000 żetonów',
      '2. miejsceKLkasia_l48 000 żetonów',
      '3. miejsceZOZosia46 000 żetonów',
    ])
  })

  it('lists places 4 to 20 with rank, player and balance', async () => {
    apiWith(leaderboard())
    await openRanking()
    await screen.findByRole('table', { name: 'Ranking graczy' })

    expect(screen.getAllByRole('columnheader').map((th) => th.textContent)).toEqual(['#', 'Gracz', 'Saldo'])
    const rows = tableRows()
    expect(rows).toHaveLength(17)
    expect(cells(rows[0])).toEqual(['4', 'MWmarta.w', '44 000'])
    expect(cells(rows[16])).toEqual(['20', 'GRgracz20', '12 000'])
  })

  it('asks a guest to sign up and marks nobody', async () => {
    apiWith(leaderboard())
    await openRanking()
    await screen.findByRole('list', { name: 'Podium' })

    const invite = screen.getByText(/powalcz o miejsce w rankingu/).parentElement!
    expect(within(invite).getByRole('link', { name: 'Załóż konto' })).toHaveAttribute('href', '/rejestracja')
    expect(document.querySelector('[aria-current="true"]')).toBeNull()
    expect(screen.queryByText(/\(Ty\)/)).not.toBeInTheDocument()
  })

  it('shows a logged-in player the page with the sidebar and highlights their row', async () => {
    apiWith(leaderboard(7), true)
    await openRanking()
    await screen.findByRole('table', { name: 'Ranking graczy' })

    const menu = screen.getByRole('navigation', { name: 'Menu gracza' })
    expect(within(menu).getByRole('link', { name: 'Ranking' })).toHaveAttribute('aria-current', 'page')

    const mine = tableRows().filter((row) => row.getAttribute('aria-current') === 'true')
    expect(mine).toHaveLength(1)
    expect(cells(mine[0])).toEqual(['7', 'KAKamil (Ty)', '38 000'])
    expect(screen.queryByText(/Nie ma Cię jeszcze/)).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Załóż konto' })).not.toBeInTheDocument()
  })

  it('highlights the player on the podium too', async () => {
    apiWith(leaderboard(2), true)
    await openRanking()
    await screen.findByRole('list', { name: 'Podium' })

    const second = podiumCards()[1]
    expect(second).toHaveAttribute('aria-current', 'true')
    expect(plain(second.textContent)).toContain('kasia_l (Ty)')
  })

  it('tells a logged-in player outside the top 20 that they are not listed yet', async () => {
    apiWith(leaderboard(), true)
    await openRanking()

    expect(await screen.findByText('Nie ma Cię jeszcze w top 20. Graj dalej, aby awansować.')).toBeInTheDocument()
  })

  it('shows only the podium when there are three players or fewer', async () => {
    apiWith(leaderboard().slice(0, 2))
    await openRanking()
    await screen.findByRole('list', { name: 'Podium' })

    expect(podiumCards()).toHaveLength(2)
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('says when the ranking is empty', async () => {
    apiWith([])
    await openRanking()

    expect(await screen.findByText('Ranking jest jeszcze pusty — nikt nie ma jeszcze żetonów.')).toBeInTheDocument()
  })

  it('says when the ranking cannot be loaded', async () => {
    apiWith(() => json({ detail: 'Błąd' }, 500))
    await openRanking()

    expect(await screen.findByText('Ranking jest chwilowo niedostępny. Spróbuj odświeżyć stronę.')).toBeInTheDocument()
  })

  it('opens from the "browse as a guest" button on the login page', async () => {
    apiWith(leaderboard())
    const { router } = renderRoute('/logowanie')

    fireEvent.click(await screen.findByRole('link', { name: 'Przeglądaj ranking jako gość' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Ranking' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/ranking')
  })
})
