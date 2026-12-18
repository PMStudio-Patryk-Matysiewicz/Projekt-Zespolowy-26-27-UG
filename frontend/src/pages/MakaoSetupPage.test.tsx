import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { json } from '../test/fakeApi'
import { makaoServer, makeGame } from '../test/makaoApi'
import { renderRoute } from '../test/renderRoute'

async function openSetup() {
  const result = renderRoute('/gry/makao')
  await screen.findByRole('group', { name: 'Szybki wybór wpisowego' })
  return result
}

const startCalls = (api: ReturnType<typeof makaoServer>) =>
  api.callsTo('/api/makao/game').filter(([, init]) => init?.method === 'POST')

describe('MakaoSetupPage', () => {
  it('starts with the minimum fee, two MEDIUM bots and the pool for them', async () => {
    makaoServer(null)
    await openSetup()

    expect(screen.getByLabelText('Wpisowe (żetony)')).toHaveValue(100)
    expect(screen.getByText('300 żetonów')).toBeInTheDocument()
    expect(screen.getByText('Ty + 2 boty MEDIUM')).toBeInTheDocument()
  })

  it('offers only the EASY and MEDIUM levels and 1 to 3 bots', async () => {
    makaoServer(null)
    await openSetup()

    const levels = within(screen.getByRole('radiogroup', { name: 'Poziom trudności botów' })).getAllByRole('radio')
    expect(levels).toHaveLength(2)
    expect(screen.queryByText('HARD')).not.toBeInTheDocument()
    const counts = within(screen.getByRole('radiogroup', { name: 'Liczba botów' })).getAllByRole('radio')
    expect(counts.map((radio) => (radio as HTMLInputElement).value)).toEqual(['1', '2', '3'])
  })

  it('updates the pool when the fee or the bots change', async () => {
    makaoServer(null)
    await openSetup()

    fireEvent.click(screen.getByRole('radio', { name: '3' }))
    expect(screen.getByText('Ty + 3 boty MEDIUM')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('radio', { name: '1' }))
    expect(screen.getByText('Ty + 1 bot MEDIUM')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '500' }))
    expect(screen.getByLabelText('Wpisowe (żetony)')).toHaveValue(500)
    expect(screen.getByText('1 000 żetonów')).toBeInTheDocument()
  })

  it('pays the fee and goes to the table', async () => {
    const api = makaoServer(null)
    const { router } = await openSetup()

    fireEvent.click(screen.getByRole('button', { name: '250' }))
    fireEvent.click(screen.getByRole('button', { name: 'Zapłać wpisowe i graj' }))

    expect(await screen.findByRole('list', { name: 'Twoja ręka' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/gry/makao/stol')
    expect(JSON.parse(String(startCalls(api)[0][1]!.body))).toEqual({ fee: 250, bot_count: 2, difficulty: 'medium' })
  })

  it('checks the fee before sending it', async () => {
    const api = makaoServer(null)
    await openSetup()

    fireEvent.change(screen.getByLabelText('Wpisowe (żetony)'), { target: { value: '20' } })
    fireEvent.click(screen.getByRole('button', { name: 'Zapłać wpisowe i graj' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Minimalne wpisowe to 100 żetonów.')
    expect(startCalls(api)).toHaveLength(0)
  })

  it('shows what the server says about the fee', async () => {
    makaoServer(null, {
      '/api/makao/game': (init) =>
        init?.method === 'POST' ? json({ fee: ['Za mało żetonów.'] }, 400) : json({ detail: 'No open makao game.' }, 404),
    })
    await openSetup()

    fireEvent.click(screen.getByRole('button', { name: 'Zapłać wpisowe i graj' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Za mało żetonów.')
    expect(screen.getByRole('button', { name: 'Zapłać wpisowe i graj' })).toBeEnabled()
  })

  it('goes straight back to a game that is in progress', async () => {
    makaoServer(makeGame())
    const { router } = renderRoute('/gry/makao')

    expect(await screen.findByRole('list', { name: 'Twoja ręka' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/gry/makao/stol')
  })

  it('stays on the setup when the game is over, so a new one can start', async () => {
    makaoServer(makeGame({ phase: 'finished', turn: null, winner: 'bot-1' }))
    const { router } = await openSetup()

    expect(router.state.location.pathname).toBe('/gry/makao')
  })
})
