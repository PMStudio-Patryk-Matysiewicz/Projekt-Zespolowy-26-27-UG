from django.test import TestCase

from blackjack.services import (
    InvalidMove,
    NoOpenTable,
    get_table,
    open_table,
    place_bet,
    play_action,
    table_view,
)
from blackjack.tests.test_services import balance, make_player, stack_shoe
from game_engine.blackjack import BlackjackGame
from games.models import GameMove, GameRound
from wallet.models import Transaction
from wallet.services import STARTING_POOL, InsufficientFunds, debit

# Deal order: player, dealer up card, player, dealer hole card; then the cards for moves and the dealer.
# Cards after the list are padding ('2C'), so a dealer who has to draw gets a 2.
STAND_ON_20 = ['KH', '7S', 'QC', '9D']   # player 20, dealer 16 -> draws 2C -> 18
HIT_TO_21 = ['9H', 'KS', '7C', '6D', '5H']                    # player 16 + 5 = 21, dealer 16 -> 18
HIT_TO_BUST = ['9H', 'KS', '7C', '6D', 'KD']                  # player 16 + 10 = 26
PUSH_ON_18 = ['9H', 'KS', '9C', '8D']                         # player 18, dealer 18
DOUBLE_ON_11 = ['6H', 'KS', '5C', '6D', '9H']                 # player 11 + 9 = 20, dealer 16 -> 18
PAIR_OF_EIGHTS = ['8H', 'KS', '8C', '6D', 'KH', 'QD']         # split: 8+K and 8+Q = 18 each, dealer 16 -> 18


def table_at(user, cards, bet=100):
    session = open_table(user, 3)
    stack_shoe(session, cards)
    place_bet(user, bet)
    return session


class PlayActionTests(TestCase):
    def setUp(self):
        self.user = make_player()

    def test_hit_to_21_finishes_the_hand_and_the_player_wins(self):
        table_at(self.user, HIT_TO_21)

        game_round = play_action(self.user, 'hit', 0)

        game_round.refresh_from_db()
        self.assertEqual((game_round.result, game_round.stake, game_round.payout), ('win', 100, 200))
        self.assertEqual(balance(self.user), STARTING_POOL + 100)
        self.assertEqual(table_view(get_table(self.user))['phase'], 'settled')

    def test_bust_loses_the_stake_and_credits_nothing(self):
        table_at(self.user, HIT_TO_BUST)

        game_round = play_action(self.user, 'hit', 0)

        game_round.refresh_from_db()
        self.assertEqual((game_round.result, game_round.payout), ('loss', 0))
        self.assertEqual(balance(self.user), STARTING_POOL - 100)
        self.assertFalse(Transaction.objects.filter(type__in=['win', 'refund']).exists())

    def test_stand_on_20_beats_the_dealer_and_pays_double(self):
        table_at(self.user, STAND_ON_20)

        game_round = play_action(self.user, 'stand', 0)

        game_round.refresh_from_db()
        self.assertEqual((game_round.result, game_round.payout), ('win', 200))
        self.assertEqual(balance(self.user), STARTING_POOL + 100)

    def test_a_push_returns_the_stake_as_a_refund(self):
        table_at(self.user, PUSH_ON_18)

        game_round = play_action(self.user, 'stand', 0)

        game_round.refresh_from_db()
        self.assertEqual((game_round.result, game_round.payout), ('push', 100))
        self.assertEqual(balance(self.user), STARTING_POOL)
        self.assertEqual(Transaction.objects.filter(game_round=game_round, type='refund').count(), 1)

    def test_a_losing_stand_pays_nothing(self):
        table_at(self.user, ['9H', 'KS', '7C', '6D'])

        game_round = play_action(self.user, 'stand', 0)

        game_round.refresh_from_db()
        self.assertEqual((game_round.result, game_round.payout), ('loss', 0))
        self.assertEqual(balance(self.user), STARTING_POOL - 100)

    def test_double_takes_a_second_stake_and_pays_on_both(self):
        table_at(self.user, DOUBLE_ON_11)

        game_round = play_action(self.user, 'double', 0)

        game_round.refresh_from_db()
        self.assertEqual((game_round.result, game_round.stake, game_round.payout), ('win', 200, 400))
        self.assertEqual(balance(self.user), STARTING_POOL + 200)
        bets = Transaction.objects.filter(game_round=game_round, type='bet').order_by('id')
        self.assertEqual([t.amount for t in bets], [-100, -100])
        view = table_view(get_table(self.user))
        self.assertTrue(view['hands']['3'][0]['doubled'])
        self.assertEqual(view['hands']['3'][0]['bet'], 200)

    def test_split_plays_two_hands_and_settles_them_together(self):
        table_at(self.user, PAIR_OF_EIGHTS)
        self.assertIn('split', table_view(get_table(self.user))['actions'])

        play_action(self.user, 'split', 0)
        view = table_view(get_table(self.user))
        self.assertEqual(len(view['hands']['3']), 2)
        self.assertEqual(view['turn'], {'seat': '3', 'hand': 0})

        play_action(self.user, 'stand', 0)
        self.assertEqual(table_view(get_table(self.user))['turn'], {'seat': '3', 'hand': 1})
        game_round = play_action(self.user, 'stand', 1)

        game_round.refresh_from_db()
        self.assertEqual((game_round.result, game_round.stake, game_round.payout), ('push', 200, 200))
        self.assertEqual(balance(self.user), STARTING_POOL)

    def test_moves_are_recorded_in_order_with_the_extra_stake(self):
        table_at(self.user, DOUBLE_ON_11)

        game_round = play_action(self.user, 'double', 0)

        moves = list(game_round.moves.values_list('seq', 'action', 'payload'))
        self.assertEqual(moves, [(1, 'bet', {'amount': 100}), (2, 'double', {'amount': 100})])

    def test_the_hand_must_have_the_turn(self):
        table_at(self.user, HIT_TO_21)

        with self.assertRaises(InvalidMove):
            play_action(self.user, 'hit', 1)

    def test_an_action_that_is_not_listed_is_rejected(self):
        table_at(self.user, ['9H', 'KS', '7C', '6D'])  # 9 and 7 are not a pair

        with self.assertRaises(InvalidMove):
            play_action(self.user, 'split', 0)

    def test_double_is_not_allowed_after_a_hit(self):
        table_at(self.user, ['3H', 'KS', '4C', '6D', '2D'])
        play_action(self.user, 'hit', 0)

        with self.assertRaises(InvalidMove):
            play_action(self.user, 'double', 0)

    def test_an_unknown_action_is_rejected(self):
        table_at(self.user, HIT_TO_21)

        with self.assertRaises(InvalidMove):
            play_action(self.user, 'surrender', 0)

    def test_no_action_before_the_first_bet(self):
        open_table(self.user, 3)

        with self.assertRaises(InvalidMove):
            play_action(self.user, 'hit', 0)

    def test_no_action_after_the_round_is_settled(self):
        table_at(self.user, STAND_ON_20)
        play_action(self.user, 'stand', 0)

        with self.assertRaises(InvalidMove):
            play_action(self.user, 'hit', 0)

    def test_no_table_means_no_action(self):
        with self.assertRaises(NoOpenTable):
            play_action(self.user, 'hit', 0)

    def test_double_without_enough_chips_changes_nothing(self):
        debit(self.user.wallet, Transaction.Type.BET, STARTING_POOL - 150, 'test')
        session = table_at(self.user, DOUBLE_ON_11)
        state_before = get_table(self.user).state
        transactions_before = Transaction.objects.count()

        with self.assertRaises(InsufficientFunds):
            play_action(self.user, 'double', 0)

        session.refresh_from_db()
        self.assertEqual(session.state, state_before)
        self.assertEqual(Transaction.objects.count(), transactions_before)
        self.assertEqual(balance(self.user), 50)
        self.assertEqual(GameMove.objects.count(), 1)  # only the bet

    def test_the_round_settles_only_once(self):
        table_at(self.user, STAND_ON_20)
        game_round = GameRound.objects.get()
        play_action(self.user, 'stand', 0)

        with self.assertRaises(InvalidMove):
            play_action(self.user, 'stand', 0)

        self.assertEqual(Transaction.objects.filter(game_round=game_round, type='win').count(), 1)
        self.assertEqual(balance(self.user), STARTING_POOL + 100)

    def test_a_new_round_can_follow_a_settled_one(self):
        session = table_at(self.user, STAND_ON_20)
        play_action(self.user, 'stand', 0)
        stack_shoe(session, ['9H', 'KS', '7C', '6D'])

        place_bet(self.user, 50)

        game = BlackjackGame.from_dict(get_table(self.user).state)
        self.assertEqual((game.phase, game.round_no), ('player_turns', 2))
