import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { makeRace, runFakeRace } from '../../test/racingApi'
import RaceLive from './RaceLive'

// Result of the fake race: 1. Burza, 2. Kometa, 3. Wicher, 4. Grom, 5. Lotna, Iskra DNF.
describe('RaceLive: the first three at the finish', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('marks the lanes of the first three with their place and name once they cross the line', () => {
    const { container } = render(<RaceLive race={runFakeRace(makeRace())} onDone={() => {}} />)
    expect(screen.queryByText(/miejsce ·/)).not.toBeInTheDocument()

    act(() => vi.advanceTimersByTime(120_000)) // the whole replay

    expect(screen.getByText('1. miejsce · Burza')).toBeInTheDocument()
    expect(screen.getByText('2. miejsce · Kometa')).toBeInTheDocument()
    expect(screen.getByText('3. miejsce · Wicher')).toBeInTheDocument()
    expect(screen.getAllByText(/miejsce ·/)).toHaveLength(3)

    const lanes = Array.from(container.querySelectorAll('[class*=lane]')).filter((lane) => lane.querySelector('[class*=lanePath]'))
    const tinted = lanes.filter((lane) => /podium/.test(lane.className))
    expect(tinted.map((lane) => lane.querySelector('[class*=placing]')?.textContent)).toEqual([
      '1. miejsce · Burza',
      '2. miejsce · Kometa',
      '3. miejsce · Wicher',
    ])
    expect(tinted.map((lane) => lane.className.match(/first|second|third/)?.[0])).toEqual(['first', 'second', 'third'])
  })
})
