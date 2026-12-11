from django.test import TestCase

from accounts.models import User
from blackjack.services import (
    MAX_BET,
    MIN_BET,
    InvalidBet,
    InvalidSeat,
    NoOpenTable,
    RoundInProgress,
    TableAlreadyOpen,
    get_table,
    leave_table,
    open_table,
    place_bet,
    table_view,
)
from game_engine.blackjack import BlackjackGame
from game_engine.cards import Shoe
from games.models import GameMove, GameRound, GameSession
from wallet.models import Transaction, Wallet
from wallet.services import STARTING_POOL, InsufficientFunds, debit, open_wallet

PASSWORD = 'Zaq12wsx!'

# Deal order: player, dealer up card, player, dealer hole card.
PLAYER_16_VS_DEALER_16 = ['9H', 'KS', '7C', '6D']
PLAYER_BLACKJACK = ['AS', '9D', 'KH', '7C']
DEALER_BLACKJACK = ['9H', 'AS', '7C', 'KD']
BOTH_BLACKJACK = ['AH', 'AS', 'KC', 'KD']

TABLE_KEYS = {
    'id', 'seat', 'min_bet', 'max_bet', 'balance', 'phase', 'round_no',
    'seats', 'turn', 'actions', 'dealer', 'hands', 'shoe', 'bots', 'bot_difficulty',
}


def make_player(username='gracz'):
    user = User.objects.create_user(username, f'{username}@example.com', PASSWORD)
    open_wallet(user)
    return user


def stack_shoe(session, cards):
    """Replace the shoe of a table with fixed cards, so the next deal is known."""
    session.refresh_from_db()
    game = BlackjackGame.from_dict(session.state)
    game.shoe = Shoe.from_cards(cards + ['2C'] * 100)
    session.state = {**session.state, **game.to_dict()}
    session.save(update_fields=['state'])


def balance(user):
    return Wallet.objects.get(user=user).balance


class OpenTableTests(TestCase):
    def setUp(self):
        self.user = make_player()

    def test_opens_an_active_blackjack_session_at_the_chosen_seat(self):
        session = open_table(self.user, 4)

        self.assertEqual(session.game_type, GameSession.GameType.BLACKJACK)
        self.assertEqual(session.status, GameSession.Status.ACTIVE)
        self.assertEqual(session.player_seat, 4)
        game = BlackjackGame.from_dict(session.state)
        self.assertEqual((game.phase, game.round_no, game.seats), ('betting', 0, ['4']))
        self.assertEqual(game.shoe.remaining, 6 * 52)

    def test_every_seat_from_1_to_5_can_be_chosen(self):
        for seat in range(1, 6):
            with self.subTest(seat=seat):
                user = make_player(f'gracz{seat}')
                self.assertEqual(open_table(user, seat).player_seat, seat)

    def test_seat_outside_1_to_5_is_rejected(self):
        for seat in (0, 6, -1):
            with self.subTest(seat=seat), self.assertRaises(InvalidSeat):
                open_table(self.user, seat)

        self.assertFalse(GameSession.objects.exists())

    def test_each_table_gets_its_own_shuffle(self):
        first = open_table(self.user, 1)
        second = open_table(make_player('drugi'), 1)

        self.assertNotEqual(first.state['shoe']['seed'], second.state['shoe']['seed'])

    def test_second_table_is_rejected_while_one_is_open(self):
        open_table(self.user, 1)

        with self.assertRaises(TableAlreadyOpen):
            open_table(self.user, 2)

        self.assertEqual(self.user.game_sessions.count(), 1)

    def test_table_can_be_opened_again_after_leaving(self):
        open_table(self.user, 1)
        leave_table(self.user)

        session = open_table(self.user, 2)

        self.assertEqual(session.player_seat, 2)
        self.assertEqual(self.user.game_sessions.count(), 2)


class GetTableTests(TestCase):
    def setUp(self):
        self.user = make_player()

    def test_no_table(self):
        with self.assertRaises(NoOpenTable):
            get_table(self.user)

    def test_view_of_a_new_table_matches_the_contract(self):
        session = open_table(self.user, 3)

        view = table_view(get_table(self.user))

        self.assertEqual(set(view), TABLE_KEYS)
        self.assertEqual(view['id'], session.pk)
        self.assertEqual((view['seat'], view['min_bet'], view['max_bet']), (3, MIN_BET, MAX_BET))
        self.assertEqual(view['balance'], STARTING_POOL)
        self.assertEqual((view['phase'], view['round_no'], view['seats']), ('betting', 0, ['3']))
        self.assertEqual((view['turn'], view['actions'], view['hands']), (None, [], {}))
        self.assertEqual(view['dealer'], {'cards': [], 'total': 0})

    def test_table_survives_a_page_refresh(self):
        stack_shoe(open_table(self.user, 3), PLAYER_16_VS_DEALER_16)
        place_bet(self.user, 100)

        view = table_view(get_table(self.user))

        self.assertEqual(view['phase'], 'player_turns')
        self.assertEqual(view['hands']['3'][0]['cards'], ['9H', '7C'])
        self.assertEqual(view['dealer']['cards'], ['KS', None])
        self.assertEqual(view['turn'], {'seat': '3', 'hand': 0})
        self.assertEqual(view['actions'], ['hit', 'stand', 'double'])
        self.assertEqual(view['balance'], STARTING_POOL - 100)


class PlaceBetTests(TestCase):
    def setUp(self):
        self.user = make_player()
        self.session = open_table(self.user, 2)

    def bet(self, amount, cards=PLAYER_16_VS_DEALER_16):
        stack_shoe(self.session, cards)
        return place_bet(self.user, amount)

    def test_bet_is_taken_from_the_wallet_and_a_round_is_dealt(self):
        game_round = self.bet(100)

        self.assertEqual(balance(self.user), STARTING_POOL - 100)
        self.assertEqual((game_round.round_no, game_round.stake, game_round.is_settled), (1, 100, False))
        entry = game_round.transactions.get()
        self.assertEqual((entry.type, entry.amount), (Transaction.Type.BET, -100))
        self.assertEqual(entry.description, 'Blackjack: round 1 bet')
        move = game_round.moves.get()
        self.assertEqual((move.seq, move.actor, move.action, move.payload), (1, 'player', 'bet', {'amount': 100}))

        self.session.refresh_from_db()
        game = BlackjackGame.from_dict(self.session.state)
        self.assertEqual((game.phase, game.round_no), ('player_turns', 1))
        self.assertEqual(game.hands['2'][0].bet, 100)

    def test_bets_from_10_to_1000_are_accepted(self):
        for amount in (MIN_BET, MAX_BET):
            with self.subTest(amount=amount):
                self.bet(amount, PLAYER_BLACKJACK)

        self.assertEqual(GameRound.objects.count(), 2)

    def test_bet_outside_10_to_1000_is_rejected(self):
        for amount in (0, MIN_BET - 1, MAX_BET + 1, -100):
            with self.subTest(amount=amount), self.assertRaises(InvalidBet):
                self.bet(amount)

        self.assertEqual(balance(self.user), STARTING_POOL)
        self.assertFalse(GameRound.objects.exists())

    def test_bet_above_the_balance_is_rejected_and_nothing_changes(self):
        wallet = Wallet.objects.get(user=self.user)
        debit(wallet, Transaction.Type.BET, STARTING_POOL - 50)
        stack_shoe(self.session, PLAYER_16_VS_DEALER_16)
        state_before = GameSession.objects.get(pk=self.session.pk).state

        with self.assertRaises(InsufficientFunds):
            place_bet(self.user, 100)

        self.assertEqual(balance(self.user), 50)
        self.assertFalse(GameRound.objects.exists())
        self.assertFalse(GameMove.objects.exists())
        self.assertEqual(GameSession.objects.get(pk=self.session.pk).state, state_before)

    def test_no_second_bet_while_the_round_is_played(self):
        self.bet(100)

        with self.assertRaises(RoundInProgress):
            place_bet(self.user, 100)

        self.assertEqual(balance(self.user), STARTING_POOL - 100)
        self.assertEqual(GameRound.objects.count(), 1)

    def test_no_bet_without_an_open_table(self):
        leave_table(self.user)

        with self.assertRaises(NoOpenTable):
            place_bet(self.user, 100)

        self.assertEqual(balance(self.user), STARTING_POOL)

    def test_player_blackjack_is_settled_on_the_deal_and_pays_3_to_2(self):
        game_round = self.bet(100, PLAYER_BLACKJACK)

        self.assertEqual(balance(self.user), STARTING_POOL + 150)
        self.assertEqual((game_round.stake, game_round.payout, game_round.result), (100, 250, 'blackjack'))
        self.assertTrue(game_round.is_settled)
        win = game_round.transactions.get(type=Transaction.Type.WIN)
        self.assertEqual((win.amount, win.description), (250, 'Blackjack: round 1 payout'))
        self.assertEqual(table_view(get_table(self.user))['phase'], 'settled')

    def test_dealer_blackjack_takes_the_bet_at_once(self):
        game_round = self.bet(100, DEALER_BLACKJACK)

        self.assertEqual(balance(self.user), STARTING_POOL - 100)
        self.assertEqual((game_round.payout, game_round.result), (0, 'loss'))
        self.assertEqual(game_round.transactions.count(), 1)

    def test_blackjack_against_dealer_blackjack_is_a_push_and_returns_the_bet(self):
        game_round = self.bet(100, BOTH_BLACKJACK)

        self.assertEqual(balance(self.user), STARTING_POOL)
        self.assertEqual((game_round.payout, game_round.result), (100, 'push'))
        refund = game_round.transactions.get(type=Transaction.Type.REFUND)
        self.assertEqual(refund.amount, 100)

    def test_next_round_after_a_settled_one(self):
        self.bet(100, PLAYER_BLACKJACK)

        game_round = place_bet(self.user, 50)

        self.assertEqual(game_round.round_no, 2)
        self.assertEqual(list(self.session.rounds.values_list('round_no', flat=True)), [1, 2])


class LeaveTableTests(TestCase):
    def setUp(self):
        self.user = make_player()
        self.session = open_table(self.user, 1)

    def test_leaving_between_rounds_closes_the_session_and_keeps_the_history(self):
        stack_shoe(self.session, PLAYER_BLACKJACK)
        place_bet(self.user, 100)

        session = leave_table(self.user)

        self.assertEqual(session.status, GameSession.Status.FINISHED)
        self.assertIsNotNone(session.finished_at)
        self.assertEqual(session.rounds.count(), 1)
        with self.assertRaises(NoOpenTable):
            get_table(self.user)

    def test_leaving_a_fresh_table(self):
        self.assertEqual(leave_table(self.user).status, GameSession.Status.FINISHED)

    def test_cannot_leave_during_a_round(self):
        stack_shoe(self.session, PLAYER_16_VS_DEALER_16)
        place_bet(self.user, 100)

        with self.assertRaises(RoundInProgress):
            leave_table(self.user)

        self.assertEqual(get_table(self.user).pk, self.session.pk)

    def test_cannot_leave_without_a_table(self):
        leave_table(self.user)

        with self.assertRaises(NoOpenTable):
            leave_table(self.user)
