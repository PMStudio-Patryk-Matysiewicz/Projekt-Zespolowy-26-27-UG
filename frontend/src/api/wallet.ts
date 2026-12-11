import { api } from './client'

// Response of GET /api/wallet and POST /api/wallet/bonus (wallet.WalletSerializer), in chips.
export type Wallet = {
  balance: number
  result_7d: number // net chips from the last 7 days, without the starting pool
  bonus_available: boolean // the daily bonus can be claimed now
  next_bonus_at: string | null // ISO 8601: when it can be claimed again (next midnight in Europe/Warsaw)
}

export function getWallet(): Promise<Wallet> {
  return api.get<Wallet>('/api/wallet')
}

// Chips paid by the daily bonus (wallet.services.DAILY_BONUS_AMOUNT).
export const DAILY_BONUS = 500

// Body of the 409 from POST /api/wallet/bonus when the bonus was already claimed today.
export type BonusAlreadyClaimed = {
  detail: string
  next_bonus_at: string
}

// Claims the daily bonus: +500 chips and a `bonus` transaction. Returns the wallet after the claim.
// 409 BonusAlreadyClaimed on a second claim the same day; the server never pays twice.
export function claimDailyBonus(): Promise<Wallet> {
  return api.post<Wallet>('/api/wallet/bonus')
}

// One entry of the wallet ledger (wallet.Transaction). `amount` is signed: negative = chips spent.
// `type` is one of TransactionType; the backend may add more, so the page copes with unknown ones.
export type Transaction = {
  id: number
  type: string
  amount: number
  balance_after: number
  description: string
  created_at: string // ISO 8601
}

// Values of wallet.Transaction.Type ('bonus' is the daily bonus).
export type TransactionType = 'starting_pool' | 'bet' | 'win' | 'refund' | 'bonus'

export const TRANSACTION_DAYS = 30

// GET /api/wallet/transactions?days=30 (wallet.TransactionListView) -> Transaction[] of the logged-in
// player from the last `days` days, newest first. With `days` the list is a plain array, not paginated.
// If the request fails the page shows "unavailable".
export function getTransactions(days = TRANSACTION_DAYS): Promise<Transaction[]> {
  return api.get<Transaction[]>(`/api/wallet/transactions?days=${days}`)
}

// GET /api/wallet/bonus (wallet.DailyBonusSerializer). If the request fails the page shows "coming soon".
export type DailyBonus = {
  amount: number // chips per claim
  last_claimed_at: string | null // ISO 8601, null = never claimed
  next_available_at: string | null // ISO 8601, null or in the past = can be claimed now
}

export function getDailyBonus(): Promise<DailyBonus> {
  return api.get<DailyBonus>('/api/wallet/bonus')
}
