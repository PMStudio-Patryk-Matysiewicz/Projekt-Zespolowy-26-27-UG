import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { fakeApi, json, player, type Handlers } from '../test/fakeApi'
import { renderRoute } from '../test/renderRoute'

const PROFILE_URL = '/api/auth/profile'
const PASSWORD_URL = '/api/auth/password'

const profile = {
  username: player.username,
  display_name: player.display_name,
  date_joined: '2026-11-03T18:12:44.120Z',
  balance: player.balance,
}

const body = (init?: RequestInit) => JSON.parse(String(init?.body ?? '{}'))

function apiWith(extra: Handlers = {}) {
  return fakeApi({
    loggedIn: true,
    handlers: {
      [PROFILE_URL]: (init) =>
        init?.method === 'PATCH' ? json({ ...profile, display_name: body(init).display_name }) : json(profile),
      [PASSWORD_URL]: () => new Response(null, { status: 204 }),
      ...extra,
    },
  })
}

async function openProfile() {
  const result = renderRoute('/profil')
  await screen.findByRole('region', { name: 'Twoje konto' })
  return result
}

const nameField = () => screen.getByLabelText('Nazwa wyświetlana')
const saveName = () => fireEvent.click(screen.getByRole('button', { name: 'Zapisz nazwę' }))

describe('ProfilePage', () => {
  it('shows the title in the top bar, the account data and marks Profil in the sidebar', async () => {
    apiWith()
    await openProfile()

    expect(screen.getByRole('heading', { level: 1, name: 'Profil' })).toBeInTheDocument()
    const account = screen.getByRole('region', { name: 'Twoje konto' })
    expect(account).toHaveTextContent('kamil_g')
    expect(account).toHaveTextContent('3 listopada 2026')
    expect(account).toHaveTextContent('12 450 żetonów'.replace(' ', ' '))
    const menu = screen.getByRole('navigation', { name: 'Menu gracza' })
    expect(within(menu).getByRole('link', { name: 'Profil' })).toHaveAttribute('aria-current', 'page')
    expect(nameField()).toHaveValue('Kamil')
  })

  it('says so when the profile cannot be loaded', async () => {
    apiWith({ [PROFILE_URL]: () => json({ detail: 'oops' }, 500) })
    renderRoute('/profil')

    expect(await screen.findByText(/Nie udało się wczytać profilu/)).toBeInTheDocument()
  })

  describe('display name', () => {
    it('saves a cleaned name and the lobby greets the new one', async () => {
      const api = apiWith()
      const { router } = await openProfile()

      fireEvent.change(nameField(), { target: { value: '  Mistrz   Ruletki ' } })
      saveName()

      expect(await screen.findByText('Zapisano nazwę wyświetlaną.')).toBeInTheDocument()
      const [, init] = api.callsTo(PROFILE_URL).find(([, init]) => init?.method === 'PATCH')!
      expect(JSON.parse(String(init!.body))).toEqual({ display_name: 'Mistrz Ruletki' })
      expect(nameField()).toHaveValue('Mistrz Ruletki')

      fireEvent.click(within(screen.getByRole('navigation', { name: 'Menu gracza' })).getByRole('link', { name: 'Lobby' }))
      expect(await screen.findByText('Cześć, Mistrz Ruletki!')).toBeInTheDocument()
      expect(router.state.location.pathname).toBe('/lobby')
    })

    it('does not send a name that is too short', async () => {
      const api = apiWith()
      await openProfile()

      fireEvent.change(nameField(), { target: { value: 'ab' } })
      saveName()

      expect(await screen.findByText(/co najmniej 3 znaki/)).toBeInTheDocument()
      expect(nameField()).toHaveAttribute('aria-invalid', 'true')
      expect(api.callsTo(PROFILE_URL).filter(([, init]) => init?.method === 'PATCH')).toHaveLength(0)
    })

    it('can clear the name, then the login is shown', async () => {
      apiWith()
      await openProfile()

      fireEvent.change(nameField(), { target: { value: '' } })
      saveName()

      expect(await screen.findByText(/Nazwa wyczyszczona/)).toHaveTextContent('kamil_g')
    })

    it('shows the answer of the server when the name is taken', async () => {
      apiWith({
        [PROFILE_URL]: (init) =>
          init?.method === 'PATCH' ? json({ display_name: ['Ta nazwa jest już zajęta.'] }, 400) : json(profile),
      })
      await openProfile()

      fireEvent.change(nameField(), { target: { value: 'Ela' } })
      saveName()

      expect(await screen.findByText('Ta nazwa jest już zajęta.')).toBeInTheDocument()
      expect(nameField()).toHaveAttribute('aria-invalid', 'true')
    })
  })

  describe('password', () => {
    function fill(current: string, next: string, again = next) {
      fireEvent.change(screen.getByLabelText('Obecne hasło'), { target: { value: current } })
      fireEvent.change(screen.getByLabelText('Nowe hasło'), { target: { value: next } })
      fireEvent.change(screen.getByLabelText('Powtórz nowe hasło'), { target: { value: again } })
      fireEvent.click(screen.getByRole('button', { name: 'Zmień hasło' }))
    }

    it('changes the password and clears the fields', async () => {
      const api = apiWith()
      await openProfile()

      fill('stare-haslo-1', 'nowe-haslo-2')

      expect(await screen.findByText(/Hasło zostało zmienione/)).toBeInTheDocument()
      const [, init] = api.callsTo(PASSWORD_URL)[0]
      expect(JSON.parse(String(init!.body))).toEqual({ current_password: 'stare-haslo-1', new_password: 'nowe-haslo-2' })
      expect(screen.getByLabelText('Obecne hasło')).toHaveValue('')
      expect(screen.getByLabelText('Nowe hasło')).toHaveValue('')
    })

    it('checks the fields before sending', async () => {
      const api = apiWith()
      await openProfile()

      fill('stare-haslo-1', 'nowe-haslo-2', 'inne-haslo-3')

      expect(await screen.findByText('Hasła nie są takie same.')).toBeInTheDocument()
      expect(api.callsTo(PASSWORD_URL)).toHaveLength(0)
      expect(screen.getByLabelText('Powtórz nowe hasło')).toHaveFocus()
    })

    it('shows the server message when the current password is wrong and keeps what was typed', async () => {
      apiWith({ [PASSWORD_URL]: () => json({ current_password: ['Obecne hasło jest błędne.'] }, 400) })
      await openProfile()

      fill('zle-haslo-9', 'nowe-haslo-2')

      expect(await screen.findByText('Obecne hasło jest błędne.')).toBeInTheDocument()
      expect(screen.getByLabelText('Obecne hasło')).toHaveAttribute('aria-invalid', 'true')
      await waitFor(() => expect(screen.getByRole('button', { name: 'Zmień hasło' })).toBeEnabled())
      expect(screen.getByLabelText('Nowe hasło')).toHaveValue('nowe-haslo-2')
    })
  })
})
