import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { json } from '../test/fakeApi'
import { makeBet, makeRace, racingServer, runFakeRace } from '../test/racingApi'
import { renderRoute } from '../test/renderRoute'

const plain = (text: string | null) => (text ?? '').replace(/\s+/g, ' ').trim()
// Text without any spaces, for elements whose pieces (lane chip, name, time) touch each other.
const squash = (text: string | null) => (text ?? '').replace(/\s+/g, '')
const slip = () => screen.getByRole('complementary', { name: 'Kupon' })
const balance = () => plain(within(screen.getByRole('banner')).getByText('żetonów').parentElement!.textContent)
const posts = (api: ReturnType<typeof racingServer>, url: string) =>
  api.callsTo(url).filter(([, init]) => init?.method === 'POST')

async function openRace(path = '/gry/wyscigi') {
  const result = renderRoute(path)
  await screen.findByRole('heading', { name: /Wyścig #/ }, { timeout: 8000 })
  await screen.findByText('12 450', undefined, { timeout: 3000 })
  return result
}

async function bet(oddsButton: string, stake: number) {
  fireEvent.click(screen.getByRole('button', { name: oddsButton }))
  fireEvent.change(within(slip()).getByLabelText('Stawka'), { target: { value: String(stake) } })
  fireEvent.click(within(slip()).getByRole('button', { name: 'Postaw zakład' }))
  await within(slip()).findByRole('heading', { name: /Twoje zakłady \(/ })
}

// The first render of a file can take a few seconds when the whole suite runs in parallel.
describe('Horse race: bet slip', { timeout: 15_000 }, () => {
  it('puts a horse on the slip from its odds and shows what the stake can pay', async () => {
    racingServer()
    await openRace()

    expect(within(slip()).getByText(/Kliknij kurs Win lub Top 3/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Burza: zwycięstwo, kurs 3.40' }))

    expect(screen.getByRole('button', { name: 'Burza: zwycięstwo, kurs 3.40' })).toHaveAttribute('aria-pressed', 'true')
    expect(within(slip()).getByText('Burza')).toBeInTheDocument()
    // Default stake 100 × 3.40.
    expect(within(slip()).getByText('Możliwa wypłata').nextSibling).toHaveTextContent('340')

    fireEvent.click(within(slip()).getByRole('button', { name: /Miejsce \(top 3\)/ }))
    fireEvent.click(within(slip()).getByRole('button', { name: '500' }))
    expect(within(slip()).getByText('Możliwa wypłata').nextSibling).toHaveTextContent('725') // 500 × 1.45
  })

  it('offers no odds button for a horse without odds', async () => {
    racingServer()
    await openRace()

    expect(screen.queryByRole('button', { name: /^Lotna:/ })).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /^Burza:/ })).toHaveLength(2)
  })

  it('places the bet, lists it and takes the stake from the balance in the top bar', async () => {
    const api = racingServer()
    await openRace()

    await bet('Grom: miejsce (top 3), kurs 1.95', 200)

    expect(posts(api, '/api/racing/races/12/bets')).toHaveLength(1)
    expect(JSON.parse(String(posts(api, '/api/racing/races/12/bets')[0][1]?.body))).toEqual({
      bet_type: 'place',
      entry: 73,
      amount: 200,
    })
    const placed = within(slip()).getByRole('listitem')
    expect(plain(placed.textContent)).toContain('Grom')
    expect(plain(placed.textContent)).toContain('Top 3 · 200 × 1.95')
    expect(plain(placed.textContent)).toContain('390')
    expect(balance()).toContain('12 250')
    // The slip is empty again, ready for the next bet.
    expect(within(slip()).getByText(/Kliknij kurs Win lub Top 3/)).toBeInTheDocument()
  })

  it('checks the stake before sending it', async () => {
    const api = racingServer()
    api.wallet.balance = 150
    renderRoute('/gry/wyscigi')
    await screen.findByRole('heading', { name: /Wyścig #/ }, { timeout: 8000 })
    await screen.findByText('150')
    fireEvent.click(screen.getByRole('button', { name: 'Burza: zwycięstwo, kurs 3.40' }))
    const stake = within(slip()).getByLabelText('Stawka')
    const submit = within(slip()).getByRole('button', { name: 'Postaw zakład' })

    fireEvent.change(stake, { target: { value: '5' } })
    expect(submit).toBeDisabled()
    expect(stake).toHaveAttribute('aria-invalid', 'true')

    fireEvent.change(stake, { target: { value: '200' } })
    expect(submit).toBeDisabled()
    expect(within(slip()).getByText('Masz za mało żetonów na tę stawkę.')).toBeInTheDocument()

    fireEvent.change(stake, { target: { value: '100' } })
    expect(submit).toBeEnabled()
    expect(posts(api, '/api/racing/races/12/bets')).toHaveLength(0)
  })

  it('shows a refused bet in Polish', async () => {
    racingServer({ '/api/racing/races/12/bets': () => json({ amount: ['Za mało żetonów.'] }, 400) })
    await openRace()

    fireEvent.click(screen.getByRole('button', { name: 'Burza: zwycięstwo, kurs 3.40' }))
    fireEvent.click(within(slip()).getByRole('button', { name: 'Postaw zakład' }))

    expect(await within(slip()).findByRole('alert')).toHaveTextContent('Za mało żetonów na tę stawkę.')
    expect(balance()).toContain('12 450')
  })
})

describe('Horse race: run, replay and result', { timeout: 15_000 }, () => {
  it('runs the race, plays it and keeps the payout hidden until the result', async () => {
    const api = racingServer()
    await openRace()
    await bet('Burza: zwycięstwo, kurs 3.40', 100)
    await bet('Grom: miejsce (top 3), kurs 1.95', 100)
    expect(balance()).toContain('12 250')

    fireEvent.click(screen.getByRole('button', { name: 'Start wyścigu' }))

    expect(await screen.findByText('Na żywo')).toBeInTheDocument()
    expect(posts(api, '/api/racing/races/12/run')).toHaveLength(1)
    expect(screen.getByRole('heading', { name: 'Kolejność na żywo' })).toBeInTheDocument()
    expect(screen.getByText('Wynik jest już znany')).toBeInTheDocument()
    expect(screen.getByRole('progressbar', { name: 'Postęp wyścigu' })).toHaveAttribute('aria-valuemax', '50')
    expect(screen.getByRole('button', { name: '×2' })).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(screen.getByRole('button', { name: '×4' }))
    expect(screen.getByRole('button', { name: '×4' })).toHaveAttribute('aria-pressed', 'true')
    // The wallet already has the winnings, but the top bar does not give the result away.
    expect(balance()).toContain('12 250')

    fireEvent.click(screen.getByRole('button', { name: 'Pomiń do wyniku' }))

    expect(await screen.findByText('Wyścig zakończony')).toBeInTheDocument()
    expect(await screen.findByText('12 590')).toBeInTheDocument() // 12 250 + 340
  })

  it('shows the podium, the places with times and events, and what every bet paid', async () => {
    const race = makeRace()
    race.bets = [makeBet(race, 1, 'win', 100, 1), makeBet(race, 3, 'place', 100, 2)]
    racingServer({ '/api/racing/races/12': () => json(runFakeRace(race)) })
    await openRace('/gry/wyscigi/12')

    const podium = screen.getByRole('list', { name: 'Podium' })
    expect(within(podium).getAllByRole('listitem').map((step) => squash(step.textContent))).toEqual(
      [
        '2. miejsce 2 Kometa 1:34,67 · kurs 4.80',
        '1. miejsce 1 Burza 1:34,12 · kurs 3.40',
        '3. miejsce 5 Wicher 1:35,81 · kurs 8.20',
      ].map(squash),
    )

    const results = within(screen.getByRole('region', { name: 'Wyniki wyścigu' }))
    const rows = results.getAllByRole('row').slice(1).map((row) => squash(row.textContent))
    expect(rows).toEqual(
      [
        '1. 1 Burza 1:34,12 3.40 —',
        '2. 2 Kometa 1:34,67 4.80 Zryw',
        '3. 5 Wicher 1:35,81 8.20 —',
        '4. 3 Grom 1:36,97 6.10 Potknięcie',
        '5. 6 Lotna 1:38,77 — Zły start',
        'DNF 4 Iskra — 7.50 Upadek',
      ].map(squash),
    )

    const bets = within(screen.getByRole('complementary', { name: 'Twoje zakłady' }))
    const [win, place] = bets.getAllByRole('listitem').map((card) => plain(card.textContent))
    expect(win).toContain('Zwycięstwo')
    expect(win).toContain('Wygrany')
    expect(win).toContain('100 × 3.40+240')
    expect(win).toContain('Burza wygrywa wyścig.')
    expect(place).toContain('Przegrany')
    expect(place).toContain('100 × 1.95-100')
    expect(place).toContain('Grom kończy na 4. miejscu, poza pierwszą trójką.')
    expect(squash(bets.getByText('Bilans wyścigu').parentElement!.textContent)).toBe('Bilanswyścigu+140')
  })

  it('plays the replay again and draws a new race from the result', async () => {
    const api = racingServer({ '/api/racing/races/12': () => json(runFakeRace(makeRace())) })
    const { router } = await openRace('/gry/wyscigi/12')

    fireEvent.click(screen.getByRole('button', { name: 'Obejrzyj powtórkę' }))
    expect(screen.getByText('Na żywo')).toBeInTheDocument()
    expect(posts(api, '/api/racing/races/12/run')).toHaveLength(0) // a replay asks the server for nothing
    fireEvent.click(screen.getByRole('button', { name: 'Pomiń do wyniku' }))

    fireEvent.click(await screen.findByRole('button', { name: 'Nowy wyścig' }))
    expect(await screen.findByRole('heading', { name: 'Wyścig #12' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/gry/wyscigi/12')
    expect(posts(api, '/api/racing/races')).toHaveLength(1)
  })

  it('shows the result when the race was already run elsewhere (409)', async () => {
    const api = racingServer()
    await openRace()
    // Another tab runs it first.
    api.races.set(12, runFakeRace(api.races.get(12)!))

    fireEvent.click(screen.getByRole('button', { name: 'Start wyścigu' }))

    expect(await screen.findByText('Wyścig zakończony')).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Podium' })).toBeInTheDocument()
  })
})
