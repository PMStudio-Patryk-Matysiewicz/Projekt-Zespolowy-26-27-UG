import { HISTORY_PAGE_SIZE, type HistoryEntry, type HistoryGame, type HistoryResult } from './api/history'
import type { BadgeTone } from './components/ui/Badge'

export type HistoryFilter = 'all' | HistoryGame

export const historyFilters: { id: HistoryFilter; label: string; empty: string }[] = [
  { id: 'all', label: 'Wszystkie', empty: 'Nie masz jeszcze rozegranych gier.' },
  { id: 'blackjack', label: 'Blackjack', empty: 'Nie masz jeszcze rozegranych rund Blackjacka.' },
  { id: 'makao', label: 'Makao', empty: 'Nie masz jeszcze rozegranych partii Makao.' },
  { id: 'racing', label: 'Wyścigi', empty: 'Nie masz jeszcze rozliczonych zakładów na wyścigi.' },
]

// ?gra=… in the address; anything unknown means all games.
export function parseFilter(value: string | null): HistoryFilter {
  return historyFilters.some((filter) => filter.id === value) ? (value as HistoryFilter) : 'all'
}

// ?strona=… in the address; anything that is not a page number means the first page.
export function parsePage(value: string | null): number {
  const page = Number(value)
  return Number.isInteger(page) && page >= 1 ? page : 1
}

export function pageCount(count: number): number {
  return Math.max(1, Math.ceil(count / HISTORY_PAGE_SIZE))
}

export const resultLabels: Record<HistoryResult, { label: string; tone: BadgeTone }> = {
  win: { label: 'Wygrana', tone: 'green' },
  loss: { label: 'Przegrana', tone: 'red' },
  push: { label: 'Remis', tone: 'neutral' },
  blackjack: { label: 'Blackjack', tone: 'gold' },
}

const betTypeLabels = { win: 'Zwycięzca', place: 'Miejsce (top 3)' }

// "Blackjack", "Makao" or "Wyścig #2481".
export function entryTitle(entry: HistoryEntry): string {
  if (entry.game === 'blackjack') return 'Blackjack'
  if (entry.game === 'makao') return 'Makao'
  return `Wyścig #${entry.details.race_id}`
}

// "Stół #8 · runda 12", "Partia #31" or "Zwycięzca · Iskra · kurs 3.40".
export function entryDetails(entry: HistoryEntry): string {
  if (entry.game === 'blackjack') return `Stół #${entry.details.session_id} · runda ${entry.details.round_no}`
  if (entry.game === 'makao') return `Partia #${entry.details.session_id}`
  const { bet_type, horse, odds } = entry.details
  return [betTypeLabels[bet_type] ?? bet_type, horse, `kurs ${odds.toFixed(2)}`].filter(Boolean).join(' · ')
}

// 0.4123 -> "41%"
export function formatWinRate(rate: number): string {
  return `${Math.round(rate * 100)}%`
}
