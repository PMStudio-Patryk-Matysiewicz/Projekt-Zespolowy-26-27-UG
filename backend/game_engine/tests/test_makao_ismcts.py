import random
from unittest import TestCase

from game_engine.cards import standard_cards
from game_engine.makao import MakaoGame
from game_engine.makao_bots import apply_move, make_bot
from game_engine.makao_ismcts import HARD, IsmctsMakaoBot, determinize, legal_moves

from .test_makao import rig


def keys(moves):
    return {m['key'] for m in moves}


class LegalMovesTests(TestCase):
    def test_a_plain_card_comes_alone_and_with_its_rank(self):
        game = rig({'a': ['5D', '5S', '9C'], 'b': ['8S', '3D']}, '5H')
        self.assertEqual(
            keys(legal_moves(game, 'a')),
            {('play', ('5D',), None), ('play', ('5S',), None), ('play', ('5D', '5S'), None), ('draw',)},
        )

    def test_a_jack_comes_once_for_every_rank_it_can_demand(self):
        game = rig({'a': ['JH', '9C'], 'b': ['8S', '3D']}, '5H')
        jacks = [m for m in legal_moves(game, 'a') if m['action'] == 'play']
        self.assertEqual(sorted(m['demand'] for m in jacks), ['10', '5', '6', '7', '8', '9'])

    def test_an_ace_comes_once_for_every_suit(self):
        game = rig({'a': ['AH', '9C'], 'b': ['8S', '3D']}, '5H')
        aces = [m for m in legal_moves(game, 'a') if m['action'] == 'play']
        self.assertEqual(sorted(m['demand'] for m in aces), ['C', 'D', 'H', 'S'])

    def test_the_last_card_needs_no_demand(self):
        game = rig({'a': ['JH'], 'b': ['8S', '3D']}, '5H')
        self.assertEqual(keys(legal_moves(game, 'a')), {('play', ('JH',), None), ('draw',)})

    def test_under_a_penalty_only_battle_cards_play_and_stack(self):
        game = rig({'a': ['2H', '2S', '3C', '9C'], 'b': ['8S', '3D']}, '5H')
        game.penalty = 2
        play = {k for k in keys(legal_moves(game, 'a')) if k[0] == 'play'}
        self.assertEqual(play, {('play', ('2H',), None), ('play', ('2S',), None), ('play', ('3C',), None), ('play', ('2H', '2S'), None)})

    def test_a_four_can_only_be_waited_out_or_answered(self):
        game = rig({'a': ['4H', '9C'], 'b': ['8D', '3C']}, '5H')
        game.play('a', ['4H'], makao=True)
        self.assertEqual(keys(legal_moves(game, 'b')), {('wait',)})

    def test_every_move_is_accepted_by_the_engine(self):
        for seed in range(30):
            game = MakaoGame(['a', 'b', 'c'], seed=seed)
            for _ in range(20):
                if game.winner:
                    break
                player = game.current
                for move in legal_moves(game, player):
                    copy = game.clone()
                    apply_move(copy, player, move)
                apply_move(game, player, make_bot('medium').choose(game, player))


class DeterminizeTests(TestCase):
    def test_the_world_fits_what_the_bot_can_see(self):
        game = MakaoGame(['a', 'b', 'c'], seed=4)
        world = determinize(game, 'a', random.Random(1))
        self.assertEqual(world.hands['a'], game.hands['a'])
        self.assertEqual(world.discard, game.discard)
        for player in game.players:
            self.assertEqual(len(world.hands[player]), len(game.hands[player]))
        self.assertEqual(len(world.pile), len(game.pile))
        everything = [c for h in world.hands.values() for c in h] + world.pile + world.discard
        self.assertCountEqual(everything, standard_cards())

    def test_the_hidden_cards_are_dealt_again_and_the_game_is_untouched(self):
        game = MakaoGame(['a', 'b'], seed=4)
        before = game.to_dict()
        worlds = [determinize(game, 'a', random.Random(i)) for i in range(5)]
        self.assertEqual(game.to_dict(), before)
        self.assertTrue(any(w.hands['b'] != game.hands['b'] for w in worlds))
        self.assertTrue(all(w.seed != game.seed for w in worlds))


class IsmctsBotTests(TestCase):
    def test_it_takes_the_win_when_it_can(self):
        game = rig({'a': ['5S', '5D'], 'b': ['8S', '3D', '9C']}, '5H')
        move = IsmctsMakaoBot(iterations=80).choose(game, 'a')
        self.assertEqual((move['action'], sorted(move['cards'])), ('play', ['5D', '5S']))

    def test_it_answers_a_penalty_with_a_battle_card_instead_of_drawing_everything(self):
        game = rig({'a': ['3S', '9C', '8D', '7D'], 'b': ['KH', '8S', '3D']}, '5H', players=['b', 'a'])
        game.play('b', ['KH'], makao=True)
        move = IsmctsMakaoBot(iterations=120).choose(game, 'a')
        self.assertEqual(move['action'], 'play')
        self.assertEqual(move['cards'], ['3S'])

    def test_it_does_not_look_at_the_hands_of_the_others(self):
        hands = {'a': ['5D', '9H', 'JC', '4S'], 'b': ['8S', '3D', '7C', 'QH']}
        one = rig(hands, '5H', pile=['2C'])
        other = rig({**hands, 'b': ['8S', '3D', '7C', '2C']}, '5H', pile=['QH'])
        bot = IsmctsMakaoBot(iterations=60)
        self.assertEqual(bot.choose(one, 'a'), bot.choose(other, 'a'))

    def test_the_same_game_gives_the_same_move(self):
        game = MakaoGame(['a', 'b', 'c'], seed=9)
        bot = IsmctsMakaoBot(iterations=40)
        self.assertEqual(bot.choose(game, game.current), bot.choose(game.clone(), game.current))

    def test_it_never_forgets_makao(self):
        game = rig({'a': ['5D', '9C'], 'b': ['8S', '3D']}, '5H')
        move = IsmctsMakaoBot(iterations=30).choose(game, 'a')
        self.assertTrue(move['makao'])

    def test_a_single_legal_move_needs_no_search(self):
        game = rig({'a': ['9D', '9C'], 'b': ['2C', '3C']}, '5H')
        self.assertEqual(IsmctsMakaoBot(iterations=1).choose(game, 'a'), {'action': 'draw'})

    def test_difficulty_name(self):
        self.assertEqual(IsmctsMakaoBot().difficulty, HARD)


class HardGameTests(TestCase):
    def play_out(self, seed, difficulties, iterations=40):
        players = ['p0', 'p1', 'p2', 'p3'][: len(difficulties)]
        game = MakaoGame(players, seed=seed)
        bots = {p: IsmctsMakaoBot(iterations=iterations) if d == 'hard' else make_bot(d) for p, d in zip(players, difficulties, strict=True)}
        for _ in range(3000):
            if game.winner:
                break
            player = game.current
            apply_move(game, player, bots[player].choose(game, player))
            cards = sum(len(h) for h in game.hands.values()) + len(game.pile) + len(game.discard)
            self.assertEqual(cards, 52)
        return game

    def test_games_with_hard_bots_finish_and_keep_all_52_cards(self):
        for seed in range(12):
            difficulties = [['hard', 'medium'], ['easy', 'hard', 'hard'], ['hard', 'medium', 'easy', 'hard']][seed % 3]
            with self.subTest(seed=seed):
                self.assertIsNotNone(self.play_out(seed, difficulties).winner)

    def test_hard_beats_easy_most_of_the_time(self):
        wins = 0
        for seed in range(24):
            order = ['easy', 'hard'] if seed % 2 else ['hard', 'easy']
            game = self.play_out(seed, order, iterations=100)
            wins += order[int(game.winner[1])] == 'hard'
        self.assertGreaterEqual(wins, 17)

