import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from game_engine.blackjack import Action, BlackjackGame, BlackjackHand
from game_engine.bots import BasicStrategy, BlackjackBot
from game_engine.cards import Card, Shoe
from game_engine.qlearning import (
    DEFAULT_TABLE,
    QLearningTrainer,
    QTablePolicy,
    agreement,
    chart,
    main,
    state_key,
)
from game_engine.qlearning_charts import write_charts

ALL = list(Action)
NO_SPLIT = [Action.HIT, Action.STAND, Action.DOUBLE]


def hand(*codes):
    return BlackjackHand([Card.from_code(c) for c in codes])


class StateKeyTests(unittest.TestCase):
    def test_pairs_hard_and_soft_hands(self):
        self.assertEqual(state_key(hand('8S', '8D'), 10, ALL), 'pair:8:10')
        self.assertEqual(state_key(hand('AS', 'AD'), 11, ALL), 'pair:11:11')
        self.assertEqual(state_key(hand('10S', '6D'), 7, NO_SPLIT), 'hard:16:7:first')
        self.assertEqual(state_key(hand('AS', '7D'), 6, NO_SPLIT), 'soft:18:6:first')
        self.assertEqual(state_key(hand('5S', '4D', '3C'), 2, [Action.HIT, Action.STAND]), 'hard:12:2')

    def test_a_pair_that_cannot_be_split_is_a_hard_or_soft_hand(self):
        self.assertEqual(state_key(hand('8S', '8D'), 10, NO_SPLIT), 'hard:16:10:first')
        self.assertEqual(state_key(hand('AS', 'AD'), 10, NO_SPLIT), 'soft:12:10:first')


class QTablePolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = QTablePolicy({'hard:11:6:first': {'hit': 0.2, 'stand': -0.2, 'double': 0.4}})

    def test_picks_the_legal_action_with_the_highest_value(self):
        self.assertEqual(self.policy.choose_action(['5H', '6S'], '6D', NO_SPLIT), Action.DOUBLE)
        self.assertEqual(self.policy.choose_action(['5H', '6S'], '6D', [Action.HIT, Action.STAND]), Action.HIT)

    def test_unknown_states_fall_back_to_basic_strategy(self):
        self.assertEqual(self.policy.choose_action(['10H', '9S'], '6D', NO_SPLIT), Action.STAND)
        self.assertEqual(QTablePolicy({}, fallback=False).choose_action(['10H', '9S'], '6D', NO_SPLIT), Action.HIT)

    def test_a_hard_bot_plays_from_the_table_and_bets_like_medium(self):
        bot = BlackjackBot('hard', policy=self.policy, min_bet=10, bet_spread=4)
        self.assertEqual(bot.choose_action(['5H', '6S'], '6D', NO_SPLIT), Action.DOUBLE)
        bot.counter.running_count = 12
        self.assertEqual(bot.choose_bet(view={'shoe': {'remaining': 156}}, chips=100), 40)

    def test_a_hard_bot_loads_the_trained_table_by_default(self):
        self.assertIs(BlackjackBot('hard').policy, QTablePolicy.default())


class TrainedTableTests(unittest.TestCase):
    """The table in the repo, trained with `python -m game_engine.qlearning train`."""

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(DEFAULT_TABLE.read_text(encoding='utf-8'))
        cls.policy = QTablePolicy(cls.data['q'])

    def test_agrees_with_basic_strategy_on_most_of_the_chart(self):
        self.assertGreaterEqual(agreement(self.data['q']), 0.85)

    def test_clear_decisions(self):
        for dealer in ('2D', '6D', '10D', 'AD'):
            with self.subTest(dealer=dealer):
                self.assertEqual(self.policy.choose_action(['10H', '9S'], dealer, NO_SPLIT), Action.STAND)
                self.assertEqual(self.policy.choose_action(['3H', '2S'], dealer, NO_SPLIT), Action.HIT)
                self.assertEqual(self.policy.choose_action(['AH', 'AS'], dealer, ALL), Action.SPLIT)
                self.assertEqual(self.policy.choose_action(['KH', 'QS'], dealer, ALL), Action.STAND)
        self.assertEqual(self.policy.choose_action(['6H', '5S'], '6D', NO_SPLIT), Action.DOUBLE)
        self.assertEqual(self.policy.choose_action(['10H', '6S'], '10D', NO_SPLIT), Action.HIT)

    def test_the_learning_curve_ends_close_to_basic_strategy(self):
        curve = self.data['curve']
        self.assertLess(curve[0]['return'], -0.2)
        self.assertGreater(curve[-1]['return'], self.data['baseline_return'] - 0.02)
        self.assertGreater(curve[-1]['agreement'], curve[1]['agreement'])


class TrainerTests(unittest.TestCase):
    def test_a_split_is_worth_both_new_hands(self):
        trainer = QLearningTrainer(epsilon_start=0, epsilon_end=0)
        cards = ['8S', '10H', '8D', '7C', '10S', '10D'] + ['2C'] * 40
        trainer.game = BlackjackGame(['1'], shoe=Shoe.from_cards(cards))
        trainer.q['pair:8:10'] = {'split': 0.5}
        trainer.q['hard:18:10:first'] = {'stand': 0.5}

        trainer.play_round(epsilon=0)

        self.assertEqual([h.result.value for h in trainer.game.hands['1']], ['win', 'win'])
        self.assertEqual(trainer.q['pair:8:10']['split'], 1.0)
        self.assertEqual(trainer.q['hard:18:10:first']['stand'], 1.0)
        self.assertEqual(trainer.visits['hard:18:10:first']['stand'], 2)

    def test_training_learns_values_and_a_learning_curve(self):
        trainer = QLearningTrainer(seed=3)
        trainer.train(20_000, checkpoints=4, eval_rounds=500)

        self.assertEqual([p['episodes'] for p in trainer.curve], [0, 5000, 10000, 15000, 20000])
        self.assertEqual(trainer.curve[0]['agreement'], 0)
        self.assertGreater(trainer.curve[-1]['agreement'], 0.5)
        self.assertLess(trainer.q['hard:20:10']['hit'], trainer.q['hard:20:10']['stand'])

    def test_the_command_saves_the_table_and_draws_the_charts(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'q.json'
            with contextlib.redirect_stdout(io.StringIO()):
                main(['train', '--episodes', '2000', '--checkpoints', '2', '--eval-rounds', '200', '--out', str(out)])
            data = json.loads(out.read_text(encoding='utf-8'))
            self.assertEqual(data['episodes'], 2000)
            self.assertEqual(len(data['curve']), 3)
            self.assertIn('baseline_return', data)

            paths = write_charts(data, Path(tmp) / 'img')
            self.assertEqual([p.name for p in paths], ['qlearning-strategy.svg', 'qlearning-curve.svg'])
            self.assertTrue(all(p.read_text(encoding='utf-8').startswith('<svg') for p in paths))


class ChartTests(unittest.TestCase):
    def test_every_cell_has_a_basic_strategy_action(self):
        cells = list(chart({}))
        self.assertEqual(len(cells), (16 + 8 + 10) * 10)
        self.assertTrue(all(learned is None and basic in Action for *_, learned, basic in cells))
        self.assertEqual(agreement({}), 0)

    def test_basic_strategy_cells_match_the_chart_cards(self):
        cells = {(s, r, d): basic for s, r, d, _, basic in chart({})}
        self.assertEqual(cells['hard', 16, 10], BasicStrategy.choose_action(['10H', '6S'], 10, NO_SPLIT))
        self.assertEqual(cells['soft', 18, 3], Action.DOUBLE)
        self.assertEqual(cells['pair', 11, 11], Action.SPLIT)


if __name__ == '__main__':
    unittest.main()
