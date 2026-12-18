"""Makao bots. A bot looks at the game and returns one move for the player whose turn it is.

A move is a dict: {'action': 'play', 'cards': [codes], 'demand': value or None, 'makao': bool},
{'action': 'draw'} or {'action': 'wait'}. The random choices use an RNG seeded from the game seed and
the move number, so a replayed game gives the same bot moves.
"""

import random
from collections import Counter

from .cards import Card, Rank, Suit
from .makao import DEMAND_RANKS, penalty_of
from .makao_ismcts import HARD, IsmctsMakaoBot

EASY = 'easy'
MEDIUM = 'medium'
DIFFICULTIES = (EASY, MEDIUM, HARD)

EASY_FORGETS_MAKAO = 0.3
EASY_PLAY_CHANCE = 0.85


def _rng(game, player):
    return random.Random(f'{game.seed}:{game.move_no}:{player}')


def _random_demand(game, rng, card):
    if card.rank == Rank.JACK:
        return rng.choice(DEMAND_RANKS).value
    return rng.choice(list(Suit)).value


class RandomMakaoBot:
    """EASY: plays a random legal card most of the time and sometimes forgets to say Makao."""

    difficulty = EASY

    def choose(self, game, player):
        rng = _rng(game, player)
        actions = game.available_actions(player)
        playable = [Card.from_code(c) for c in actions['play']]
        if not playable or rng.random() > EASY_PLAY_CHANCE:
            return {'action': 'wait' if actions['wait'] else 'draw'}
        card = rng.choice(playable)
        hand = game.hands[player]
        same_rank = [c for c in hand if c.rank == card.rank and (not game.penalty or penalty_of(c))]
        cards = [card] if len(same_rank) == 1 or rng.random() < 0.5 else same_rank
        demand = _random_demand(game, rng, card) if card.rank in (Rank.JACK, Rank.ACE) else None
        remaining = len(hand) - len(cards)
        makao = remaining != 1 or rng.random() > EASY_FORGETS_MAKAO
        return {'action': 'play', 'cards': [c.code for c in cards], 'demand': demand, 'makao': makao}


class HeuristicMakaoBot:
    """MEDIUM: always plays when it can, keeps battle cards for answers and demands what it holds."""

    difficulty = MEDIUM

    def choose(self, game, player):
        rng = _rng(game, player)
        actions = game.available_actions(player)
        playable = [Card.from_code(c) for c in actions['play']]
        if not playable:
            return {'action': 'wait' if actions['wait'] else 'draw'}
        hand = game.hands[player]
        under_pressure = bool(game.penalty)
        best = max(playable, key=lambda c: (self._score(game, hand, c, under_pressure), rng.random()))
        cards = [c for c in hand if c.rank == best.rank] if self._can_stack(game, best) else [best]
        remaining = [c for c in hand if c not in cards]
        demand = self._demand(remaining, best, rng) if best.rank in (Rank.JACK, Rank.ACE) else None
        return {'action': 'play', 'cards': [c.code for c in cards], 'demand': demand, 'makao': True}

    @staticmethod
    def _can_stack(game, card):
        """Playing several cards of one rank gets rid of them faster; do it unless it hands out a gift."""
        return card.rank not in (Rank.JACK, Rank.ACE, Rank.QUEEN) and not game.penalty

    @staticmethod
    def _score(game, hand, card, under_pressure):
        score = 0.0
        same_rank = sum(1 for c in hand if c.rank == card.rank)
        score += same_rank
        suits = Counter(c.suit for c in hand)
        score += 0.2 * suits[card.suit]
        if under_pressure:
            score += 5 + penalty_of(card)
        elif penalty_of(card) or card.rank == Rank.FOUR:
            # Attacking the next player is good, but only when the hand is not nearly empty and safe.
            score += 3 if len(hand) > 2 else 1
        if card.rank in (Rank.JACK, Rank.ACE):
            score += 1 if len(hand) > 3 else -1
        if card.rank == Rank.QUEEN:
            score -= 2
        if len(hand) == 1:
            score += 100
        return score

    @staticmethod
    def _demand(remaining, card, rng):
        if card.rank == Rank.JACK:
            ranks = Counter(c.rank.value for c in remaining if c.rank in DEMAND_RANKS)
            if ranks:
                return ranks.most_common(1)[0][0]
            return rng.choice(DEMAND_RANKS).value
        suits = Counter(c.suit.value for c in remaining)
        if suits:
            return suits.most_common(1)[0][0]
        return rng.choice(list(Suit)).value


BOTS = {EASY: RandomMakaoBot, MEDIUM: HeuristicMakaoBot, HARD: IsmctsMakaoBot}


def make_bot(difficulty):
    try:
        return BOTS[difficulty]()
    except KeyError:
        raise ValueError(f'Unknown Makao bot difficulty: {difficulty!r}.') from None


def apply_move(game, player, move):
    """Run a bot move on the game."""
    if move['action'] == 'draw':
        game.draw(player)
    elif move['action'] == 'wait':
        game.wait(player)
    else:
        game.play(player, move['cards'], demand=move.get('demand'), makao=move.get('makao', False))
