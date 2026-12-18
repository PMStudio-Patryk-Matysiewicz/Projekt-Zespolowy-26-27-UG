import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react'

import { changePassword, getProfile, updateDisplayName } from '../api/auth'
import { toFormErrors } from '../api/errors'
import { useAuth } from '../auth/AuthContext'
import TextField from '../components/form/TextField'
import Button from '../components/ui/Button'
import { formatChips, formatFullDate } from '../format'
import {
  cleanDisplayName,
  emptyPasswordValues,
  passwordFields,
  validateDisplayName,
  validatePasswordChange,
  type PasswordField,
  type PasswordValues,
} from '../forms/profileForm'
import { useApiData } from '../hooks/useApiData'
import styles from './ProfilePage.module.css'

type Notice = { kind: 'success' | 'error'; text: string }

// "Profil": the player's data, a form for the display name and a form for the password.
// The title comes from the route's handle and is shown in the top bar.
export default function ProfilePage() {
  const profile = useApiData(getProfile)

  if (profile.status === 'loading') {
    return (
      <p className={styles.message} role="status">
        Ładowanie profilu…
      </p>
    )
  }
  if (profile.status === 'error') {
    return <p className={styles.message}>Nie udało się wczytać profilu. Odśwież stronę, aby spróbować ponownie.</p>
  }

  const { username, display_name, date_joined, balance } = profile.data

  return (
    <div className={styles.page}>
      <section className={styles.card} aria-labelledby="profile-data">
        <h2 id="profile-data" className={styles.cardTitle}>
          Twoje konto
        </h2>
        <dl className={styles.data}>
          <div>
            <dt>Login</dt>
            <dd>{username}</dd>
          </div>
          <div>
            <dt>Konto od</dt>
            <dd>{formatFullDate(new Date(date_joined))}</dd>
          </div>
          <div>
            <dt>Saldo</dt>
            <dd>{formatChips(balance)} żetonów</dd>
          </div>
        </dl>
      </section>

      <div className={styles.forms}>
        <DisplayNameForm initial={display_name} username={username} />
        <PasswordForm />
      </div>
    </div>
  )
}

function DisplayNameForm({ initial, username }: { initial: string; username: string }) {
  const auth = useAuth()
  const [value, setValue] = useState(initial)
  const [error, setError] = useState<string>()
  const [notice, setNotice] = useState<Notice>()
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return
    setNotice(undefined)

    const clientError = validateDisplayName(value)
    if (clientError) {
      setError(clientError)
      return
    }

    setError(undefined)
    setSubmitting(true)
    try {
      const saved = await updateDisplayName(cleanDisplayName(value))
      setValue(saved.display_name)
      auth.setDisplayName(saved.display_name)
      setNotice({
        kind: 'success',
        text: saved.display_name ? 'Zapisano nazwę wyświetlaną.' : `Nazwa wyczyszczona. Widać Twój login: ${username}.`,
      })
    } catch (err) {
      const { fields, form } = toFormErrors(err, ['display_name'])
      if (fields.display_name) setError(fields.display_name)
      else setNotice({ kind: 'error', text: form ?? 'Nie udało się zapisać nazwy.' })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className={styles.card} aria-labelledby="display-name-title">
      <h2 id="display-name-title" className={styles.cardTitle}>
        Nazwa przy stołach i w rankingu
      </h2>
      <form className={styles.form} onSubmit={handleSubmit} noValidate>
        <TextField
          label="Nazwa wyświetlana"
          name="display_name"
          autoComplete="nickname"
          value={value}
          error={error}
          hint="Od 3 do 50 znaków. Widać ją przy stołach i w rankingu. Puste pole oznacza, że widać login."
          disabled={submitting}
          onChange={(event) => {
            setValue(event.target.value)
            setError(undefined)
          }}
        />
        {notice && (
          <p className={notice.kind === 'success' ? styles.success : styles.formError} role={notice.kind === 'success' ? 'status' : 'alert'}>
            {notice.text}
          </p>
        )}
        <Button type="submit" disabled={submitting}>
          {submitting ? 'Zapisywanie…' : 'Zapisz nazwę'}
        </Button>
      </form>
    </section>
  )
}

function PasswordForm() {
  const formRef = useRef<HTMLFormElement>(null)
  const [values, setValues] = useState<PasswordValues>(emptyPasswordValues)
  const [errors, setErrors] = useState<Partial<Record<PasswordField, string>>>({})
  const [notice, setNotice] = useState<Notice>()
  const [submitting, setSubmitting] = useState(false)
  // Bumped after a failed submit, so focus moves to the first field with an error.
  const [focusRequest, setFocusRequest] = useState(0)

  useEffect(() => {
    if (focusRequest === 0) return
    formRef.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
  }, [focusRequest])

  function handleChange(event: ChangeEvent<HTMLInputElement>) {
    const field = event.target.name as PasswordField
    setValues((current) => ({ ...current, [field]: event.target.value }))
    setErrors((current) => (current[field] ? { ...current, [field]: undefined } : current))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return
    setNotice(undefined)

    const clientErrors = validatePasswordChange(values)
    if (Object.keys(clientErrors).length > 0) {
      setErrors(clientErrors)
      setFocusRequest((n) => n + 1)
      return
    }

    setSubmitting(true)
    try {
      await changePassword({ current_password: values.current_password, new_password: values.new_password })
      setValues(emptyPasswordValues)
      setErrors({})
      setNotice({ kind: 'success', text: 'Hasło zostało zmienione. Zostajesz zalogowany na tym urządzeniu.' })
    } catch (err) {
      const { fields, form } = toFormErrors(err, passwordFields)
      setErrors(fields)
      if (form) setNotice({ kind: 'error', text: form })
      setFocusRequest((n) => n + 1)
    } finally {
      setSubmitting(false)
    }
  }

  const fieldProps = (field: PasswordField) => ({
    name: field,
    value: values[field],
    error: errors[field],
    onChange: handleChange,
    disabled: submitting,
  })

  return (
    <section className={styles.card} aria-labelledby="password-title">
      <h2 id="password-title" className={styles.cardTitle}>
        Zmiana hasła
      </h2>
      <form ref={formRef} className={styles.form} onSubmit={handleSubmit} noValidate>
        <TextField label="Obecne hasło" type="password" autoComplete="current-password" {...fieldProps('current_password')} />
        <TextField
          label="Nowe hasło"
          type="password"
          autoComplete="new-password"
          hint="Co najmniej 8 znaków, nie same cyfry i nie zbyt popularne."
          {...fieldProps('new_password')}
        />
        <TextField label="Powtórz nowe hasło" type="password" autoComplete="new-password" {...fieldProps('new_password_confirm')} />
        {notice && (
          <p className={notice.kind === 'success' ? styles.success : styles.formError} role={notice.kind === 'success' ? 'status' : 'alert'}>
            {notice.text}
          </p>
        )}
        <Button type="submit" disabled={submitting}>
          {submitting ? 'Zmiana hasła…' : 'Zmień hasło'}
        </Button>
      </form>
    </section>
  )
}
