import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import type { HistoryEntry, HistoryPage, HistorySummary } from '../api/history'
import { fakeApi, json, type Handlers } from '../test/fakeApi'
import { renderRoute } from '../test/renderRoute'

// Intl puts non-breaking spaces between thousands; compare with plain ones.
const plain = (text: string | null) => (text ?? '').replace(/\s+/g, ' ').trim()

// Local time, so the expected dates do not depend on the time zone of the machine.
const at = (day: number, hour: number, minute: number) => new Date(2026, 9, day, hour, minute).toISOString()

const blackjack = (id: number, round: number, played_at: string, stake: number, payout: number, result: HistoryEntry['result']): HistoryEntry => ({
  game: 'blackjack',
  id,
  played_at,
  stake,
  payout,
  result,
  details: { session_id: 8, round_no: round },
})

const raceBet = (id: number, race: number, played_at: string, stake: number, payout: number, bet_type: 'win' | 'place', horse: string, odds: number): HistoryEntry => ({
  game: 'racing',
  id,
  played_at,
  stake,
  payout,
  result: payout > 0 ? 'win' : 'loss',
  details: { race_id: race, bet_type, horse, odds },
})

// Newest first, as the backend sends them.
const entries: HistoryEntry[] = [
  blackjack(12, 12, at(19, 13, 2), 200, 400, 'win'),
  blackjack(11, 11, at(19, 12, 58), 100, 0, 'loss'),
  raceBet(40, 2481, at(19, 12, 41), 200, 2840, 'win', 'Burza', 14.2),
  blackjack(10, 10, at(19, 11, 20), 100, 250, 'blackjack'),
  blackjack(9, 9, at(19, 11, 18), 100, 100, 'push'),
  raceBet(39, 2477, at(18, 21, 40), 100, 0, 'place', 'Iskra', 1.85),
]

const summary: HistorySummary = { games: 45, wins: 19, win_rate: 0.4222, staked: 9000, paid_out: 16450, net: 7450 }

function page(results: HistoryEntry[], changes: Partial<HistoryPage> = {}): HistoryPage {
  return { summary, count: 45, next: null, previous: null, results, ...changes }
}

function apiWith(handlers: Handlers) {
  return fakeApi({ loggedIn: true, handlers })
}

const firstPage = { '/api/history?page=1': () => json(page(entries)) }

async function openHistory(path = '/historia') {
  const result = renderRoute(path)
  await screen.findByRole('heading', { level: 1, name: 'Historia gier' })
  return result
}

function card(title: string) {
  return plain(screen.getByRole('region', { name: title }).textContent)
}

function rows() {
  const [, ...body] = screen.getAllByRole('row') // first row = column headers
  return body.map((row) => within(row).getAllByRole('cell').map((cell) => plain(cell.textContent)))
}

describe('HistoryPage', () => {
  it('shows the title in the top bar and marks Historia gier in the sidebar', async () => {
    apiWith(firstPage)
    await openHistory()

    expect(screen.getByText('Wszystkie rozegrane rundy Blackjacka, partie Makao i zakłady na wyścigach')).toBeInTheDocument()
    const menu = screen.getByRole('navigation', { name: 'Menu gracza' })
    expect(within(menu).getByRole('link', { name: 'Historia gier' })).toHaveAttribute('aria-current', 'page')
  })

  it('shows the number of games, the win rate, the stakes and the net result', async () => {
    apiWith(firstPage)
    await openHistory()
    await screen.findByRole('table', { name: 'Historia gier' })

    expect(card('Rozegrane')).toBe('Rozegrane45Wygrane: 19')
    expect(card('Win-rate')).toBe('Win-rate42%Wygrane / rozegrane')
    expect(card('Postawione')).toBe('Postawione9 000Wypłacono 16 450')
    expect(card('Bilans ogółem')).toBe('Bilans ogółem+7 450Wypłaty minus stawki')
  })

  it('shows a negative net result', async () => {
    apiWith({ '/api/history?page=1': () => json(page(entries, { summary: { ...summary, net: -1200 } })) })
    await openHistory()

    await screen.findByRole('table', { name: 'Historia gier' })
    expect(card('Bilans ogółem')).toContain('-1 200')
  })

  it('lists Blackjack rounds and race bets newest first with game, date, details, stake, payout and result', async () => {
    apiWith(firstPage)
    await openHistory()
    await screen.findByRole('table', { name: 'Historia gier' })

    expect(screen.getAllByRole('columnheader').map((th) => th.textContent)).toEqual([
      'Gra',
      'Data',
      'Szczegóły',
      'Stawka',
      'Wypłata',
      'Wynik',
    ])
    expect(rows()).toEqual([
      ['Blackjack', '19.10, 13:02', 'Stół #8 · runda 12', '200', '400', 'Wygrana'],
      ['Blackjack', '19.10, 12:58', 'Stół #8 · runda 11', '100', '0', 'Przegrana'],
      ['Wyścig #2481', '19.10, 12:41', 'Zwycięzca · Burza · kurs 14.20', '200', '2 840', 'Wygrana'],
      ['Blackjack', '19.10, 11:20', 'Stół #8 · runda 10', '100', '250', 'Blackjack'],
      ['Blackjack', '19.10, 11:18', 'Stół #8 · runda 9', '100', '100', 'Remis'],
      ['Wyścig #2477', '18.10, 21:40', 'Miejsce (top 3) · Iskra · kurs 1.85', '100', '0', 'Przegrana'],
    ])
    expect(screen.getByRole('link', { name: 'Wyścig #2481' })).toHaveAttribute('href', '/gry/wyscigi/2481')
  })

  it('pages through the history', async () => {
    const api = apiWith({
      ...firstPage,
      '/api/history?page=2': () => json(page([blackjack(5, 5, at(17, 10, 0), 50, 0, 'loss')])),
      '/api/history?page=3': () => json(page([blackjack(1, 1, at(16, 10, 0), 10, 20, 'win')])),
    })
    const { router } = await openHistory()
    await screen.findByRole('table', { name: 'Historia gier' })

    const pages = screen.getByRole('navigation', { name: 'Strony historii' })
    expect(within(pages).getByText('Strona 1 z 3')).toBeInTheDocument()
    expect(within(pages).getByRole('button', { name: 'Poprzednia' })).toBeDisabled()

    fireEvent.click(within(pages).getByRole('button', { name: 'Następna' }))
    expect(await screen.findByText('Stół #8 · runda 5')).toBeInTheDocument()
    expect(router.state.location.search).toBe('?strona=2')
    expect(screen.getByText('Strona 2 z 3')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Następna' }))
    expect(await screen.findByText('Stół #8 · runda 1')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Następna' })).toBeDisabled()

    fireEvent.click(screen.getByRole('button', { name: 'Poprzednia' }))
    expect(await screen.findByText('Stół #8 · runda 5')).toBeInTheDocument()
    expect(api.callsTo('/api/history?page=2')).toHaveLength(2)
  })

  it('opens the page from the address after a refresh', async () => {
    apiWith({ '/api/history?game=racing&page=2': () => json(page([entries[5]], { count: 25 })) })
    await openHistory('/historia?gra=racing&strona=2')

    expect(await screen.findByText('Wyścig #2477')).toBeInTheDocument()
    expect(screen.getByText('Strona 2 z 2')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Wyścigi' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('filters by game and starts again from the first page', async () => {
    const api = apiWith({
      ...firstPage,
      '/api/history?page=2': () => json(page([blackjack(5, 5, at(17, 10, 0), 50, 0, 'loss')])),
      '/api/history?game=racing&page=1': () =>
        json(page([entries[2], entries[5]], { count: 2, summary: { ...summary, games: 2, wins: 1, win_rate: 0.5 } })),
      '/api/history?game=blackjack&page=1': () => json(page([entries[0]], { count: 1 })),
    })
    const { router } = await openHistory('/historia?strona=2')
    await screen.findByText('Stół #8 · runda 5')

    const filters = screen.getByRole('group', { name: 'Gra' })
    expect(within(filters).getAllByRole('button').map((b) => b.textContent)).toEqual(['Wszystkie', 'Blackjack', 'Makao', 'Wyścigi'])
    expect(within(filters).getByRole('button', { name: 'Wszystkie' })).toHaveAttribute('aria-pressed', 'true')

    fireEvent.click(within(filters).getByRole('button', { name: 'Wyścigi' }))
    expect(await screen.findByText('Wyścig #2477')).toBeInTheDocument()
    expect(router.state.location.search).toBe('?gra=racing')
    expect(rows().map((row) => row[0])).toEqual(['Wyścig #2481', 'Wyścig #2477'])
    expect(card('Rozegrane')).toBe('Rozegrane2Wygrane: 1')
    expect(card('Win-rate')).toContain('50%')
    expect(screen.getByText('Strona 1 z 1')).toBeInTheDocument()

    fireEvent.click(within(filters).getByRole('button', { name: 'Blackjack' }))
    expect(await screen.findByText('Stół #8 · runda 12')).toBeInTheDocument()
    expect(api.callsTo('/api/history?game=blackjack&page=1')).toHaveLength(1)
  })

  it('says when there are no games yet and points to the lobby', async () => {
    apiWith({ '/api/history?page=1': () => json(page([], { count: 0, summary: { games: 0, wins: 0, win_rate: 0, staked: 0, paid_out: 0, net: 0 } })) })
    await openHistory()

    expect(await screen.findByText('Nie masz jeszcze rozegranych gier.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Wybierz grę w lobby' })).toHaveAttribute('href', '/lobby')
    expect(card('Bilans ogółem')).toContain('0')
    expect(screen.queryByRole('navigation', { name: 'Strony historii' })).not.toBeInTheDocument()
  })

  it('says when one game has no history', async () => {
    apiWith({ '/api/history?game=racing&page=1': () => json(page([], { count: 0 })) })
    await openHistory('/historia?gra=racing')

    expect(await screen.findByText('Nie masz jeszcze rozliczonych zakładów na wyścigi.')).toBeInTheDocument()
  })

  it('says when the history cannot be loaded', async () => {
    // fakeApi answers 404 for URLs it does not know.
    apiWith({})
    await openHistory()

    expect(await screen.findByText('Historia gier jest chwilowo niedostępna.')).toBeInTheDocument()
    expect(card('Rozegrane')).toBe('Rozegrane—')
  })

  it('offers the first page when the page in the address does not exist', async () => {
    apiWith({ ...firstPage, '/api/history?page=9': () => json({ detail: 'Invalid page.' }, 404) })
    const { router } = await openHistory('/historia?strona=9')

    fireEvent.click(await screen.findByRole('button', { name: 'Wróć do pierwszej strony' }))

    expect(await screen.findByText('Stół #8 · runda 12')).toBeInTheDocument()
    expect(router.state.location.search).toBe('')
  })

  it('needs a logged-in player', async () => {
    fakeApi()
    const { router } = renderRoute('/historia')

    expect(await screen.findByRole('heading', { name: 'Zaloguj się' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/logowanie')
  })
})
