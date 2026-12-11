import { useState } from 'react'

import { ApiError } from '../../api/client'
import { toFormErrors } from '../../api/errors'
import { claimDailyBonus, DAILY_BONUS, type BonusAlreadyClaimed } from '../../api/wallet'
import { formatChips, formatDuration } from '../../format'
import { useNow } from '../../hooks/useNow'
import { useSetWallet, useWallet, type WalletState } from '../../hooks/useWallet'
import { GiftIcon } from '../icons'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import styles from './BonusBanner.module.css'

type Message = { tone: 'success' | 'error'; text: string }

// The bonus can be claimed when the server says so, or once the time it gave has passed
// (the lobby can stay open past midnight).
function bonusAvailable(wallet: WalletState & { status: 'ready' }, now: number): boolean {
  if (wallet.bonus_available) return true
  return wallet.next_bonus_at ? Date.parse(wallet.next_bonus_at) <= now : false
}

function description(wallet: WalletState, available: boolean, now: number): string {
  if (wallet.status === 'loading') return 'Sprawdzanie bonusu…'
  if (wallet.status === 'error') return 'Nie udało się sprawdzić bonusu. Odśwież stronę, aby spróbować ponownie.'
  if (available) return `Odbierz +${formatChips(DAILY_BONUS)} żetonów. Bonus możesz odebrać raz dziennie.`
  if (!wallet.next_bonus_at) return 'Dzisiejszy bonus już odebrany. Kolejny jutro.'
  return `Dzisiejszy bonus już odebrany. Kolejny za ${formatDuration(Date.parse(wallet.next_bonus_at) - now)}.`
}

// Daily bonus in the lobby: a claim button while the bonus is available, otherwise when the next one comes.
// The state comes from GET /api/wallet (bonus_available, next_bonus_at), shared with the top bar.
export default function BonusBanner() {
  const wallet = useWallet()
  const setWallet = useSetWallet()
  const now = useNow(30_000)
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState<Message>()

  const available = wallet.status === 'ready' && bonusAvailable(wallet, now)

  async function claim() {
    if (pending || wallet.status !== 'ready') return
    setPending(true)
    setMessage(undefined)
    try {
      setWallet(await claimDailyBonus())
      setMessage({ tone: 'success', text: `Dodano +${formatChips(DAILY_BONUS)} żetonów do salda.` })
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        // Already claimed today (e.g. in another tab): the server paid nothing, so the balance stays.
        const body = err.data as Partial<BonusAlreadyClaimed> | undefined
        setWallet({
          balance: wallet.balance,
          result_7d: wallet.result_7d,
          bonus_available: false,
          next_bonus_at: body?.next_bonus_at ?? null,
        })
        setMessage({ tone: 'error', text: 'Dzisiejszy bonus został już odebrany.' })
      } else {
        setMessage({ tone: 'error', text: toFormErrors(err, []).form ?? 'Nie udało się odebrać bonusu.' })
      }
    } finally {
      setPending(false)
    }
  }

  return (
    <section className={styles.bonus} aria-labelledby="bonus-title">
      <span className={styles.icon}>
        <GiftIcon />
      </span>
      <div className={styles.text}>
        <h2 id="bonus-title" className={styles.title}>
          Bonus dzienny
        </h2>
        <p className={styles.description}>{description(wallet, available, now)}</p>
        {message && (
          <p
            className={message.tone === 'success' ? styles.success : styles.error}
            role={message.tone === 'success' ? 'status' : 'alert'}
          >
            {message.text}
          </p>
        )}
      </div>
      {available ? (
        <Button variant="gold" onClick={claim} disabled={pending}>
          {pending ? 'Odbieranie…' : `Odbierz +${formatChips(DAILY_BONUS)}`}
        </Button>
      ) : (
        wallet.status === 'ready' && <Badge tone="green">Odebrano</Badge>
      )}
    </section>
  )
}
