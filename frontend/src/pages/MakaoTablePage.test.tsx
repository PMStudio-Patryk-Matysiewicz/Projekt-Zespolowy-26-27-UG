import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { json } from '../test/fakeApi'
import { makaoServer, makeGame } from '../test/makaoApi'
import { renderRoute } from '../test/renderRoute'

// A game in progress shows the hand; a finished one shows the result instead.
async function openTable(finished = false) {
  const result = renderRoute('/gry/makao/stol')
  if (finished) await screen.findByRole('button', { name: 'Zagraj ponownie' })
  else await screen.findByRole('list', { name: 'Twoja ręka' })
  return result
}

const bodyOf = (call: Parameters<typeof fetch>) => JSON.parse(String(call[1]!.body))

describe('MakaoTablePage', () => {
  it('shows the game: bots, piles, log and the hand', async () => {
    makaoServer(makeGame())
    await openTable()

    expect(screen.getByText('Pula 300')).toBeInTheDocument()
    expect(screen.getByText('Wpisowe 100')).toBeInTheDocument()
    expect(screen.getByText('2 boty: MEDIUM')).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Przeciwnicy' })).getAllByRole('listitem')).toHaveLength(2)
    expect(screen.getByText('Talia: 30')).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Ostatnie ruchy' })).toHaveTextContent('Bot 2 zagrywa 7♥')
    expect(screen.getByText('Twój ruch')).toBeInTheDocument()
  })

  it('enables only the cards that can be played', async () => {
    makaoServer(makeGame())
    await openTable()

    expect(screen.getByRole('button', { name: /5 kier/i })).toBeEnabled()
    expect(screen.getByRole('button', { name: /4 karo/i })).toBeDisabled()
  })

  it('plays a chosen card', async () => {
    const api = makaoServer(makeGame())
    await openTable()

    fireEvent.click(screen.getByRole('button', { name: /5 kier/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Zagraj' }))

    await waitFor(() => expect(api.callsTo('/api/makao/game/play')).toHaveLength(1))
    expect(bodyOf(api.callsTo('/api/makao/game/play')[0])).toEqual({ cards: ['5H'], makao: false })
    expect(await screen.findByRole('list', { name: 'Ostatnie ruchy' })).toHaveTextContent('Zagrywasz 5♥')
    expect(screen.queryByRole('button', { name: /5 kier/i })).not.toBeInTheDocument()
  })

  it('keeps Zagraj disabled until a card is chosen, and lets the choice be taken back', async () => {
    makaoServer(makeGame())
    await openTable()

    const play = screen.getByRole('button', { name: 'Zagraj' })
    expect(play).toBeDisabled()
    const card = screen.getByRole('button', { name: /5 kier/i })
    fireEvent.click(card)
    expect(card).toHaveAttribute('aria-pressed', 'true')
    expect(play).toBeEnabled()
    fireEvent.click(card)
    expect(card).toHaveAttribute('aria-pressed', 'false')
    expect(play).toBeDisabled()
  })

  it('asks for a rank after a jack and sends the demand', async () => {
    const api = makaoServer(makeGame())
    await openTable()

    fireEvent.click(screen.getByRole('button', { name: /walet pik/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Zagraj' }))

    const picker = await screen.findByRole('group', { name: 'Żądana figura' })
    expect(api.callsTo('/api/makao/game/play')).toHaveLength(0)
    fireEvent.click(within(picker).getByRole('button', { name: '7' }))

    await waitFor(() => expect(api.callsTo('/api/makao/game/play')).toHaveLength(1))
    expect(bodyOf(api.callsTo('/api/makao/game/play')[0])).toEqual({ cards: ['JS'], demand: '7', makao: false })
  })

  it('can cancel the demand and choose another card', async () => {
    const api = makaoServer(makeGame())
    await openTable()

    fireEvent.click(screen.getByRole('button', { name: /walet pik/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Zagraj' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Anuluj' }))

    expect(screen.queryByRole('group', { name: 'Żądana figura' })).not.toBeInTheDocument()
    expect(api.callsTo('/api/makao/game/play')).toHaveLength(0)
  })

  it('offers the Makao call when the play leaves one card, and sends it on by default', async () => {
    const api = makaoServer(makeGame({ hand: ['5H', '9H'], actions: { play: ['5H', '9H'], draw: true, wait: false } }))
    await openTable()

    fireEvent.click(screen.getByRole('button', { name: /5 kier/i }))
    const makao = screen.getByRole('checkbox', { name: /Makao/ })
    expect(makao).toBeChecked()
    fireEvent.click(screen.getByRole('button', { name: 'Zagraj' }))

    await waitFor(() => expect(api.callsTo('/api/makao/game/play')).toHaveLength(1))
    expect(bodyOf(api.callsTo('/api/makao/game/play')[0]).makao).toBe(true)
  })

  it('draws a card', async () => {
    const api = makaoServer(makeGame())
    await openTable()

    fireEvent.click(screen.getByRole('button', { name: 'Dobierz kartę' }))

    await waitFor(() => expect(api.callsTo('/api/makao/game/draw')).toHaveLength(1))
    expect(await screen.findByRole('list', { name: 'Ostatnie ruchy' })).toHaveTextContent('Dobierasz 1 karta')
  })

  it('names the penalty on the draw button', async () => {
    makaoServer(makeGame({ penalty: 5, actions: { play: [], draw: true, wait: false } }))
    await openTable()

    expect(screen.getByRole('button', { name: 'Dobierz 5 kart' })).toBeEnabled()
    expect(screen.getByText('Kara: 5 kart')).toBeInTheDocument()
  })

  it('waits out a four instead of drawing', async () => {
    const api = makaoServer(makeGame({ skip: 1, actions: { play: [], draw: false, wait: true } }))
    await openTable()

    expect(screen.queryByRole('button', { name: /Dobierz/ })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Czekaj' }))

    await waitFor(() => expect(api.callsTo('/api/makao/game/wait')).toHaveLength(1))
    expect(await screen.findByRole('status')).toHaveTextContent('Ruch: Bot 1')
  })

  it('locks the hand while a bot moves', async () => {
    makaoServer(makeGame({ turn: 'bot-1', actions: { play: [], draw: false, wait: false } }))
    await openTable()

    expect(screen.getByRole('button', { name: /5 kier/i })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Zagraj' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Dobierz kartę' })).toBeDisabled()
  })

  it('shows the error when a play is refused', async () => {
    makaoServer(makeGame(), {
      '/api/makao/game/play': () => json({ cards: ['Tej karty nie można teraz zagrać.'] }, 400),
    })
    await openTable()

    fireEvent.click(screen.getByRole('button', { name: /5 kier/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Zagraj' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Tej karty nie można teraz zagrać.')
  })

  it('shows the result and the new balance when the player wins', async () => {
    makaoServer(makeGame({ hand: ['5H'], players: [{ id: 'player', cards: 1 }, { id: 'bot-1', cards: 3 }, { id: 'bot-2', cards: 3 }], actions: { play: ['5H'], draw: true, wait: false } }))
    await openTable()

    fireEvent.click(screen.getByRole('button', { name: /5 kier/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Zagraj' }))

    const result = await screen.findByRole('region', { name: 'Wygrałeś!' })
    expect(result).toHaveTextContent('300 żetonów')
    expect(result).toHaveTextContent('+200')
    expect(screen.getByText('12 650')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Zagraj ponownie' })).toBeEnabled()
  })

  it('shows who won when a bot finishes first', async () => {
    makaoServer(
      makeGame({
        phase: 'finished',
        turn: null,
        winner: 'bot-1',
        actions: { play: [], draw: false, wait: false },
        result: { won: false, payout: 0, net: -100 },
      }),
    )
    await openTable(true)

    const result = screen.getByRole('region', { name: 'Przegrana' })
    expect(result).toHaveTextContent('Bot 1 zabiera pulę 300 żetonów')
    expect(result).toHaveTextContent('Tracisz wpisowe: 100')
  })

  it('closes a finished game and goes back to the setup to play again', async () => {
    const api = makaoServer(
      makeGame({ phase: 'finished', turn: null, winner: 'bot-1', actions: { play: [], draw: false, wait: false }, result: { won: false, payout: 0, net: -100 } }),
    )
    const { router } = await openTable(true)

    fireEvent.click(screen.getByRole('button', { name: 'Zagraj ponownie' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/gry/makao'))
    expect(api.callsTo('/api/makao/game/leave')).toHaveLength(1)
  })

  it('warns that leaving a game in progress loses the fee, and leaves only after a confirmation', async () => {
    const api = makaoServer(makeGame())
    const { router } = await openTable()

    fireEvent.click(screen.getByRole('button', { name: 'Opuść grę' }))
    expect(screen.getByRole('alert')).toHaveTextContent('traci wpisowe')
    expect(api.callsTo('/api/makao/game/leave')).toHaveLength(0)

    fireEvent.click(screen.getByRole('button', { name: 'Wyjdź i strać wpisowe' }))

    await waitFor(() => expect(router.state.location.pathname).toBe('/lobby'))
    expect(api.callsTo('/api/makao/game/leave')).toHaveLength(1)
  })

  it('can stay in the game after the warning', async () => {
    const api = makaoServer(makeGame())
    await openTable()

    fireEvent.click(screen.getByRole('button', { name: 'Opuść grę' }))
    fireEvent.click(screen.getByRole('button', { name: 'Zostań w grze' }))

    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(api.callsTo('/api/makao/game/leave')).toHaveLength(0)
  })

  it('goes to the setup when there is no open game', async () => {
    makaoServer(null)
    const { router } = renderRoute('/gry/makao/stol')

    await waitFor(() => expect(router.state.location.pathname).toBe('/gry/makao'))
  })

  it('shows an error when the game cannot be loaded', async () => {
    makaoServer(makeGame(), { '/api/makao/game': () => json({ detail: 'Błąd.' }, 500) })
    renderRoute('/gry/makao/stol')

    expect(await screen.findByRole('alert')).toHaveTextContent('Nie udało się wczytać gry')
  })
})
