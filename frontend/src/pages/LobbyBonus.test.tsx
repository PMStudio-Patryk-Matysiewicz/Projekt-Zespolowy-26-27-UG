import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { fakeApi, json, wallet, type Handlers } from '../test/fakeApi'
import { renderRoute } from '../test/renderRoute'

// SCRUM-78: the daily bonus in the lobby. Kept apart from LobbyPage.test.tsx so that this branch
// adds its own file instead of editing a shared one.

const HOUR = 60 * 60 * 1000

// The lobby needs a logged-in player; fakeApi's player has 12 450 chips.
async function openLobby(handlers?: Handlers) {
  const api = fakeApi({ loggedIn: true, handlers })
  renderRoute('/lobby')
  await screen.findByRole('heading', { name: 'Lobby' })
  return api
}

describe('LobbyPage: daily bonus', () => {
  it('says so when the bonus cannot be checked, and offers no claim', async () => {
    await openLobby({ '/api/wallet': () => new Response('', { status: 404 }) })

    expect(await screen.findByText(/Nie udało się sprawdzić bonusu/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Odbierz/ })).not.toBeInTheDocument()
  })

  const bonusSection = () => screen.getByRole('region', { name: 'Bonus dzienny' })
  const tomorrow = () => new Date(Date.now() + 5 * HOUR + 30_000).toISOString()

  it('claims the bonus: +500 chips in the top bar, then shows when the next one comes', async () => {
    const api = await openLobby({
      '/api/wallet/bonus': (init) =>
        init?.method === 'POST'
          ? json(wallet({ balance: 12950, bonus_available: false, next_bonus_at: tomorrow() }))
          : new Response(null, { status: 405 }),
    })

    const claim = await within(bonusSection()).findByRole('button', { name: 'Odbierz +500' })
    expect(within(bonusSection()).getByText(/raz dziennie/)).toBeInTheDocument()
    fireEvent.click(claim)

    expect(await within(bonusSection()).findByRole('status')).toHaveTextContent('Dodano +500 żetonów do salda.')
    expect(within(screen.getByRole('banner')).getByText('12 950')).toBeInTheDocument()
    expect(within(bonusSection()).getByText(/Kolejny za 5 h\./)).toBeInTheDocument()
    expect(within(bonusSection()).getByText('Odebrano')).toBeInTheDocument()
    expect(within(bonusSection()).queryByRole('button')).not.toBeInTheDocument()
    expect(api.callsTo('/api/wallet/bonus')).toHaveLength(1)
  })

  it('sends one claim even when the button is clicked twice', async () => {
    let answer: (response: Response) => void = () => {}
    const api = await openLobby({
      '/api/wallet/bonus': () => new Promise<Response>((resolve) => (answer = resolve)),
    })

    const claim = await within(bonusSection()).findByRole('button', { name: 'Odbierz +500' })
    fireEvent.click(claim)
    const pending = await within(bonusSection()).findByRole('button', { name: 'Odbieranie…' })
    expect(pending).toBeDisabled()
    fireEvent.click(pending)

    answer(json(wallet({ balance: 12950, bonus_available: false, next_bonus_at: tomorrow() })))
    expect(await within(bonusSection()).findByText('Odebrano')).toBeInTheDocument()
    expect(api.callsTo('/api/wallet/bonus')).toHaveLength(1)
  })

  it('shows no claim button when the bonus was already claimed today', async () => {
    await openLobby({ '/api/wallet': () => json(wallet({ bonus_available: false, next_bonus_at: tomorrow() })) })

    expect(await within(bonusSection()).findByText(/Dzisiejszy bonus już odebrany\. Kolejny za 5 h\./)).toBeInTheDocument()
    expect(within(bonusSection()).getByText('Odebrano')).toBeInTheDocument()
    expect(within(bonusSection()).queryByRole('button')).not.toBeInTheDocument()
  })

  it('offers the bonus again once the next one is due', async () => {
    const due = new Date(Date.now() - 1000).toISOString()
    await openLobby({ '/api/wallet': () => json(wallet({ bonus_available: false, next_bonus_at: due })) })

    expect(await within(bonusSection()).findByRole('button', { name: 'Odbierz +500' })).toBeEnabled()
  })

  it('shows an error and keeps the balance when the bonus was already claimed elsewhere (409)', async () => {
    await openLobby({
      '/api/wallet/bonus': () => json({ detail: 'Daily bonus already claimed.', next_bonus_at: tomorrow() }, 409),
    })

    fireEvent.click(await within(bonusSection()).findByRole('button', { name: 'Odbierz +500' }))

    expect(await within(bonusSection()).findByRole('alert')).toHaveTextContent('Dzisiejszy bonus został już odebrany.')
    expect(within(screen.getByRole('banner')).getByText('12 450')).toBeInTheDocument()
    expect(within(bonusSection()).queryByRole('button')).not.toBeInTheDocument()
    expect(within(bonusSection()).getByText(/Kolejny za 5 h\./)).toBeInTheDocument()
  })

  it('lets the player try again after a server error', async () => {
    await openLobby({ '/api/wallet/bonus': () => json({ detail: 'Server error' }, 500) })

    fireEvent.click(await within(bonusSection()).findByRole('button', { name: 'Odbierz +500' }))

    expect(await within(bonusSection()).findByRole('alert')).toHaveTextContent('Wystąpił błąd serwera.')
    expect(within(bonusSection()).getByRole('button', { name: 'Odbierz +500' })).toBeEnabled()
  })
})
