import { useMatches } from 'react-router'

import type { PageHandle } from '../components/player/TopBar'

// The handle (title and the line under it) of the deepest matched route that has a title.
// Used by the guest layout; the player's top bar reads the same handle.
export function usePageHandle(): PageHandle | undefined {
  const matches = useMatches()
  for (let i = matches.length - 1; i >= 0; i--) {
    const handle = matches[i].handle as Partial<PageHandle> | undefined
    if (handle?.title) return handle as PageHandle
  }
  return undefined
}
