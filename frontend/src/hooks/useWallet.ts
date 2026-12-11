import { createContext, useContext, useEffect, useState } from 'react'

import { getWallet, type Wallet } from '../api/wallet'

export type WalletState = { status: 'loading' } | ({ status: 'ready' } & Wallet) | { status: 'error' }

export type WalletContextValue = {
  wallet: WalletState
  // Replaces the wallet with a newer one from the server (e.g. the answer to claiming the bonus).
  setWallet: (wallet: Wallet) => void
}

// One wallet for all pages of a logged-in player (WalletProvider in PlayerLayout), so the balance
// in the top bar changes as soon as a page gets a new one.
export const WalletContext = createContext<WalletContextValue | null>(null)

// Loads the player's wallet once when the component mounts. Used by WalletProvider.
export function useWalletLoader(): WalletContextValue {
  const [wallet, setState] = useState<WalletState>({ status: 'loading' })

  useEffect(() => {
    // Ignore a response that arrives after unmount (or after StrictMode's extra mount in dev).
    let active = true
    getWallet()
      .then((data) => {
        if (active) setState({ status: 'ready', ...data })
      })
      .catch(() => {
        if (active) setState({ status: 'error' })
      })
    return () => {
      active = false
    }
  }, [])

  return { wallet, setWallet: (data) => setState({ status: 'ready', ...data }) }
}

function useWalletContext(): WalletContextValue {
  const context = useContext(WalletContext)
  if (!context) throw new Error('useWallet must be used inside WalletProvider')
  return context
}

// The player's wallet: balance and the state of the daily bonus.
export function useWallet(): WalletState {
  return useWalletContext().wallet
}

export function useSetWallet(): WalletContextValue['setWallet'] {
  return useWalletContext().setWallet
}
