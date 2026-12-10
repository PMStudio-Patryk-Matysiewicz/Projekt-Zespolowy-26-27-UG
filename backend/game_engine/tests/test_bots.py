import unittest

from game_engine.blackjack import (
    Action,
    BasicStrategy,
    BlackjackBot,
    HiLoCounter,
)
from game_engine.cards import Card


class BasicStrategyTests(unittest.TestCase):
    def test_hard_total_decisions(self):
        strategy = BasicStrategy()
        self.assertEqual(strategy.choose_action(['10H', '6S'], '7D'), Action.HIT)
        self.assertEqual(strategy.choose_action(['10H', '6S'], '6D'), Action.STAND)
        self.assertEqual(strategy.choose_action(['5H', '4S'], '6D', [Action.HIT, Action.DOUBLE]), Action.DOUBLE)
        self.assertEqual(strategy.choose_action(['10H', 'AH'], '6D'), Action.STAND)

    def test_soft_total_decisions(self):
        strategy = BasicStrategy()
        self.assertEqual(strategy.choose_action(['AS', '6D'], '3C'), Action.DOUBLE)
        self.assertEqual(strategy.choose_action(['AS', '6D'], '9C'), Action.HIT)
        self.assertEqual(strategy.choose_action(['AS', '7D'], '8C'), Action.STAND)

    def test_pair_decisions(self):
        strategy = BasicStrategy()
        self.assertEqual(strategy.choose_action(['8H', '8C'], '10D'), Action.SPLIT)
        self.assertEqual(strategy.choose_action(['10H', '10C'], '6D'), Action.STAND)
        self.assertEqual(strategy.choose_action(['5H', '5C'], '6D'), Action.DOUBLE)


class HiLoCounterTests(unittest.TestCase):
    def test_running_and_true_count(self):
        counter = HiLoCounter()
        for code in ('2C', '3D', '9H'):
            counter.observe(code)
        self.assertEqual(counter.running_count, 2)
        self.assertEqual(counter.true_count(2), 1)

        counter.on_card_revealed(Card.from_code('KC'))
        counter.on_card_revealed(Card.from_code('AS'))
        self.assertEqual(counter.running_count, 0)

    def test_shuffle_resets_count(self):
        counter = HiLoCounter(running_count=5)
        counter.on_shuffle()
        self.assertEqual(counter.running_count, 0)


class BlackjackBotTests(unittest.TestCase):
    def test_easy_bot_uses_flat_bet(self):
        bot = BlackjackBot('easy', min_bet=25)
        self.assertEqual(bot.choose_bet(chips=100), 25)

    def test_medium_bot_increases_bet_with_positive_true_count(self):
        bot = BlackjackBot('medium', min_bet=10, bet_spread=4)
        bot.counter.running_count = 12
        view = {'shoe': {'remaining': 156}}
        self.assertEqual(bot.choose_bet(view=view, chips=100), 40)

    def test_medium_bet_is_capped_by_available_chips(self):
        bot = BlackjackBot('medium', min_bet=10, bet_spread=4)
        bot.counter.running_count = 12
        self.assertEqual(bot.choose_bet(view={'shoe': {'remaining': 52}}, chips=15), 15)


if __name__ == '__main__':
    unittest.main()
