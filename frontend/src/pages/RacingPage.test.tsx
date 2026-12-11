import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { json } from '../test/fakeApi'
import { makeRace, racingServer } from '../test/racingApi'
import { renderRoute } from '../test/renderRoute'

const plain = (text: string | null) => (text ?? '').replace(/\s+/g, ' ').trim()

const rows = () => within(screen.getByRole('table')).getAllByRole('row').slice(1)
const row = (horse: string) => screen.getByRole('row', { name: new RegExp(horse) })
const cells = (horse: string) => within(row(horse)).getAllByRole('cell').map((cell) => plain(cell.textContent))

async function openRacing(path = '/gry/wyscigi') {
  const result = renderRoute(path)
  await screen.findByRole('heading', { name: /Wyścig #/ }, { timeout: 3000 })
  return result
}

describe('RacingPage: horses, track and odds', () => {
  it('draws a new race and moves to its address', async () => {
    const api = racingServer()
    const { router } = await openRacing()

    expect(screen.getByRole('heading', { name: 'Wyścig #12' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/gry/wyscigi/12')
    expect(api.callsTo('/api/racing/races').filter(([, init]) => init?.method === 'POST')).toHaveLength(1)
    // The race came with the navigation: no extra GET.
    expect(api.callsTo('/api/racing/races/12')).toHaveLength(0)
    expect(screen.getByRole('heading', { level: 1, name: 'Wyścigi konne' })).toBeInTheDocument()
  })

  it('shows the distance, the track, the field and where the odds come from', async () => {
    racingServer()
    await openRacing()

    const facts = screen.getByRole('region', { name: 'Wyścig #12' })
    expect(within(facts).getByText('Dystans').nextSibling).toHaveTextContent('1 600 m')
    expect(within(facts).getByText('Tor').nextSibling).toHaveTextContent('mokry')
    expect(within(facts).getByText('Konie').nextSibling).toHaveTextContent('6')
    expect(within(facts).getByText('Kursy z 1 000 symulacji Monte Carlo')).toBeInTheDocument()
    expect(within(facts).getByText('Wyścig otwarty')).toBeInTheDocument()
  })

  it('lists the horses in lane order with their stats, form and odds', async () => {
    racingServer()
    await openRacing()

    expect(rows().map((r) => within(r).getByRole('rowheader').querySelector('span span')?.textContent)).toEqual([
      'Burza',
      'Kometa',
      'Grom',
      'Iskra',
      'Wicher',
      'Lotna',
    ])
    expect(within(row('Burza')).getByLabelText('Tor 1')).toBeInTheDocument()
    expect(within(row('Burza')).getByText('Prowadzący')).toBeInTheDocument()
    expect(within(row('Kometa')).getByText('Finiszer')).toBeInTheDocument()
    expect(within(row('Grom')).getByText('Czający się')).toBeInTheDocument()
    expect(within(row('Burza')).getByRole('meter', { name: 'Szybkość' })).toHaveAttribute('aria-valuenow', '82')
    expect(within(row('Burza')).getByRole('meter', { name: 'Wytrzymałość' })).toHaveAttribute('aria-valuenow', '64')
    expect(within(row('Burza')).getByRole('meter', { name: 'Regularność' })).toHaveAttribute('aria-valuenow', '71')
    // Form, WIN and TOP 3 odds.
    expect(cells('Burza').slice(-3)).toEqual(['1.03', '3.40', '1.45'])
    expect(cells('Kometa').slice(-3)).toEqual(['0.98', '4.80', '1.70'])
    // A horse without odds.
    expect(cells('Lotna').slice(-2)).toEqual(['—', '—'])
  })

  it('tells which horses like today’s track', async () => {
    racingServer()
    await openRacing()

    expect(within(row('Burza')).getByText('lubi tor mokry · dziś pasuje')).toBeInTheDocument()
    expect(within(row('Wicher')).getByText('lubi tor mokry · dziś pasuje')).toBeInTheDocument()
    expect(within(row('Grom')).getByText('lubi tor błotnisty')).toBeInTheDocument()
    expect(within(row('Kometa')).getByText('lubi tor suchy')).toBeInTheDocument()
  })

  it('shows the same race again after a refresh', async () => {
    const api = racingServer()
    const { unmount } = await openRacing()
    unmount()

    await openRacing('/gry/wyscigi/12')

    expect(screen.getByRole('heading', { name: 'Wyścig #12' })).toBeInTheDocument()
    expect(api.callsTo('/api/racing/races/12')).toHaveLength(1)
    expect(api.callsTo('/api/racing/races').filter(([, init]) => init?.method === 'POST')).toHaveLength(1)
  })

  it('draws a new race with "Losuj nowy"', async () => {
    racingServer()
    const { router } = await openRacing()

    fireEvent.click(screen.getByRole('button', { name: 'Losuj nowy' }))

    expect(await screen.findByRole('heading', { name: 'Wyścig #13' }, { timeout: 3000 })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/gry/wyscigi/13')
  })

  it('says so when a race cannot be opened (503: too few horses), and lets the player try again', async () => {
    let attempts = 0
    racingServer({
      '/api/racing/races': () =>
        ++attempts === 1 ? json({ detail: 'Not enough active horses to start a race.' }, 503) : json(makeRace(), 201),
    })
    renderRoute('/gry/wyscigi')

    expect(await screen.findByRole('alert')).toHaveTextContent('Za mało koni w stajni, aby rozegrać wyścig.')
    fireEvent.click(screen.getByRole('button', { name: 'Spróbuj ponownie' }))

    expect(await screen.findByRole('heading', { name: 'Wyścig #12' })).toBeInTheDocument()
  })

  it('says so when the race does not exist or belongs to someone else', async () => {
    racingServer()
    renderRoute('/gry/wyscigi/999')

    expect(await screen.findByRole('alert')).toHaveTextContent('Nie znaleziono tego wyścigu.')
    expect(screen.getByRole('link', { name: 'Losuj nowy wyścig' })).toHaveAttribute('href', '/gry/wyscigi')
  })

  it('shows the places of a finished race', async () => {
    const race = makeRace({ status: 'finished' })
    race.entries[0] = { ...race.entries[0], status: 'finished', final_position: 1, finish_time: 98.4 }
    race.entries[5] = { ...race.entries[5], status: 'dnf' }
    racingServer({ '/api/racing/races/12': () => json(race) })
    await openRacing('/gry/wyscigi/12')

    expect(screen.getByText('Wyścig zakończony')).toBeInTheDocument()
    expect(cells('Burza').at(-1)).toBe('1.')
    expect(cells('Lotna').at(-1)).toBe('nie ukończył')
  })
})
