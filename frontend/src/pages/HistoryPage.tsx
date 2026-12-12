import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'

import { getHistory, type HistoryPage as Page, type HistorySummary as Summary } from '../api/history'
import HistorySummary from '../components/history/HistorySummary'
import HistoryTable from '../components/history/HistoryTable'
import Button from '../components/ui/Button'
import { historyFilters, pageCount, parseFilter, parsePage, type HistoryFilter } from '../history'
import type { ApiData } from '../hooks/useApiData'
import styles from './HistoryPage.module.css'

type Loaded = { filter: HistoryFilter; page: number; state: ApiData<Page> }

// "Historia gier": settled Blackjack rounds and race bets, newest first, 20 per page,
// with totals for the chosen game. The filter and the page live in the address (?gra=…&strona=…),
// so a refresh or the back button keeps them. The title comes from the route's handle.
export default function HistoryPage() {
  const [params, setParams] = useSearchParams()
  const filter = parseFilter(params.get('gra'))
  const page = parsePage(params.get('strona'))
  const [loaded, setLoaded] = useState<Loaded | null>(null)

  useEffect(() => {
    // Ignore a response that arrives after the filter or the page changed again.
    let active = true
    getHistory({ game: filter === 'all' ? undefined : filter, page })
      .then((data) => {
        if (active) setLoaded({ filter, page, state: { status: 'ready', data } })
      })
      .catch(() => {
        if (active) setLoaded({ filter, page, state: { status: 'error' } })
      })
    return () => {
      active = false
    }
  }, [filter, page])

  const current = loaded && loaded.filter === filter && loaded.page === page ? loaded.state : { status: 'loading' as const }

  // The totals do not depend on the page: keep the last ones while another page of the same game loads.
  let summary: ApiData<Summary> = { status: 'loading' }
  if (current.status === 'ready') summary = { status: 'ready', data: current.data.summary }
  else if (current.status === 'error') summary = { status: 'error' }
  else if (loaded?.filter === filter && loaded.state.status === 'ready') summary = { status: 'ready', data: loaded.state.data.summary }

  function show(nextFilter: HistoryFilter, nextPage: number) {
    const next = new URLSearchParams()
    if (nextFilter !== 'all') next.set('gra', nextFilter)
    if (nextPage > 1) next.set('strona', String(nextPage))
    setParams(next)
  }

  const pages = current.status === 'ready' ? pageCount(current.data.count) : 1
  const empty = historyFilters.find((item) => item.id === filter)?.empty

  let message: string | undefined
  if (current.status === 'loading') message = 'Ładowanie historii…'
  else if (current.status === 'error') message = page > 1 ? 'Nie ma takiej strony historii.' : 'Historia gier jest chwilowo niedostępna.'
  else if (current.data.results.length === 0) message = empty

  return (
    <>
      <HistorySummary summary={summary} />

      <section aria-labelledby="history-title">
        <h2 id="history-title" className={styles.srOnly}>
          Rozegrane gry
        </h2>

        <div className={styles.toolbar}>
          <div className={styles.filters} role="group" aria-label="Gra">
            {historyFilters.map(({ id, label }) => (
              <button
                key={id}
                type="button"
                className={styles.filter}
                aria-pressed={filter === id}
                onClick={() => show(id, 1)}
              >
                {label}
              </button>
            ))}
          </div>
          <span className={styles.sort}>Od najnowszych</span>
        </div>

        <div className={styles.tableBox}>
          {current.status === 'ready' && current.data.results.length > 0 && <HistoryTable entries={current.data.results} />}
          {message && (
            <div className={styles.message}>
              <p role={current.status === 'loading' ? 'status' : undefined}>{message}</p>
              {current.status === 'error' && page > 1 && (
                <Button variant="secondary" size="small" onClick={() => show(filter, 1)}>
                  Wróć do pierwszej strony
                </Button>
              )}
              {current.status === 'ready' && filter === 'all' && (
                <Button to="/lobby" size="small">
                  Wybierz grę w lobby
                </Button>
              )}
            </div>
          )}
        </div>

        {current.status === 'ready' && current.data.count > 0 && (
          <nav className={styles.pagination} aria-label="Strony historii">
            <span className={styles.pageInfo}>
              Strona {page} z {pages}
            </span>
            <div className={styles.pageButtons}>
              <Button variant="secondary" size="small" disabled={page <= 1} onClick={() => show(filter, page - 1)}>
                Poprzednia
              </Button>
              <Button variant="secondary" size="small" disabled={page >= pages} onClick={() => show(filter, page + 1)}>
                Następna
              </Button>
            </div>
          </nav>
        )}
      </section>
    </>
  )
}
