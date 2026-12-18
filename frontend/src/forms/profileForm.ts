// Checks of the profile forms. They mirror the backend (docs/api/profile.yaml and Django's default
// password validators), so most mistakes are caught before sending. The backend still validates
// everything; its errors are shown with toFormErrors.

import { DISPLAY_NAME_MAX, DISPLAY_NAME_MIN } from '../api/auth'

const PASSWORD_MIN_LENGTH = 8

// The server trims the name and turns repeated spaces into one, so the form does the same
// before it counts the characters.
export function cleanDisplayName(value: string): string {
  return value.trim().replace(/\s+/g, ' ')
}

// An empty name is fine (the username is shown instead).
export function validateDisplayName(value: string): string | undefined {
  const name = cleanDisplayName(value)
  if (name.length === 0) return undefined
  if (name.length < DISPLAY_NAME_MIN) return `Nazwa wyświetlana musi mieć co najmniej ${DISPLAY_NAME_MIN} znaki.`
  if (name.length > DISPLAY_NAME_MAX) return `Nazwa wyświetlana może mieć najwyżej ${DISPLAY_NAME_MAX} znaków.`
  return undefined
}

export type PasswordValues = {
  current_password: string
  new_password: string
  new_password_confirm: string
}

export type PasswordField = keyof PasswordValues

export const passwordFields: readonly PasswordField[] = ['current_password', 'new_password', 'new_password_confirm']

export const emptyPasswordValues: PasswordValues = { current_password: '', new_password: '', new_password_confirm: '' }

export function validatePasswordChange(values: PasswordValues): Partial<Record<PasswordField, string>> {
  const errors: Partial<Record<PasswordField, string>> = {}

  if (!values.current_password) errors.current_password = 'Podaj obecne hasło.'

  if (!values.new_password) errors.new_password = 'Podaj nowe hasło.'
  else if (values.new_password.length < PASSWORD_MIN_LENGTH)
    errors.new_password = `Hasło musi mieć co najmniej ${PASSWORD_MIN_LENGTH} znaków.`
  else if (/^\d+$/.test(values.new_password)) errors.new_password = 'Hasło nie może składać się z samych cyfr.'
  else if (values.new_password === values.current_password)
    errors.new_password = 'Nowe hasło musi się różnić od obecnego.'

  if (!values.new_password_confirm) errors.new_password_confirm = 'Powtórz nowe hasło.'
  else if (values.new_password_confirm !== values.new_password) errors.new_password_confirm = 'Hasła nie są takie same.'

  return errors
}
