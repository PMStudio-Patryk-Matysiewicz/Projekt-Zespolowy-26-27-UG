import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { HistoryEntry, HistoryPage } from '../api/history'
import { fakeApi, json, type Handler } from '../test/fakeApi'
import { renderRoute } from '../test/renderRoute'

const URL = '/api/history?page=1&page_size=5'

// Intl puts non-breaking spaces between thousands; compare with plain ones.
const plain = (text: string | null) => (text ?? '').replace(/\s+/g, ' ').trim()

// Local time, so the expected dates do not depend on the time zone of the machine.
const at = (day: number, hour: number, minute: number) => new Date(2026, 9, day, hour, minute).toISOString()

const entries: HistoryEntry[] = [
  { game: 'blackjack', id: 12, played_at: at(19, 13, 2), stake: 200, payout: 400, result: 'win', details: { session_id: 8, round_no: 12 } },
  { game: 'blackjack', id: 11, played_at: at(19, 12, 58), stake: 100, payout: 0, result: 'loss', details: { session_id: 8, round_no: 11 } },
  {
    game: 'racing',
    id: 40,
    played_at: at(19, 12, 41),
    stake: 200,
    payout: 2840,
    result: 'win',
    details: { race_id: 2481, bet_type: 'win', horse: 'Burza', odds: 14.2 },
  },
  { game: 'blackjack', id: 9, played_at: at(19, 11, 18), stake: 100, payout: 100, result: 'push', details: { session_id: 8, round_no: 9 } },
]

function page(results: HistoryEntry[]): HistoryPage {
  return {
    summary: { games: results.length, wins: 0, win_rate: 0, staked: 0, paid_out: 0, net: 0 },
    count: results.length,
    next: null,
    previous: null,
    results,
  }
}

async function openLobby(history: Handler) {
  fakeApi({ loggedIn: true, handlers: { [URL]: history } })
  renderRoute('/lobby')
  await screen.findByRole('heading', { name: 'Lobby' })
  return screen.getByRole('region', { name: 'Ostatnie gry' })
}

describe('Lobby: recent games panel', () => {
  it('shows the newest games with date, details and what each won or lost', async () => {
    const panel = await openLobby(() => json(page(entries)))

    const rows = within(await within(panel).findByRole('list', { name: 'Ostatnie gry' })).getAllByRole('listitem')
    expect(rows.map((row) => plain(row.textContent))).toEqual([
      'Blackjack19.10, 13:02 · Stół #8 · runda 12+200',
      'Blackjack19.10, 12:58 · Stół #8 · runda 11-100',
      'Wyścig #248119.10, 12:41 · Zwycięzca · Burza · kurs 14.20+2 640',
      'Blackjack19.10, 11:18 · Stół #8 · runda 90',
    ])
    expect(within(panel).getByRole('link', { name: 'Pełna historia' })).toHaveAttribute('href', '/historia')
  })

  it('shows at most five games', async () => {
    const many = Array.from({ length: 7 }, (_, index) => ({ ...entries[0], id: index + 1 }))
    const panel = await openLobby(() => json(page(many)))

    expect(within(await within(panel).findByRole('list')).getAllByRole('listitem')).toHaveLength(5)
  })

  it('says when the player has not played yet', async () => {
    const panel = await openLobby(() => json(page([])))

    expect(await within(panel).findByText('Nie masz jeszcze rozegranych gier.')).toBeInTheDocument()
  })

  it('says when the history cannot be loaded', async () => {
    const panel = await openLobby(() => json({ detail: 'Błąd' }, 500))

    expect(await within(panel).findByText('Historia gier jest chwilowo niedostępna.')).toBeInTheDocument()
  })
})
