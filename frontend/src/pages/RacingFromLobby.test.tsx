import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { racingServer } from '../test/racingApi'
import { renderRoute } from '../test/renderRoute'

// Horse racing can be reached from the lobby: its card and its sidebar entry. Kept apart from
// LobbyPage.test.tsx so that each game's branch adds its own file instead of editing a shared one.
describe('Horse racing from the lobby', () => {
  it('draws a race from its card', async () => {
    racingServer()
    const { router } = renderRoute('/lobby')
    const card = (await screen.findAllByRole('article')).find((article) => within(article).queryByText('Wyścigi konne'))!

    fireEvent.click(within(card).getByRole('link', { name: 'Graj' }))

    expect(await screen.findByRole('heading', { name: 'Wyścig #12' }, { timeout: 3000 })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/gry/wyscigi/12')
  })

  it('links horse racing in the sidebar', async () => {
    racingServer()
    renderRoute('/lobby')
    await screen.findByRole('heading', { name: 'Lobby' })

    const menu = screen.getByRole('navigation', { name: 'Menu gracza' })
    expect(within(menu).getByRole('link', { name: 'Wyścigi konne' })).toHaveAttribute('href', '/gry/wyscigi')
  })
})
