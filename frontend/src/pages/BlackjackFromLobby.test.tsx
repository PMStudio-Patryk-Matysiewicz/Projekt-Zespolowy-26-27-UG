import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { fakeApi, json } from '../test/fakeApi'
import { renderRoute } from '../test/renderRoute'

// Blackjack can be reached from the lobby: its card and its sidebar entry. Kept apart from
// LobbyPage.test.tsx so that each game's branch adds its own file instead of editing a shared one.
describe('Blackjack from the lobby', () => {
  it('opens the blackjack table setup from its card', async () => {
    fakeApi({
      loggedIn: true,
      handlers: { '/api/blackjack/table': () => json({ detail: 'No open blackjack table.' }, 404) },
    })
    const { router } = renderRoute('/lobby')
    const card = (await screen.findAllByRole('article')).find((article) => within(article).queryByText('Blackjack'))!

    fireEvent.click(within(card).getByRole('link', { name: 'Graj' }))

    expect(await screen.findByRole('heading', { level: 1, name: 'Blackjack' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/gry/blackjack')
  })

  it('links blackjack in the sidebar', async () => {
    fakeApi({ loggedIn: true })
    renderRoute('/lobby')
    await screen.findByRole('heading', { name: 'Lobby' })

    const menu = screen.getByRole('navigation', { name: 'Menu gracza' })
    expect(within(menu).getByRole('link', { name: 'Blackjack' })).toHaveAttribute('href', '/gry/blackjack')
  })
})
