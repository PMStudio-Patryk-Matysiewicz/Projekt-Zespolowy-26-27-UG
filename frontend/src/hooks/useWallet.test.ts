import { act, renderHook, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import WalletProvider from '../components/player/WalletProvider'
import { useSetWallet, useWallet } from './useWallet'

const fetchMock = vi.fn<typeof fetch>()

beforeEach(() => {
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  fetchMock.mockReset()
  vi.unstubAllGlobals()
})

const wallet = { balance: 12450, result_7d: -300, bonus_available: true, next_bonus_at: null }

function renderWallet() {
  return renderHook(() => ({ wallet: useWallet(), setWallet: useSetWallet() }), { wrapper: WalletProvider })
}

describe('useWallet', () => {
  it('starts loading, then returns the wallet from GET /api/wallet', async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(wallet), { status: 200 }))

    const { result } = renderWallet()

    expect(result.current.wallet).toEqual({ status: 'loading' })
    await waitFor(() => expect(result.current.wallet).toEqual({ status: 'ready', ...wallet }))
    expect(fetchMock.mock.calls[0][0]).toBe('/api/wallet')
  })

  it('returns an error when the request fails', async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'Not authenticated' }), { status: 403 }))

    const { result } = renderWallet()

    await waitFor(() => expect(result.current.wallet).toEqual({ status: 'error' }))
  })

  it('takes a newer wallet from a page, e.g. after claiming the bonus', async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(wallet), { status: 200 }))
    const { result } = renderWallet()
    await waitFor(() => expect(result.current.wallet.status).toBe('ready'))

    const claimed = { ...wallet, balance: 12950, bonus_available: false, next_bonus_at: '2026-12-12T23:00:00Z' }
    act(() => result.current.setWallet(claimed))

    expect(result.current.wallet).toEqual({ status: 'ready', ...claimed })
  })

  it('must be used inside WalletProvider', () => {
    // React logs the thrown error; keep the test output clean.
    const consoleError = vi.spyOn(console, 'error').mockImplementation(() => {})
    expect(() => renderHook(() => useWallet())).toThrow('useWallet must be used inside WalletProvider')
    consoleError.mockRestore()
  })
})
