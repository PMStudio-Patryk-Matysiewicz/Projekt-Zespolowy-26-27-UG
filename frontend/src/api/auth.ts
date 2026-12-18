import { api } from './client'

// The logged-in player, as returned by register, login and me (accounts.PlayerSerializer).
export type Player = {
  id: number
  username: string
  email: string
  display_name: string
  balance: number
}

// Body of POST /api/auth/register; the backend checks the password with Django's validators.
export type RegisterRequest = {
  username: string
  email: string
  display_name: string
  password: string
}

// Body of POST /api/auth/login; `login` is a username or an e-mail address.
export type LoginRequest = {
  login: string
  password: string
}

// Creates the account and starts a session.
export function register(data: RegisterRequest): Promise<Player> {
  return api.post('/api/auth/register', data)
}

// Starts a session. Wrong credentials give 400 with one message for the whole form.
export function login(data: LoginRequest): Promise<Player> {
  return api.post('/api/auth/login', data)
}

// Ends the session (204).
export function logout(): Promise<void> {
  return api.post('/api/auth/logout')
}

// The player of the current session; 403 when nobody is logged in.
export function getMe(): Promise<Player> {
  return api.get('/api/auth/me')
}

// GET /api/auth/profile (docs/api/profile.yaml): the profile page. `display_name` is empty when
// the player has not chosen one; the rankings and tables then show the username.
export type Profile = {
  username: string
  display_name: string
  date_joined: string // ISO 8601
  balance: number
}

export const DISPLAY_NAME_MIN = 3
export const DISPLAY_NAME_MAX = 50

export function getProfile(): Promise<Profile> {
  return api.get('/api/auth/profile')
}

// PATCH /api/auth/profile: only the display name can change. The server trims it and collapses
// repeated spaces; an empty name clears it. 400 { display_name: [...] } when it is too short, too
// long or taken by someone else (case ignored).
export function updateDisplayName(displayName: string): Promise<Profile> {
  return api.patch('/api/auth/profile', { display_name: displayName })
}

export type PasswordChangeRequest = {
  current_password: string
  new_password: string
}

// POST /api/auth/password (204). The player stays logged in. 400 { current_password | new_password:
// [...] } when the current password is wrong or the new one is refused; nothing changes then.
export function changePassword(data: PasswordChangeRequest): Promise<void> {
  return api.post('/api/auth/password', data)
}
