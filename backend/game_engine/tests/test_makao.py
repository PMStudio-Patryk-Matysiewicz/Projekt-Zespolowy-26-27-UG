from unittest import TestCase

from game_engine.cards import Card, standard_cards
from game_engine.makao import (
    HAND_SIZE,
    IllegalMove,
    MakaoGame,
    Phase,
    penalty_of,
)


def rig(hands, top, pile=None, players=None):
    """A game with fixed hands, a fixed top card and the rest of the deck as draw pile."""
    players = players or list(hands)
    pile = pile or []
    game = MakaoGame(players, seed=1)
    game.hands = {p: [Card.from_code(c) for c in hands[p]] for p in players}
    game.discard = [Card.from_code(top)]
    used = {c.code for h in game.hands.values() for c in h} | {top}
    rest = [c for c in standard_cards() if c.code not in used]
    game.pile = [Card.from_code(c) for c in pile] + [c for c in rest if c.code not in pile]
    game.turn = 0
    return game


class SetupTests(TestCase):
    def test_deal_gives_five_cards_and_a_plain_start_card(self):
        game = MakaoGame(['a', 'b', 'c'], seed=7)
        self.assertEqual([len(h) for h in game.hands.values()], [HAND_SIZE] * 3)
        self.assertIn(game.top.rank.value, ['5', '6', '7', '8', '9', '10'])
        self.assertEqual(sum(len(h) for h in game.hands.values()) + len(game.pile) + len(game.discard), 52)

    def test_same_seed_same_deal(self):
        self.assertEqual(MakaoGame(['a', 'b'], seed=3).to_dict(), MakaoGame(['a', 'b'], seed=3).to_dict())

    def test_needs_two_to_four_different_players(self):
        for players in (['a'], ['a', 'a'], list('abcde')):
            with self.subTest(players=players), self.assertRaises(ValueError):
                MakaoGame(players)

    def test_state_survives_a_round_trip(self):
        game = rig({'a': ['5H', '9S'], 'b': ['6C', '7D']}, '5S')
        game.play('a', ['5H'], makao=True)
        self.assertEqual(MakaoGame.from_dict(game.to_dict()).to_dict(), game.to_dict())


class MatchingTests(TestCase):
    def test_same_suit_or_same_rank_is_allowed(self):
        game = rig({'a': ['9H', '9C', '6D'], 'b': ['2C', '3C']}, '5H')
        self.assertEqual(sorted(game.playable_cards('a'), key=str), [Card.from_code('9H')])
        game = rig({'a': ['5C', '6D', '9H'], 'b': ['2C', '3C']}, '5H')
        self.assertEqual({c.code for c in game.playable_cards('a')}, {'5C', '9H'})

    def test_wrong_card_is_refused(self):
        game = rig({'a': ['6D', '9C'], 'b': ['2C', '3C']}, '5H')
        with self.assertRaises(IllegalMove):
            game.play('a', ['6D'])

    def test_card_not_in_hand_is_refused(self):
        game = rig({'a': ['5D', '9C'], 'b': ['2C', '3C']}, '5H')
        with self.assertRaises(IllegalMove):
            game.play('a', ['5S'])

    def test_not_your_turn(self):
        game = rig({'a': ['5D', '9C'], 'b': ['5C', '3C']}, '5H')
        with self.assertRaises(IllegalMove):
            game.play('b', ['5C'])
        with self.assertRaises(IllegalMove):
            game.draw('b')

    def test_cards_played_together_need_one_rank(self):
        game = rig({'a': ['5D', '9D', '4C'], 'b': ['2C', '3C']}, '5H')
        with self.assertRaises(IllegalMove):
            game.play('a', ['5D', '9D'])

    def test_several_cards_of_one_rank_in_one_play(self):
        game = rig({'a': ['5D', '5C', '9D'], 'b': ['2C', '3C']}, '5H')
        game.play('a', ['5D', '5C'], makao=True)
        self.assertEqual([c.code for c in game.hands['a']], ['9D'])
        self.assertEqual(game.top.code, '5C')

    def test_the_card_that_fits_goes_first_in_a_stack(self):
        game = rig({'a': ['9D', '9H', '6C'], 'b': ['2C', '3C']}, '5H')
        game.play('a', ['9D', '9H'], makao=True)
        self.assertEqual(game.top.code, '9D')

    def test_playing_passes_the_turn(self):
        game = rig({'a': ['5D', '9C'], 'b': ['5C', '3C']}, '5H')
        game.play('a', ['5D'], makao=True)
        self.assertEqual(game.current, 'b')


class DrawTests(TestCase):
    def test_draw_takes_one_card_and_passes_the_turn(self):
        game = rig({'a': ['9D', '9C'], 'b': ['2C', '3C']}, '5H', pile=['KD'])
        game.draw('a')
        self.assertEqual([c.code for c in game.hands['a']], ['9D', '9C', 'KD'])
        self.assertEqual(game.current, 'b')

    def test_empty_draw_pile_is_filled_from_the_discard_pile(self):
        game = rig({'a': ['9D', '9C'], 'b': ['2C', '3C']}, '5H')
        game.discard = [Card.from_code(c) for c in ['6S', '7S', '8S', '5H']]
        game.pile = []
        game.draw('a')
        self.assertEqual(len(game.hands['a']), 3)
        self.assertEqual(game.top.code, '5H')
        self.assertEqual(len(game.pile), 2)


class BattleCardTests(TestCase):
    def test_penalties_of_each_card(self):
        self.assertEqual([penalty_of(Card.from_code(c)) for c in ['2C', '3D', 'KH', 'KS', 'KD', 'KC', '9H']], [2, 3, 5, 5, 0, 0, 0])

    def test_two_makes_the_next_player_draw_two(self):
        game = rig({'a': ['2H', '9C'], 'b': ['8C', '3S']}, '5H', pile=['4D', '6D'])
        game.play('a', ['2H'], makao=True)
        self.assertEqual(game.penalty, 2)
        game.draw('b')
        self.assertEqual([c.code for c in game.hands['b']], ['8C', '3S', '4D', '6D'])
        self.assertEqual(game.penalty, 0)

    def test_penalties_stack_on_a_battle_card(self):
        game = rig({'a': ['2H', '9C'], 'b': ['3S', '8C'], 'c': ['6S', '7S']}, '5H')
        game.play('a', ['2H'], makao=True)
        game.play('b', ['3S'], makao=True)
        self.assertEqual(game.penalty, 5)
        self.assertEqual(game.current, 'c')

    def test_a_plain_card_cannot_answer_a_penalty(self):
        game = rig({'a': ['2H', '9C'], 'b': ['8H', '3S']}, '5H')
        game.play('a', ['2H'], makao=True)
        self.assertEqual(game.playable_cards('b'), [Card.from_code('3S')])
        with self.assertRaises(IllegalMove):
            game.play('b', ['8H'])

    def test_black_kings_cost_five_and_other_kings_nothing(self):
        game = rig({'a': ['KH', '9C'], 'b': ['3S', '8C']}, '5H')
        game.play('a', ['KH'], makao=True)
        self.assertEqual(game.penalty, 5)
        game = rig({'a': ['KD', '9C'], 'b': ['3S', '8C']}, '5D')
        game.play('a', ['KD'], makao=True)
        self.assertEqual(game.penalty, 0)

    def test_two_battle_cards_of_one_rank_in_one_play(self):
        game = rig({'a': ['2H', '2C', '9C'], 'b': ['3S', '8C']}, '5H')
        game.play('a', ['2H', '2C'], makao=False)
        self.assertEqual(game.penalty, 4)

    def test_a_king_that_is_no_battle_card_cannot_answer(self):
        game = rig({'a': ['2H', '9C'], 'b': ['KD', 'KS']}, '5H')
        game.play('a', ['2H'], makao=True)
        with self.assertRaises(IllegalMove):
            game.play('b', ['KD', 'KS'])


class FourTests(TestCase):
    def test_four_makes_the_next_player_wait(self):
        game = rig({'a': ['4H', '9C'], 'b': ['8C', '3S'], 'c': ['6S', '7S']}, '5H')
        game.play('a', ['4H'], makao=True)
        self.assertEqual(game.skip, 1)
        self.assertEqual(game.available_actions('b'), {'play': [], 'draw': False, 'wait': True})
        with self.assertRaises(IllegalMove):
            game.draw('b')
        game.wait('b')
        self.assertEqual(game.current, 'c')
        self.assertEqual(game.skip, 0)

    def test_a_four_can_be_answered_with_a_four(self):
        game = rig({'a': ['4H', '9C'], 'b': ['4S', '3S'], 'c': ['6S', '7S']}, '5H')
        game.play('a', ['4H'], makao=True)
        game.play('b', ['4S'], makao=True)
        self.assertEqual(game.skip, 2)
        game.wait('c')
        self.assertEqual(game.current, 'a')
        # c waited for the first four now; the second one costs c the next turn as well.
        game.draw('a')
        self.assertEqual(game.current, 'b')
        game.draw('b')
        self.assertEqual(game.current, 'a')

    def test_nothing_to_wait_for(self):
        game = rig({'a': ['9D', '9C'], 'b': ['2C', '3C']}, '5H')
        with self.assertRaises(IllegalMove):
            game.wait('a')


class DemandTests(TestCase):
    def test_jack_demands_a_rank_for_one_round(self):
        game = rig({'a': ['JH', '9C', '9D'], 'b': ['7S', '8C'], 'c': ['7D', 'JC']}, '5H')
        game.play('a', ['JH'], demand='7')
        self.assertEqual(game.demand['kind'], 'rank')
        self.assertEqual([c.code for c in game.playable_cards('b')], ['7S'])
        game.play('b', ['7S'], makao=True)
        self.assertEqual([c.code for c in game.playable_cards('c')], ['7D', 'JC'])
        game.play('c', ['7D'], makao=True)
        self.assertIsNone(game.demand)

    def test_a_player_without_the_demanded_rank_draws(self):
        game = rig({'a': ['JH', '9C'], 'b': ['8S', '8C']}, '5H', pile=['2D'])
        game.play('a', ['JH'], demand='7', makao=True)
        self.assertEqual(game.playable_cards('b'), [])
        game.draw('b')
        self.assertEqual(len(game.hands['b']), 3)

    def test_jack_needs_a_rank_from_five_to_ten(self):
        for demand in (None, 'K', '4', '11', 'S'):
            game = rig({'a': ['JH', '9C'], 'b': ['8S', '8C']}, '5H')
            with self.subTest(demand=demand), self.assertRaises(IllegalMove):
                game.play('a', ['JH'], demand=demand)
            self.assertEqual(len(game.hands['a']), 2)

    def test_ace_demands_a_suit(self):
        game = rig({'a': ['AH', '9C'], 'b': ['8S', '3D']}, '5H')
        game.play('a', ['AH'], demand='S', makao=True)
        self.assertEqual([c.code for c in game.playable_cards('b')], ['8S'])
        game.play('b', ['8S'], makao=True)
        self.assertIsNone(game.demand)

    def test_ace_needs_a_suit(self):
        game = rig({'a': ['AH', '9C'], 'b': ['8S', '3D']}, '5H')
        for demand in (None, 'X', '7'):
            with self.subTest(demand=demand), self.assertRaises(IllegalMove):
                game.play('a', ['AH'], demand=demand)

    def test_an_ace_answers_a_demand(self):
        game = rig({'a': ['AH', '9C'], 'b': ['AD', '3D']}, '5H')
        game.play('a', ['AH'], demand='S', makao=True)
        game.play('b', ['AD'], demand='C', makao=True)
        self.assertEqual(game.demand['value'], 'C')


class QueenTests(TestCase):
    def test_queen_goes_on_anything(self):
        game = rig({'a': ['QD', '9C'], 'b': ['8S', '3D']}, '5H')
        game.play('a', ['QD'], makao=True)
        self.assertEqual(game.top.code, 'QD')

    def test_anything_goes_on_a_queen(self):
        game = rig({'a': ['9H', '9C'], 'b': ['8S', '3D']}, 'QC')
        self.assertEqual(len(game.playable_cards('a')), 2)

    def test_queen_does_not_answer_a_penalty(self):
        game = rig({'a': ['2H', '9C'], 'b': ['QD', '3D']}, '5H')
        game.play('a', ['2H'], makao=True)
        with self.assertRaises(IllegalMove):
            game.play('b', ['QD'])


class MakaoCallTests(TestCase):
    def test_forgetting_makao_costs_five_cards(self):
        game = rig({'a': ['5D', '9C'], 'b': ['8S', '3D']}, '5H')
        game.play('a', ['5D'], makao=False)
        self.assertEqual(len(game.hands['a']), 6)
        self.assertEqual(game.log[-1]['action'], 'forgot-makao')

    def test_calling_makao_costs_nothing(self):
        game = rig({'a': ['5D', '9C'], 'b': ['8S', '3D']}, '5H')
        game.play('a', ['5D'], makao=True)
        self.assertEqual(len(game.hands['a']), 1)

    def test_makao_is_not_needed_with_more_cards_left(self):
        game = rig({'a': ['5D', '9C', '8D'], 'b': ['8S', '3D']}, '5H')
        game.play('a', ['5D'], makao=False)
        self.assertEqual(len(game.hands['a']), 2)


class EndOfGameTests(TestCase):
    def test_playing_the_last_card_wins(self):
        game = rig({'a': ['5D'], 'b': ['8S', '3D']}, '5H')
        game.play('a', ['5D'])
        self.assertEqual(game.winner, 'a')
        self.assertEqual(game.phase, Phase.FINISHED)
        self.assertEqual(game.view_for('a')['turn'], None)

    def test_a_finishing_jack_or_ace_needs_no_demand(self):
        game = rig({'a': ['JH'], 'b': ['8S', '3D']}, '5H')
        game.play('a', ['JH'])
        self.assertEqual(game.winner, 'a')

    def test_no_moves_after_the_end(self):
        game = rig({'a': ['5D'], 'b': ['8S', '3D']}, '5H')
        game.play('a', ['5D'])
        with self.assertRaises(IllegalMove):
            game.draw('b')

    def test_view_hides_the_other_hands(self):
        game = rig({'a': ['5D', '9C'], 'b': ['8S', '3D']}, '5H')
        view = game.view_for('a')
        self.assertEqual(view['hand'], ['5D', '9C'])
        self.assertEqual(view['players'], [{'id': 'a', 'cards': 2}, {'id': 'b', 'cards': 2}])
        self.assertNotIn('8S', str(view))
        self.assertEqual(view['actions']['play'], ['5D'])
        self.assertEqual(game.view_for('b')['actions'], {'play': [], 'draw': False, 'wait': False})


class CloneTests(TestCase):
    def test_a_clone_is_equal_and_independent(self):
        game = MakaoGame(['a', 'b', 'c'], seed=5)
        game.draw('a')
        copy = game.clone()
        self.assertEqual(copy.to_dict(), game.to_dict())
        copy.draw('b')
        copy.hands['c'].clear()
        copy.demand = {'kind': 'suit', 'value': 'S'}
        self.assertEqual(len(game.hands['b']), 5)
        self.assertEqual(len(game.hands['c']), 5)
        self.assertIsNone(game.demand)
        self.assertNotEqual(copy.to_dict(), game.to_dict())

    def test_a_new_seed_changes_only_the_reshuffles(self):
        game = MakaoGame(['a', 'b'], seed=5)
        copy = game.clone(seed=99)
        self.assertEqual(copy.hands, game.hands)
        self.assertEqual(copy.pile, game.pile)
        self.assertEqual((copy.seed, game.seed), (99, 5))
