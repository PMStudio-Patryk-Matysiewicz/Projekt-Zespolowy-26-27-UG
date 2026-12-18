"""HARD Makao bot: information set Monte Carlo tree search (ISMCTS).

In Makao a player sees only their own hand, the discard pile and how many cards the others hold,
so the game state is partly hidden and plain tree search does not apply. This bot uses
single-observer ISMCTS (Cowling, Powley and Whitehouse, 2012):

1. Every iteration starts from a determinization: the cards the bot cannot see (the other hands and
   the draw pile) are shuffled and dealt again, keeping the number of cards in every hand. The bot
   never reads the real hands, so it plays with the information a person has.
2. The iteration walks one shared tree of moves through that world. A node stands for a sequence of
   moves, not for a hidden state, so the statistics add up over all the worlds that were tried. Moves
   are chosen with UCB1 where the "number of times the parent was visited" is replaced by the number
   of times the move was available, because a move is only legal in some of the worlds.
3. One new node is added per iteration, the game is played on with a quick random policy and the
   result goes back up the tree, to every node from the point of view of the player who moved there.

The bot plays the most visited move of the root. The search is seeded from the game seed and the
move number, so a replayed game gives the same bot moves.
"""

import math
import random

from .cards import Card, Rank, Suit, standard_cards
from .makao import DEMAND_RANKS, penalty_of

HARD = 'hard'

ITERATIONS = 250  # tree walks per move
ROLLOUT_PLIES = 36  # a rollout is cut after this many moves and scored by the cards left in hands
EXPLORATION = 0.7  # the constant of UCB1
ROLLOUT_PLAY_CHANCE = 0.92  # the rollout policy draws now and then even when it could play


def _apply(game, move):
    if move['action'] == 'draw':
        game.draw(game.current)
    elif move['action'] == 'wait':
        game.wait(game.current)
    else:
        game.play(game.current, move['cards'], demand=move['demand'], makao=True)


def legal_moves(game, player):
    """Every move the player can make, as bot moves with a hashable `key`.

    A card may be played alone or together with the other cards of its rank; a jack comes once for
    every rank it can demand and an ace once for every suit. Saying Makao is free, so the bot always does.
    """
    actions = game.available_actions(player)
    if actions['wait']:
        return [{'action': 'wait', 'key': ('wait',)}]
    moves = []
    hand = game.hands[player]
    for code in actions['play']:
        card = Card.from_code(code)
        stack = [card] + [
            c for c in hand if c != card and c.rank == card.rank and (not game.penalty or penalty_of(c))
        ]
        for cards in ([card], stack) if len(stack) > 1 else ([card],):
            for demand in _demands(card, len(cards) == len(hand)):
                moves.append(
                    {
                        'action': 'play',
                        'cards': [c.code for c in cards],
                        'demand': demand,
                        'makao': True,
                        'key': ('play', tuple(sorted(c.code for c in cards)), demand),
                    }
                )
    if actions['draw']:
        moves.append({'action': 'draw', 'key': ('draw',)})
    return _unique(moves)


def _demands(card, finishing):
    if finishing:
        return (None,)
    if card.rank == Rank.JACK:
        return tuple(r.value for r in DEMAND_RANKS)
    if card.rank == Rank.ACE:
        return tuple(s.value for s in Suit)
    return (None,)


def _unique(moves):
    seen = {}
    for move in moves:
        seen.setdefault(move['key'], move)
    return list(seen.values())


def determinize(game, me, rng):
    """A game that fits what `me` can see: same hand, same pile, same hand sizes, other cards dealt again."""
    known = set(game.hands[me]) | set(game.discard)
    unknown = [c for c in standard_cards() if c not in known]
    rng.shuffle(unknown)
    world = game.clone(seed=rng.getrandbits(32))
    position = 0
    for player in game.players:
        if player == me:
            continue
        size = len(game.hands[player])
        world.hands[player] = unknown[position : position + size]
        position += size
    world.pile = unknown[position:]
    return world


def _rollout_move(world, rng):
    """A quick random policy for the rest of the game: mostly plays, sometimes the whole stack."""
    player = world.current
    playable = world.playable_cards(player)
    if world.skip:
        if not playable or rng.random() > ROLLOUT_PLAY_CHANCE:
            return 'wait', None, None
    elif not playable or rng.random() > ROLLOUT_PLAY_CHANCE:
        return 'draw', None, None
    card = rng.choice(playable)
    cards = [card]
    if rng.random() < 0.5:
        cards = [card] + [
            c for c in world.hands[player] if c != card and c.rank == card.rank and (not world.penalty or penalty_of(c))
        ]
    demand = None
    if len(cards) < len(world.hands[player]):
        if card.rank == Rank.JACK:
            demand = rng.choice(DEMAND_RANKS).value
        elif card.rank == Rank.ACE:
            demand = rng.choice(list(Suit)).value
    return 'play', cards, demand


def _rollout(world, rng):
    """Play on at random and return the value of the end for every player (they add up to 1)."""
    for _ in range(ROLLOUT_PLIES):
        if world.winner:
            break
        action, cards, demand = _rollout_move(world, rng)
        player = world.current
        if action == 'play':
            world.play(player, cards, demand=demand, makao=True)
        elif action == 'wait':
            world.wait(player)
        else:
            world.draw(player)
    if world.winner:
        return {p: 1.0 if p == world.winner else 0.0 for p in world.players}
    # Not finished: the fewer cards in hand, the better.
    weights = {p: 1 / (1 + len(world.hands[p])) for p in world.players}
    total = sum(weights.values())
    return {p: w / total for p, w in weights.items()}


class _Node:
    __slots__ = ('mover', 'children', 'visits', 'wins', 'avail')

    def __init__(self, mover):
        self.mover = mover  # who made the move that leads here
        self.children = {}
        self.visits = 0
        self.wins = 0.0
        self.avail = 1  # in how many walks the move to this node was legal

    def ucb(self):
        return self.wins / self.visits + EXPLORATION * math.sqrt(math.log(self.avail) / self.visits)


class IsmctsMakaoBot:
    """HARD: information set Monte Carlo tree search over the moves a player can see."""

    difficulty = HARD

    def __init__(self, iterations=ITERATIONS):
        self.iterations = iterations

    def choose(self, game, player):
        moves = legal_moves(game, player)
        if len(moves) == 1:
            return _strip(moves[0])
        rng = random.Random(f'{game.seed}:{game.move_no}:{player}:hard')
        root = _Node(None)
        for _ in range(self.iterations):
            self._walk(root, determinize(game, player, rng), rng)
        best = max(moves, key=lambda m: root.children[m['key']].visits if m['key'] in root.children else -1)
        return _strip(best)

    def _walk(self, root, world, rng):
        path = [root]
        node = root
        while not world.winner:
            mover = world.current
            moves = {m['key']: m for m in legal_moves(world, mover)}
            for key in moves:
                if key in node.children:
                    node.children[key].avail += 1
            untried = [k for k in moves if k not in node.children]
            if untried:
                key = rng.choice(untried)
                node.children[key] = _Node(mover)
                _apply(world, moves[key])
                node = node.children[key]
                path.append(node)
                break
            key = max(moves, key=lambda k: node.children[k].ucb())
            _apply(world, moves[key])
            node = node.children[key]
            path.append(node)
        rewards = _rollout(world, rng)
        for visited in path:
            visited.visits += 1
            if visited.mover is not None:
                visited.wins += rewards[visited.mover]


def _strip(move):
    return {k: v for k, v in move.items() if k != 'key'}
