from unittest import TestCase

from game_engine.makao import MakaoGame
from game_engine.makao_bots import (
    DIFFICULTIES,
    HeuristicMakaoBot,
    IsmctsMakaoBot,
    RandomMakaoBot,
    apply_move,
    make_bot,
)

from .test_makao import rig


class BotFactoryTests(TestCase):
    def test_difficulties_map_to_bots(self):
        self.assertEqual(DIFFICULTIES, ('easy', 'medium', 'hard'))
        self.assertIsInstance(make_bot('easy'), RandomMakaoBot)
        self.assertIsInstance(make_bot('medium'), HeuristicMakaoBot)
        self.assertIsInstance(make_bot('hard'), IsmctsMakaoBot)

    def test_unknown_difficulty(self):
        with self.assertRaises(ValueError):
            make_bot('impossible')


class BotMoveTests(TestCase):
    def test_bots_draw_when_they_have_nothing_to_play(self):
        game = rig({'a': ['9D', '9C'], 'b': ['2C', '3C']}, '5H')
        for difficulty in DIFFICULTIES:
            with self.subTest(difficulty=difficulty):
                self.assertEqual(make_bot(difficulty).choose(game, 'a'), {'action': 'draw'})

    def test_bots_wait_out_a_four(self):
        game = rig({'a': ['4H', '9C'], 'b': ['8D', '3C']}, '5H')
        game.play('a', ['4H'], makao=True)
        for difficulty in DIFFICULTIES:
            with self.subTest(difficulty=difficulty):
                self.assertEqual(make_bot(difficulty).choose(game, 'b'), {'action': 'wait'})

    def test_medium_answers_a_penalty_with_a_battle_card(self):
        game = rig({'a': ['2H', '9C'], 'b': ['3S', '8S', '7S']}, '5H')
        game.play('a', ['2H'], makao=True)
        move = make_bot('medium').choose(game, 'b')
        self.assertEqual((move['action'], move['cards']), ('play', ['3S']))

    def test_medium_demands_the_rank_it_holds(self):
        game = rig({'a': ['JH', '8C', '8D', '8S', '9C'], 'b': ['3S', '4C']}, '5H')
        move = make_bot('medium').choose(game, 'a')
        self.assertEqual(move['cards'], ['JH'])
        self.assertEqual(move['demand'], '8')

    def test_medium_never_forgets_makao(self):
        game = rig({'a': ['5D', '9C'], 'b': ['8S', '3D']}, '5H')
        self.assertTrue(make_bot('medium').choose(game, 'a')['makao'])

    def test_the_same_game_gives_the_same_move(self):
        game = rig({'a': ['5D', '5S', '9C', 'JD'], 'b': ['8S', '3D']}, '5H')
        for difficulty in DIFFICULTIES:
            with self.subTest(difficulty=difficulty):
                self.assertEqual(make_bot(difficulty).choose(game, 'a'), make_bot(difficulty).choose(game, 'a'))


class FullGameTests(TestCase):
    def play_out(self, seed, difficulties):
        players = ['p0', 'p1', 'p2', 'p3'][: len(difficulties)]
        game = MakaoGame(players, seed=seed)
        bots = {p: make_bot(d) for p, d in zip(players, difficulties, strict=True)}
        for _ in range(3000):
            if game.winner:
                break
            player = game.current
            apply_move(game, player, bots[player].choose(game, player))
            cards = sum(len(h) for h in game.hands.values()) + len(game.pile) + len(game.discard)
            self.assertEqual(cards, 52)
        return game

    def test_bot_games_always_finish_and_keep_all_52_cards(self):
        for seed in range(150):
            difficulties = [['easy', 'medium'], ['medium', 'easy', 'medium'], ['easy'] * 4][seed % 3]
            with self.subTest(seed=seed):
                self.assertIsNotNone(self.play_out(seed, difficulties).winner)

    def test_medium_beats_easy_most_of_the_time(self):
        wins = sum(self.play_out(seed, ['easy', 'medium']).winner == 'p1' for seed in range(120))
        self.assertGreater(wins, 70)
