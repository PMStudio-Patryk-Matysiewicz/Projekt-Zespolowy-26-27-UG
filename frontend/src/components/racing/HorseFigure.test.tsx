import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { laneColors } from '../../racing'
import HorseFigure from './HorseFigure'

describe('HorseFigure', () => {
  it('is read as the lane and shows its number', () => {
    render(<HorseFigure lane={3} />)

    const horse = screen.getByRole('img', { name: 'Tor 3' })
    expect(horse).toHaveTextContent('3')
  })

  it('paints the body and the head in the colour of the lane, the number in its text colour', () => {
    const { container } = render(<HorseFigure lane={2} />)
    const { background, color } = laneColors(2)

    const circles = container.querySelectorAll('circle')
    expect(circles).toHaveLength(2) // head and body
    circles.forEach((circle) => expect(circle).toHaveAttribute('fill', background))
    expect(container.querySelector('text')).toHaveAttribute('fill', color)
    expect(container.querySelectorAll('line')).toHaveLength(5) // neck and two pairs of legs
  })

  it('gallops only while running', () => {
    const { rerender } = render(<HorseFigure lane={1} />)
    const horse = screen.getByRole('img', { name: 'Tor 1' })
    expect(horse.getAttribute('class')).not.toMatch(/running/)

    rerender(<HorseFigure lane={1} running />)
    expect(horse.getAttribute('class')).toMatch(/running/)
  })
})
