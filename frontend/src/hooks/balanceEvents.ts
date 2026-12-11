import { useEffect, useState } from 'react'

import { getWallet } from '../api/wallet'
import type { WalletState } from './useWallet'

// A game that changed the balance (a bet, a payout) announces the new one, so the top bar and the
// game page show it without loading the wallet again. Kept out of useWallet.ts on purpose.
const BALANCE_EVENT = 'zerorisk:balance'

export function announceBalance(balance: number) {
  window.dispatchEvent(new CustomEvent<number>(BALANCE_EVENT, { detail: balance }))
}

// Reads the balance again and announces it; for responses that do not carry the new balance.
export async function reloadBalance(): Promise<void> {
  try {
    const { balance } = await getWallet()
    announceBalance(balance)
  } catch {
    // The old balance stays; the next page load shows the right one.
  }
}

// The wallet with the last announced balance on top. A newer wallet from useWallet (a new object,
// e.g. after claiming the daily bonus) wins again until the next announcement.
export function useAnnouncedBalance<W extends WalletState>(wallet: W): W {
  const [announced, setAnnounced] = useState<{ balance: number; over: W } | null>(null)

  useEffect(() => {
    const onBalance = (event: Event) => setAnnounced({ balance: (event as CustomEvent<number>).detail, over: wallet })
    window.addEventListener(BALANCE_EVENT, onBalance)
    return () => window.removeEventListener(BALANCE_EVENT, onBalance)
  }, [wallet])

  if (!announced || announced.over !== wallet) return wallet
  return { ...wallet, status: 'ready', balance: announced.balance }
}
