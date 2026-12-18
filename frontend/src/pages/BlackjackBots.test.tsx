import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { blackjackServer, BOT_CHIPS, hand, makeBots, makeTable } from '../test/blackjackApi'
import { renderRoute } from '../test/renderRoute'

// SCRUM-99: bots at the blackjack table — choosing them on the setup page (09)
// and their seats, cards, bets and results on the table (10–12). Contract: docs/api/blackjack.yaml.

const plain = (text: string | null) => (text ?? '').replace(/\s+/g, ' ').trim()

async function openSetup() {
  const result = renderRoute('/gry/blackjack')
  await screen.findByRole('group', { name: 'Wybierz miejsce przy stole' }, { timeout: 3000 })
  return result
}

async function openTable() {
  renderRoute('/gry/blackjack/stol')
  await screen.findByRole('heading', { level: 1, name: 'Blackjack' }, { timeout: 3000 })
}

// A table with three MEDIUM bots around the player at seat 3: Bot 1 (seat 1), Bot 2 (2), Bot 3 (4).
function tableWithBots() {
  return makeTable({ seats: ['1', '2', '3', '4'], bot_difficulty: 'medium', bots: makeBots(3, 3) })
}

const seat = (name: string) => screen.getByRole('listitem', { name })
const panel = () => screen.getByRole('complementary', { name: /Przebieg rundy|Wyniki rundy/ })
// Each line of the round panel as "who: status".
const panelLines = () =>
  within(panel())
    .getAllByRole('listitem')
    .map((line) => `${plain(line.children[0].textContent)}: ${plain(line.children[1].textContent)}`)

async function dealRound() {
  fireEvent.click(screen.getByRole('button', { name: 'Dołóż 100' }))
  fireEvent.click(screen.getByRole('button', { name: 'Dołóż 25' }))
  fireEvent.click(screen.getByRole('button', { name: 'Dołóż 25' }))
  fireEvent.click(screen.getByRole('button', { name: 'Rozdaj karty' }))
  await screen.findByText('Twój ruch', { selector: '[role="status"]' })
}

describe('blackjack bots: setting up the table (screen 09)', () => {
  it('starts with 3 MEDIUM bots on the free seats around the player', async () => {
    blackjackServer(null)
    await openSetup()

    expect(within(screen.getByRole('radiogroup', { name: 'Liczba botów' })).getAllByRole('radio')).toHaveLength(4)
    expect(screen.getByRole('radio', { name: '3' })).toBeChecked()
    expect(screen.getByRole('radio', { name: /MEDIUM/ })).toBeChecked()
    expect(screen.getByRole('radio', { name: /EASY/ })).not.toBeChecked()
    expect(screen.getByRole('radio', { name: /HARD/ })).not.toBeChecked()

    // Seat 3 is the player's; the bots take 1, 2 and 4; seat 5 stays free.
    expect(screen.getByRole('radio', { name: 'Miejsce 3, Ty' })).toBeChecked()
    for (const botSeat of [1, 2, 4]) expect(screen.getByRole('radio', { name: `Miejsce ${botSeat}, bot` })).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'Miejsce 5' })).toBeInTheDocument()
    expect(screen.getByText('Ty (miejsce 3) + 3 boty MEDIUM')).toBeInTheDocument()
  })

  it('moves the bots when the player takes their seat', async () => {
    blackjackServer(null)
    await openSetup()

    fireEvent.click(screen.getByRole('radio', { name: 'Miejsce 1, bot' }))

    expect(screen.getByRole('radio', { name: 'Miejsce 1, Ty' })).toBeChecked()
    for (const botSeat of [2, 3, 4]) expect(screen.getByRole('radio', { name: `Miejsce ${botSeat}, bot` })).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'Miejsce 5' })).toBeInTheDocument()
  })

  it('opens a table with the chosen number of bots and level', async () => {
    const api = blackjackServer(null)
    await openSetup()

    fireEvent.click(screen.getByRole('radio', { name: '1' }))
    fireEvent.click(screen.getByRole('radio', { name: /EASY/ }))
    fireEvent.click(screen.getByRole('radio', { name: 'Miejsce 5' }))
    expect(screen.getByText('Ty (miejsce 5) + 1 bot EASY')).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'Miejsce 1, bot' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Usiądź przy stole' }))

    expect(await screen.findByText('1 bot: EASY')).toBeInTheDocument()
    const [, init] = api.callsTo('/api/blackjack/table').find(([, init]) => init?.method === 'POST')!
    expect(JSON.parse(String(init!.body))).toEqual({ seat: 5, bot_count: 1, difficulty: 'easy' })
    expect(within(seat('Miejsce 1: Bot 1')).getByText('Bot 1 · 1 000')).toBeInTheDocument()
    expect(BOT_CHIPS).toBe(1000)
  })

  it('opens a table with HARD bots', async () => {
    const api = blackjackServer(null)
    await openSetup()

    fireEvent.click(screen.getByRole('radio', { name: /HARD/ }))
    expect(screen.getByText('Ty (miejsce 3) + 3 boty HARD')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Usiądź przy stole' }))

    expect(await screen.findByText('3 boty: HARD')).toBeInTheDocument()
    const [, init] = api.callsTo('/api/blackjack/table').find(([, init]) => init?.method === 'POST')!
    expect(JSON.parse(String(init!.body))).toEqual({ seat: 3, bot_count: 3, difficulty: 'hard' })
  })
})

describe('blackjack bots: at the table (screens 10–12)', () => {
  it('shows the bots and their chips before the player bets', async () => {
    blackjackServer(tableWithBots())
    await openTable()

    expect(screen.getByText('3 boty: MEDIUM')).toBeInTheDocument()
    expect(screen.getByText('Postaw zakład — boty zagrają razem z Tobą', { selector: '[role="status"]' })).toBeInTheDocument()

    expect(within(seat('Miejsce 1: Bot 1')).getByText('Bot 1 · 1 000')).toBeInTheDocument()
    expect(within(seat('Miejsce 2: Bot 2')).getByText('Bot 2 · 1 000')).toBeInTheDocument()
    expect(within(seat('Miejsce 4: Bot 3')).getByText('Bot 3 · 1 000')).toBeInTheDocument()
    expect(within(seat('Miejsce 3: Ty')).getByText('Ty · 12 450')).toBeInTheDocument()
    expect(screen.getAllByText('Wolne miejsce')).toHaveLength(1)
  })

  it('shows the bots’ cards and stakes during the player’s move: those before have played, those after wait', async () => {
    blackjackServer(tableWithBots())
    await openTable()
    await dealRound()

    const first = screen.getByRole('group', { name: 'Bot 1' })
    expect(within(first).getByLabelText('Suma: 19')).toBeInTheDocument()
    expect(within(first).getByText('stoi')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Bot 2' })).getByText('stoi')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Bot 3' })).getByText('czeka')).toBeInTheDocument()
    // The stake is taken from the bot's chips; a MEDIUM bot raising it on a good count is marked.
    expect(within(seat('Miejsce 1: Bot 1')).getByText('Bot 1 · 970')).toBeInTheDocument()
    expect(within(seat('Miejsce 1: Bot 1')).getByText('Stawka ×3')).toBeInTheDocument()
    expect(within(seat('Miejsce 2: Bot 2')).queryByText(/Stawka ×/)).not.toBeInTheDocument()

    // The panel lists everyone in playing order.
    expect(panelLines()).toEqual([
      'Krupier: pokazuje 9',
      'Bot 1: stoi',
      'Bot 2: stoi',
      'Ty: Twój ruch',
      'Bot 3: czeka',
    ])
  })

  it('settles the bots with the player: results on the felt and in the panel, chips updated', async () => {
    blackjackServer(tableWithBots())
    await openTable()
    await dealRound()

    fireEvent.click(screen.getByRole('button', { name: 'Stój' }))
    await screen.findByRole('heading', { name: 'Wyniki rundy' })

    expect(within(screen.getByRole('group', { name: 'Bot 1' })).getByText('Wygrana +30')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Bot 2' })).getByText('Przegrana')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Bot 3' })).getByText('Remis')).toBeInTheDocument()
    expect(within(seat('Miejsce 1: Bot 1')).getByText('Bot 1 · 1 030')).toBeInTheDocument()
    expect(within(seat('Miejsce 4: Bot 3')).getByText('Bot 3 · 1 000')).toBeInTheDocument()

    expect(panelLines()).toEqual([
      'Krupier: 17',
      'Bot 1: +30',
      'Bot 2: -10',
      'Ty: -150',
      'Bot 3: Remis',
    ])
  })

  it('shows the last hand of a bot that ran out of chips', async () => {
    // Seat 2 lost its last chips in this round: it is gone from `bots` and `seats`, its hand stays.
    const settled = makeTable({
      phase: 'settled',
      round_no: 4,
      seats: ['1', '3'],
      bot_difficulty: 'easy',
      bots: { '1': { chips: 980 } },
      dealer: { cards: ['9C', '8D'], total: 17 },
      hands: {
        '1': [hand(['10C', '9D'], 19, 10, { result: 'win', payout: 20 })],
        '2': [hand(['8S', '8C'], 16, 10, { result: 'loss', payout: 0 })],
        '3': [hand(['10H', '6S'], 16, 100, { result: 'loss', payout: 0 })],
      },
    })
    blackjackServer(settled)
    await openTable()

    expect(screen.getByText('1 bot: EASY')).toBeInTheDocument()
    expect(within(seat('Miejsce 2: Bot 2')).getByText('Bot 2 · odszedł')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Bot 2' })).getByText('Przegrana')).toBeInTheDocument()
  })

  it('shows a free seat where a bot has left before the next round', async () => {
    blackjackServer(makeTable({ seats: ['1', '3'], bot_difficulty: 'easy', bots: { '1': { chips: 980 } } }))
    await openTable()

    expect(screen.getByText('1 bot: EASY')).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Miejsca przy stole' })).getAllByText('Wolne miejsce')).toHaveLength(3)
    expect(screen.queryByText(/Bot 2/)).not.toBeInTheDocument()
  })

  it('still works at a table without bots', async () => {
    blackjackServer(makeTable())
    await openTable()

    expect(screen.queryByText(/boty:|bot:/)).not.toBeInTheDocument()
    expect(screen.getAllByText('Wolne miejsce')).toHaveLength(4)
    expect(screen.getByText('Postaw zakład, aby rozdać karty', { selector: '[role="status"]' })).toBeInTheDocument()
  })
})
