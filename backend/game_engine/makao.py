"""Makao for one player against 1-3 bots: the rules engine.

A game is dealt from one 52-card deck; every player gets five cards and the first non-functional
card (5 to 10) starts the pile. The state is plain data (`to_dict` / `from_dict`) so a game fits in
a JSON column, and every shuffle follows from the seed: the same seed gives the same game.

Rules implemented here
- A card may be played on the top card of the pile when it has the same suit or the same rank.
  Several cards of one rank can be played together; the first of them must be allowed.
- 2 and 3: the next player draws 2 or 3 cards. Draw penalties pile up: instead of drawing, the
  player may answer with any other battle card (2, 3, king of hearts, king of spades) and the
  penalty grows. The king of hearts and the king of spades count 5.
- 4: the next player waits one turn. A 4 can be answered with another 4, which passes all the
  waiting on; otherwise the player waits once for every 4 played.
- Jack: demands a rank from 5 to 10 for one round of turns. Players without it draw a card;
  another jack may be played on a demand.
- Ace: demands a suit for the next card played. Another ace may be played on a demand.
- Queen: may be played on any card and any card may be played on a queen, but not on a pending
  penalty, wait or demand.
- A player who cannot (or does not want to) play draws one card and the turn passes. When the
  draw pile runs out, the pile below the top card is shuffled into a new draw pile.
- The player who plays the second to last card must announce Makao; forgetting it costs five cards.
- The first player with no cards left wins.

Simplifications: any card may finish the game (including a functional one), a drawn card is not
played at once and the turn passes, and a pending penalty may be answered with any battle card of
any suit.
"""

import random
from enum import StrEnum

from .cards import Card, Rank, Suit, standard_cards

HAND_SIZE = 5
MIN_PLAYERS = 2
MAX_PLAYERS = 4
MAKAO_PENALTY = 5
LOG_SIZE = 12

START_RANKS = (Rank.FIVE, Rank.SIX, Rank.SEVEN, Rank.EIGHT, Rank.NINE, Rank.TEN)
DEMAND_RANKS = START_RANKS
PLAIN_PENALTY = {Rank.TWO: 2, Rank.THREE: 3}


class Phase(StrEnum):
    PLAYING = 'playing'
    FINISHED = 'finished'


class IllegalMove(ValueError):
    pass


def penalty_of(card):
    """How many cards the next player draws for this card (0 for a card without a penalty)."""
    if card.rank in PLAIN_PENALTY:
        return PLAIN_PENALTY[card.rank]
    if card.rank == Rank.KING and card.suit in (Suit.HEARTS, Suit.SPADES):
        return 5
    return 0


def _codes(cards):
    return [c.code for c in cards]


class MakaoGame:
    def __init__(self, players, seed=0):
        if not MIN_PLAYERS <= len(players) <= MAX_PLAYERS or len(set(players)) != len(players):
            raise ValueError(f'A game has {MIN_PLAYERS} to {MAX_PLAYERS} different players.')
        self.players = list(players)
        self.seed = seed
        self.shuffle_no = 0
        self.turn = 0
        self.penalty = 0
        self.skip = 0
        self.waiting = {p: 0 for p in self.players}
        self.demand = None  # {'kind': 'rank' | 'suit', 'value': '7' | 'S', 'turns_left': int}
        self.winner = None
        self.move_no = 0
        self.log = []
        self.hands = {p: [] for p in self.players}
        self.discard = []
        self.pile = self._shuffled()
        self._deal()

    # --- setup --------------------------------------------------------------------------------

    def _shuffled(self):
        cards = standard_cards()
        random.Random(f'{self.seed}:{self.shuffle_no}').shuffle(cards)
        return cards

    def _deal(self):
        for _ in range(HAND_SIZE):
            for player in self.players:
                self.hands[player].append(self.pile.pop(0))
        start = next(i for i, c in enumerate(self.pile) if c.rank in START_RANKS)
        self.discard.append(self.pile.pop(start))

    # --- reading the state ----------------------------------------------------------------------

    @property
    def phase(self):
        return Phase.FINISHED if self.winner else Phase.PLAYING

    @property
    def current(self):
        return self.players[self.turn]

    @property
    def top(self):
        return self.discard[-1]

    def next_player(self, player):
        return self.players[(self.players.index(player) + 1) % len(self.players)]

    def _card_allowed(self, card):
        if self.penalty:
            return penalty_of(card) > 0
        if self.skip:
            return card.rank == Rank.FOUR
        if self.demand and self.demand['kind'] == 'rank':
            return card.rank.value == self.demand['value'] or card.rank == Rank.JACK
        if self.demand and self.demand['kind'] == 'suit':
            return card.suit.value == self.demand['value'] or card.rank == Rank.ACE
        if card.rank == Rank.QUEEN or self.top.rank == Rank.QUEEN:
            return True
        return card.suit == self.top.suit or card.rank == self.top.rank

    def playable_cards(self, player):
        """The cards of the player that can start a play now (empty unless it is the player's turn)."""
        if self.winner or player != self.current:
            return []
        return [c for c in self.hands[player] if self._card_allowed(c)]

    def available_actions(self, player):
        if self.winner or player != self.current:
            return {'play': [], 'draw': False, 'wait': False}
        return {
            'play': _codes(self.playable_cards(player)),
            'draw': not self.skip,
            'wait': bool(self.skip),
        }

    # --- moves --------------------------------------------------------------------------------

    def play(self, player, cards, demand=None, makao=False):
        """Play one or more cards of the same rank; `demand` is a rank (jack) or a suit (ace)."""
        self._check_turn(player)
        hand = self.hands[player]
        try:
            played = [c if isinstance(c, Card) else Card.from_code(c) for c in cards]
        except ValueError as error:
            raise IllegalMove(str(error)) from error
        if not played or len(set(played)) != len(played):
            raise IllegalMove('Play at least one card, each one once.')
        if any(c not in hand for c in played):
            raise IllegalMove('You do not hold that card.')
        if len({c.rank for c in played}) != 1:
            raise IllegalMove('Cards played together must have the same rank.')
        if self.penalty and not all(penalty_of(c) for c in played):
            raise IllegalMove('Only battle cards can answer a penalty.')
        if not any(self._card_allowed(c) for c in played):
            raise IllegalMove(f'{played[0].code} cannot be played now.')
        # The card that fits the pile goes first; the rest of the same rank follows it.
        played.sort(key=lambda c: not self._card_allowed(c))

        rank = played[0].rank
        finishing = len(hand) == len(played)
        new_demand = None
        if not finishing and rank == Rank.JACK:
            if demand not in [r.value for r in DEMAND_RANKS]:
                raise IllegalMove('A jack needs a demanded rank from 5 to 10.')
            new_demand = {'kind': 'rank', 'value': demand, 'turns_left': len(self.players)}
        if not finishing and rank == Rank.ACE:
            if demand not in [s.value for s in Suit]:
                raise IllegalMove('An ace needs a demanded suit.')
            new_demand = {'kind': 'suit', 'value': demand}

        for card in played:
            hand.remove(card)
            self.discard.append(card)
        self.penalty += sum(penalty_of(c) for c in played)
        if rank == Rank.FOUR:
            self.skip += len(played)
        if new_demand:
            self.demand = new_demand
        elif self.demand and self.demand['kind'] == 'suit':
            # A suit demand is answered by the first card played after the ace.
            self.demand = None
        self._record(player, 'play', cards=_codes(played), demand=demand if new_demand else None)

        if not hand:
            self.winner = player
            self._record(player, 'win')
            return
        if len(hand) == 1 and not makao:
            self._record(player, 'forgot-makao')
            self._take(player, MAKAO_PENALTY)
        elif len(hand) == 1:
            self._record(player, 'makao')
        self._advance()

    def draw(self, player):
        """Draw the pending penalty, or one card when nothing is pending."""
        self._check_turn(player)
        if self.skip:
            raise IllegalMove('You have to wait or answer with a 4.')
        count = self.penalty or 1
        self.penalty = 0
        drawn = self._take(player, count)
        self._record(player, 'draw', count=drawn)
        self._advance()

    def wait(self, player):
        """Skip the turn because of a 4; waiting once for every 4 played."""
        self._check_turn(player)
        if not self.skip:
            raise IllegalMove('There is nothing to wait for.')
        self.waiting[player] = self.skip - 1
        self._record(player, 'wait', turns=self.skip)
        self.skip = 0
        self._advance()

    # --- internals ----------------------------------------------------------------------------

    def _check_turn(self, player):
        if self.winner:
            raise IllegalMove('The game is over.')
        if player != self.current:
            raise IllegalMove('It is not your turn.')

    def _take(self, player, count):
        taken = 0
        for _ in range(count):
            if not self.pile:
                self._reshuffle()
            if not self.pile:
                break
            self.hands[player].append(self.pile.pop(0))
            taken += 1
        return taken

    def _reshuffle(self):
        if len(self.discard) <= 1:
            return
        self.shuffle_no += 1
        below = self.discard[:-1]
        self.discard = self.discard[-1:]
        random.Random(f'{self.seed}:{self.shuffle_no}').shuffle(below)
        self.pile = below

    def _advance(self):
        """Move to the next player; players that still have to wait lose their turns on the way."""
        while True:
            self.move_no += 1
            self._tick_demand()
            self.turn = (self.turn + 1) % len(self.players)
            player = self.current
            if not self.waiting[player]:
                return
            self.waiting[player] -= 1
            self._record(player, 'waits')

    def _tick_demand(self):
        if self.demand and self.demand['kind'] == 'rank':
            self.demand['turns_left'] -= 1
            if self.demand['turns_left'] <= 0:
                self.demand = None

    def _record(self, player, action, **details):
        self.log.append({'player': player, 'action': action, **{k: v for k, v in details.items() if v is not None}})
        del self.log[:-LOG_SIZE]

    # --- views and persistence ------------------------------------------------------------------

    def view_for(self, player):
        """What the player sees: their own hand and only the number of cards of the others."""
        actions = self.available_actions(player)
        return {
            'phase': self.phase.value,
            'players': [{'id': p, 'cards': len(self.hands[p])} for p in self.players],
            'hand': _codes(self.hands[player]),
            'top': self.top.code,
            'pile': len(self.pile),
            'turn': None if self.winner else self.current,
            'penalty': self.penalty,
            'skip': self.skip,
            'demand': dict(self.demand) if self.demand else None,
            'actions': actions,
            'winner': self.winner,
            'log': list(self.log),
        }

    def clone(self, seed=None):
        """An independent copy of the game. A new `seed` makes later reshuffles unpredictable, which
        a search needs: the real seed would reveal the order of the cards after the next reshuffle."""
        game = MakaoGame.__new__(MakaoGame)
        game.players = self.players
        game.seed = self.seed if seed is None else seed
        game.shuffle_no = self.shuffle_no
        game.turn = self.turn
        game.penalty = self.penalty
        game.skip = self.skip
        game.waiting = dict(self.waiting)
        game.demand = dict(self.demand) if self.demand else None
        game.winner = self.winner
        game.move_no = self.move_no
        game.log = list(self.log)
        game.hands = {p: list(h) for p, h in self.hands.items()}
        game.discard = list(self.discard)
        game.pile = list(self.pile)
        return game

    def to_dict(self):
        return {
            'players': self.players,
            'seed': self.seed,
            'shuffle_no': self.shuffle_no,
            'turn': self.turn,
            'penalty': self.penalty,
            'skip': self.skip,
            'waiting': self.waiting,
            'demand': self.demand,
            'winner': self.winner,
            'move_no': self.move_no,
            'log': self.log,
            'hands': {p: _codes(h) for p, h in self.hands.items()},
            'discard': _codes(self.discard),
            'pile': _codes(self.pile),
        }

    @classmethod
    def from_dict(cls, data):
        game = cls.__new__(cls)
        game.players = list(data['players'])
        game.seed = data['seed']
        game.shuffle_no = data['shuffle_no']
        game.turn = data['turn']
        game.penalty = data['penalty']
        game.skip = data['skip']
        game.waiting = dict(data['waiting'])
        game.demand = dict(data['demand']) if data['demand'] else None
        game.winner = data['winner']
        game.move_no = data['move_no']
        game.log = list(data['log'])
        game.hands = {p: [Card.from_code(c) for c in h] for p, h in data['hands'].items()}
        game.discard = [Card.from_code(c) for c in data['discard']]
        game.pile = [Card.from_code(c) for c in data['pile']]
        return game
