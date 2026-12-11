import { fireEvent, screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { blackjackServer, BOT_CHIPS, makeBots, makeTable } from '../test/blackjackApi'
import { renderRoute } from '../test/renderRoute'

// SCRUM-99: bots at the blackjack table — choosing them on the setup page (09)
// and their seats, cards, bets and results on the table (10–12).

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

// A table with three MEDIUM bots around the player at seat 3: Ada (1), Olek (2), Ewa (4).
function tableWithBots() {
  const bots = makeBots(3, 3, 'medium')
  return makeTable({ seats: ['1', '2', '3', '4'], bot_difficulty: 'medium', bots })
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
    expect(screen.getByRole('radio', { name: /HARD/ })).toBeDisabled()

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
    expect(JSON.parse(String(init!.body))).toEqual({ seat: 5, bot_count: 1, bot_difficulty: 'easy' })
    expect(within(seat('Miejsce 1: Bot Ada')).getByText('Bot Ada · 2 000')).toBeInTheDocument()
    expect(BOT_CHIPS).toBe(2000)
  })
})

describe('blackjack bots: at the table (screens 10–12)', () => {
  it('shows the bots, their chips and the stakes they chose before the player bets', async () => {
    blackjackServer(tableWithBots())
    await openTable()

    expect(screen.getByText('3 boty: MEDIUM')).toBeInTheDocument()
    expect(screen.getByText('Postaw zakład — boty już postawiły', { selector: '[role="status"]' })).toBeInTheDocument()

    const ada = seat('Miejsce 1: Bot Ada')
    expect(within(ada).getByText('Bot Ada · 2 000')).toBeInTheDocument()
    expect(within(ada).getByText('Stawka 30')).toBeInTheDocument()
    // A MEDIUM bot raising its stake on a good count.
    expect(within(ada).getByText('Stawka ×3')).toBeInTheDocument()
    expect(within(seat('Miejsce 2: Bot Olek')).getByText('Stawka 10')).toBeInTheDocument()
    expect(within(seat('Miejsce 2: Bot Olek')).queryByText(/Stawka ×/)).not.toBeInTheDocument()
    expect(within(seat('Miejsce 3: Ty')).getByText('Ty · 12 450')).toBeInTheDocument()
    expect(screen.getAllByText('Wolne miejsce')).toHaveLength(1)
  })

  it('shows the bots’ cards during the player’s move: those before have played, those after wait', async () => {
    blackjackServer(tableWithBots())
    await openTable()
    await dealRound()

    const ada = screen.getByRole('group', { name: 'Bot Ada' })
    expect(within(ada).getByLabelText('Suma: 19')).toBeInTheDocument()
    expect(within(ada).getByText('stoi')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Bot Olek' })).getByText('stoi')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Bot Ewa' })).getByText('czeka')).toBeInTheDocument()
    expect(within(seat('Miejsce 1: Bot Ada')).getByText('Bot Ada · 1 970')).toBeInTheDocument()

    // The panel lists everyone in playing order.
    expect(panelLines()).toEqual([
      'Krupier: pokazuje 9',
      'Bot Ada: stoi',
      'Bot Olek: stoi',
      'Ty: Twój ruch',
      'Bot Ewa: czeka',
    ])
  })

  it('settles the bots with the player: results on the felt and in the panel, chips updated', async () => {
    blackjackServer(tableWithBots())
    await openTable()
    await dealRound()

    fireEvent.click(screen.getByRole('button', { name: 'Stój' }))
    await screen.findByRole('heading', { name: 'Wyniki rundy' })

    expect(within(screen.getByRole('group', { name: 'Bot Ada' })).getByText('Wygrana +30')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Bot Olek' })).getByText('Przegrana')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'Bot Ewa' })).getByText('Remis')).toBeInTheDocument()
    expect(within(seat('Miejsce 1: Bot Ada')).getByText('Bot Ada · 2 030')).toBeInTheDocument()
    expect(within(seat('Miejsce 4: Bot Ewa')).getByText('Bot Ewa · 2 000')).toBeInTheDocument()

    expect(panelLines()).toEqual([
      'Krupier: 17',
      'Bot Ada: +30',
      'Bot Olek: -10',
      'Ty: -150',
      'Bot Ewa: Remis',
    ])
  })

  it('shows a free seat where a bot without chips has left', async () => {
    const [ada, , ewa] = makeBots(3, 3, 'medium')
    blackjackServer(makeTable({ seats: ['1', '3', '4'], bot_difficulty: 'medium', bots: [ada, ewa] }))
    await openTable()

    expect(screen.getByText('2 boty: MEDIUM')).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Miejsca przy stole' })).getAllByText('Wolne miejsce')).toHaveLength(2)
    expect(screen.queryByText(/Bot Olek/)).not.toBeInTheDocument()
  })

  it('still works at a table without bots', async () => {
    blackjackServer(makeTable())
    await openTable()

    expect(screen.queryByText(/boty:|bot:/)).not.toBeInTheDocument()
    expect(screen.getAllByText('Wolne miejsce')).toHaveLength(4)
    expect(screen.getByText('Postaw zakład, aby rozdać karty', { selector: '[role="status"]' })).toBeInTheDocument()
  })
})
