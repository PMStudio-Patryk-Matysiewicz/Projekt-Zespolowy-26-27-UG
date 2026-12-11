import type { ReactNode } from 'react'

import { useWalletLoader, WalletContext } from '../../hooks/useWallet'

// Loads the wallet once and shares it with the top bar and the pages below.
export default function WalletProvider({ children }: { children: ReactNode }) {
  const value = useWalletLoader()
  return <WalletContext.Provider value={value}>{children}</WalletContext.Provider>
}
