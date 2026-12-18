"""Q-learning for the HARD blackjack bots.

The agent plays single-seat rounds of `BlackjackGame` (same rules and 6-deck shoe as the tables)
and learns Q(state, action) for HIT / STAND / DOUBLE / SPLIT, where the state is the hand
(hard total, soft total or pair), the dealer's upcard and whether the hand still has two cards.
The reward is the hand's result in units of the initial bet. Training is offline:

    python -m game_engine.qlearning train
    python -m game_engine.qlearning charts --out-dir ../docs/presentation/img

The trained table is `game_engine/data/q_table.json`; the server only reads it (`QTablePolicy`).
"""

import argparse
import json
import random
from collections import defaultdict
from functools import cache
from pathlib import Path

from .blackjack import Action, BlackjackGame, BlackjackHand, Phase, card_points
from .bots import BasicStrategy
from .cards import Card, Rank, Shoe

DEFAULT_TABLE = Path(__file__).parent / 'data' / 'q_table.json'
BET = 2
DEALER_UPCARDS = range(2, 12)
HARD_ROWS = range(5, 21)
SOFT_ROWS = range(13, 21)
PAIR_ROWS = range(2, 12)


def point(card):
    return 11 if card.rank == Rank.ACE else card_points(card)


def state_key(hand, dealer, legal):
    """`pair:8:10`, `hard:16:10:first`, `soft:18:6` – dealer is the upcard value, ace = 11."""
    if Action.SPLIT in legal:
        return f'pair:{point(hand.cards[0])}:{dealer}'
    kind = 'soft' if hand.is_soft else 'hard'
    first = ':first' if len(hand) == 2 else ''
    return f'{kind}:{hand.total}:{dealer}{first}'


def best_action(values, legal):
    known = [a for a in legal if a.value in values]
    return max(known, key=lambda a: values[a.value]) if known else None


class QTablePolicy:
    """Picks the legal action with the highest learned Q value.

    States the table does not know fall back to basic strategy; with `fallback=False` the first legal
    action (hit) is taken instead, like an agent that has not learned the state yet.
    """

    def __init__(self, q, fallback=True):
        self.q = q
        self.fallback = fallback

    @classmethod
    def load(cls, path=DEFAULT_TABLE):
        with open(path, encoding='utf-8') as f:
            return cls(json.load(f)['q'])

    @staticmethod
    @cache
    def default():
        return QTablePolicy.load()

    def choose_action(self, hand, dealer_upcard, legal_actions=None):
        cards = BasicStrategy._cards(hand)
        dealer = BasicStrategy._upcard_value(dealer_upcard)
        legal = [Action(a) for a in (legal_actions or Action)]
        values = self.q.get(state_key(BlackjackHand(cards), dealer, legal), {})
        action = best_action(values, legal)
        if action is None:
            action = BasicStrategy.choose_action(cards, dealer, legal) if self.fallback else legal[0]
        return action

    action = choose_action


class QLearningTrainer:
    """Tabular Q-learning, epsilon-greedy with epsilon falling linearly, step size 1 / visits ** alpha_power.

    Every update is one step: Q(s, a) moves towards the best Q of the hand's next state, or towards
    the hand's result when the hand is over. A split is valued as the sum of both new hands.
    """

    def __init__(self, seed=0, epsilon_start=1.0, epsilon_end=0.05, alpha_power=0.8):
        self.seed = seed
        self.epsilon_start = epsilon_start
        self.epsilon_end = epsilon_end
        self.alpha_power = alpha_power
        self.rng = random.Random(seed)
        self.game = BlackjackGame(['1'], shoe=Shoe(seed=f'train:{seed}'))
        self.q = defaultdict(dict)
        self.visits = defaultdict(dict)
        self.episodes = 0
        self.curve = []

    def _best_value(self, state, legal):
        values = self.q[state]
        return max(values.get(a.value, 0.0) for a in legal)

    def _update(self, state, action, target):
        visits = self.visits[state][action.value] = self.visits[state].get(action.value, 0) + 1
        old = self.q[state].get(action.value, 0.0)
        self.q[state][action.value] = old + (target - old) / visits ** self.alpha_power

    def _choose(self, state, legal, epsilon):
        if self.rng.random() < epsilon:
            return self.rng.choice(legal)
        values = self.q[state]
        return max(legal, key=lambda a: values.get(a.value, 0.0))

    def play_round(self, epsilon):
        game = self.game
        game.start_round({'1': BET})
        dealer = point(game.dealer.cards[0])
        pending, split_values, split_state = {}, {}, None
        while game.phase == Phase.PLAYER_TURNS:
            index = game.turn[1]
            hand = game.hands['1'][index]
            legal = game.available_actions('1')
            state = state_key(hand, dealer, legal)
            if index in pending:
                self._update(*pending.pop(index), self._best_value(state, legal))
            elif split_state and index not in split_values:
                split_values[index] = self._best_value(state, legal)
            action = self._choose(state, legal, epsilon)
            if action == Action.SPLIT:
                split_state = state
            else:
                pending[index] = (state, action)
            getattr(game, action.value)('1')

        for index, hand in enumerate(game.hands['1']):
            result = (hand.payout - hand.bet) / BET
            if index in pending:
                self._update(*pending[index], result)
            if split_state:
                split_values.setdefault(index, result)
        if split_state:
            self._update(split_state, Action.SPLIT, sum(split_values.values()))

    def train(self, episodes, checkpoints=25, eval_rounds=50_000, log=None):
        """Play `episodes` rounds; the learning curve gets a point before training and at every checkpoint."""
        target = self.episodes + episodes
        step = max(episodes // checkpoints, 1)
        if not self.curve:
            self.curve.append(self.checkpoint(eval_rounds))
        while self.episodes < target:
            for _ in range(min(step, target - self.episodes)):
                progress = self.episodes / target
                self.play_round(self.epsilon_start + (self.epsilon_end - self.epsilon_start) * progress)
                self.episodes += 1
            self.curve.append(self.checkpoint(eval_rounds))
            if log:
                log(self.curve[-1])
        return self.policy()

    def policy(self, fallback=True):
        return QTablePolicy({s: dict(v) for s, v in self.q.items()}, fallback)

    def checkpoint(self, eval_rounds):
        return {
            'episodes': self.episodes,
            'return': round(evaluate(self.policy(fallback=False), eval_rounds), 4),
            'agreement': round(agreement(self.q), 4),
        }

    def to_dict(self, baseline_return=None):
        return {
            'rules': '6 decks, dealer stands on soft 17, blackjack 3:2, one split, double after split',
            'episodes': self.episodes,
            'params': {
                'seed': self.seed,
                'epsilon': [self.epsilon_start, self.epsilon_end],
                'alpha': f'1 / visits ** {self.alpha_power}',
                'gamma': 1.0,
            },
            'baseline_return': baseline_return,
            'curve': self.curve,
            'q': {s: {a: round(v, 4) for a, v in sorted(values.items())} for s, values in sorted(self.q.items())},
            'visits': {s: dict(sorted(v.items())) for s, v in sorted(self.visits.items())},
        }


def evaluate(policy, rounds, seed='eval'):
    """Mean result per round, in initial bets, of `policy` on a fixed shoe (the same cards for every call)."""
    game = BlackjackGame(['1'], shoe=Shoe(seed=seed))
    total = 0
    for _ in range(rounds):
        game.start_round({'1': BET})
        while game.phase == Phase.PLAYER_TURNS:
            hand = game.hands['1'][game.turn[1]]
            action = policy.choose_action(hand, game.dealer.cards[0], game.available_actions('1'))
            getattr(game, Action(action).value)('1')
        total += sum(h.payout - h.bet for h in game.hands['1'])
    return total / BET / rounds if rounds else 0.0


def _card(value):
    return Card.from_code(('A' if value == 11 else str(value)) + 'S')


def chart(q):
    """Learned and basic-strategy actions for every cell of the hard, soft and pair charts.

    Yields (section, row, dealer, learned action or None, basic strategy action).
    """
    for section, rows in (('hard', HARD_ROWS), ('soft', SOFT_ROWS), ('pair', PAIR_ROWS)):
        for row in rows:
            if section == 'hard':
                cards = [2, row - 2] if row <= 11 else [10, row - 10]
            elif section == 'soft':
                cards = [11, row - 11]
            else:
                cards = [row, row]
            legal = list(Action) if section == 'pair' else [Action.HIT, Action.STAND, Action.DOUBLE]
            for dealer in DEALER_UPCARDS:
                if section == 'pair':
                    key = f'pair:{row}:{dealer}'
                else:
                    key = f'{section}:{row}:{dealer}:first'
                    key = key if key in q else key.removesuffix(':first')
                learned = best_action(q.get(key, {}), list(Action))
                basic = BasicStrategy.choose_action([_card(c) for c in cards], dealer, legal)
                yield section, row, dealer, learned, basic


def agreement(q):
    cells = list(chart(q))
    return sum(learned == basic for *_, learned, basic in cells) / len(cells)


def _train(args):
    trainer = QLearningTrainer(seed=args.seed)
    print(f'Training {args.episodes} rounds, checkpoints of {args.eval_rounds} rounds on a fixed shoe')

    def log(p):
        print(f"{p['episodes']:>9}  return {p['return']:+.4f}  agreement {p['agreement']:.1%}", flush=True)

    trainer.train(args.episodes, args.checkpoints, args.eval_rounds, log)
    baseline = round(evaluate(BasicStrategy, args.eval_rounds), 4)
    print(f'Basic strategy on the same shoe: {baseline:+.4f}')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(trainer.to_dict(baseline), separators=(',', ':')) + '\n', encoding='utf-8')
    print(f'Saved {args.out}')


def _charts(args):
    from .qlearning_charts import write_charts

    data = json.loads(args.table.read_text(encoding='utf-8'))
    for path in write_charts(data, args.out_dir):
        print(f'Saved {path}')


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m game_engine.qlearning')
    commands = parser.add_subparsers(required=True)
    train = commands.add_parser('train', help='train the Q table offline and save it as JSON')
    train.add_argument('--episodes', type=int, default=10_000_000)
    train.add_argument('--seed', type=int, default=0)
    train.add_argument('--checkpoints', type=int, default=25)
    train.add_argument('--eval-rounds', type=int, default=50_000)
    train.add_argument('--out', type=Path, default=DEFAULT_TABLE)
    train.set_defaults(run=_train)
    charts = commands.add_parser('charts', help='draw the strategy heatmap and the learning curve as SVG')
    charts.add_argument('--table', type=Path, default=DEFAULT_TABLE)
    charts.add_argument('--out-dir', type=Path, default=Path('../docs/presentation/img'))
    charts.set_defaults(run=_charts)
    args = parser.parse_args(argv)
    args.run(args)


if __name__ == '__main__':
    main()
