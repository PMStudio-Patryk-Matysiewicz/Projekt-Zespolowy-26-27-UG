import { describe, expect, it } from 'vitest'

import { cleanDisplayName, emptyPasswordValues, validateDisplayName, validatePasswordChange } from './profileForm'

describe('display name', () => {
  it('is trimmed and repeated spaces become one, like on the server', () => {
    expect(cleanDisplayName('  Mistrz   Ruletki ')).toBe('Mistrz Ruletki')
  })

  it('may be empty, then the username is shown', () => {
    expect(validateDisplayName('')).toBeUndefined()
    expect(validateDisplayName('    ')).toBeUndefined()
  })

  it('needs 3 to 50 characters after cleaning', () => {
    expect(validateDisplayName('ab')).toMatch(/co najmniej 3/)
    expect(validateDisplayName('  a  ')).toMatch(/co najmniej 3/)
    expect(validateDisplayName('abc')).toBeUndefined()
    expect(validateDisplayName('a'.repeat(50))).toBeUndefined()
    expect(validateDisplayName('a'.repeat(51))).toMatch(/najwyżej 50/)
  })
})

describe('password change', () => {
  const valid = { current_password: 'stare-haslo-1', new_password: 'nowe-haslo-2', new_password_confirm: 'nowe-haslo-2' }

  it('accepts a good change', () => {
    expect(validatePasswordChange(valid)).toEqual({})
  })

  it('asks for every field', () => {
    expect(Object.keys(validatePasswordChange(emptyPasswordValues))).toEqual([
      'current_password',
      'new_password',
      'new_password_confirm',
    ])
  })

  it('refuses a short, numeric or unchanged password and a wrong repeat', () => {
    expect(validatePasswordChange({ ...valid, new_password: 'krotkie', new_password_confirm: 'krotkie' }).new_password).toMatch(
      /co najmniej 8/,
    )
    expect(validatePasswordChange({ ...valid, new_password: '12345678', new_password_confirm: '12345678' }).new_password).toMatch(
      /samych cyfr/,
    )
    expect(validatePasswordChange({ ...valid, new_password: valid.current_password, new_password_confirm: valid.current_password }).new_password).toMatch(
      /różnić/,
    )
    expect(validatePasswordChange({ ...valid, new_password_confirm: 'inne-haslo-3' }).new_password_confirm).toMatch(/nie są takie same/)
  })
})
