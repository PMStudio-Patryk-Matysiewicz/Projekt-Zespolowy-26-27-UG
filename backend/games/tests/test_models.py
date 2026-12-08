from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from game_engine.blackjack import BlackjackGame
from games.models import GameMove, GameRound, GameSession
from wallet.models import Transaction
from wallet.services import debit, open_wallet

PASSWORD = 'Zaq12wsx!'


def make_user(username='gracz'):
    return User.objects.create_user(username, f'{username}@example.com', PASSWORD)


def make_session(user, **fields):
    fields.setdefault('game_type', GameSession.GameType.BLACKJACK)
    fields.setdefault('player_seat', 3)
    return GameSession.objects.create(user=user, **fields)


def finish(session):
    session.status = GameSession.Status.FINISHED
    session.finished_at = timezone.now()
    session.save()


class GameSessionTests(TestCase):
    def setUp(self):
        self.user = make_user()

    def test_new_session_is_active_and_unfinished(self):
        session = make_session(self.user)

        self.assertEqual(session.status, GameSession.Status.ACTIVE)
        self.assertIsNone(session.finished_at)
        self.assertEqual(session.bot_count, 0)
        self.assertIsNone(session.bot_difficulty)
        self.assertEqual(session.state, {})

    def test_engine_state_round_trips_through_jsonb(self):
        game = BlackjackGame(seats=['3'], seed=42)
        game.start_round({'3': 100})
        session = make_session(self.user, state=game.to_dict())

        session.refresh_from_db()
        restored = BlackjackGame.from_dict(session.state)
        self.assertEqual(restored.to_dict(), game.to_dict())
        self.assertTrue(GameSession.objects.filter(state__round_no=1, state__seats__contains=['3']).exists())

    def test_player_has_one_active_session_per_game(self):
        make_session(self.user)

        with transaction.atomic(), self.assertRaises(IntegrityError):
            make_session(self.user)

    def test_finished_session_does_not_block_a_new_one(self):
        finish(make_session(self.user))

        make_session(self.user)

        self.assertEqual(self.user.game_sessions.count(), 2)

    def test_active_sessions_of_other_games_and_players_are_independent(self):
        make_session(self.user)
        make_session(self.user, game_type=GameSession.GameType.MAKAO, player_seat=None)
        make_session(make_user('drugi'))

        self.assertEqual(GameSession.objects.filter(status=GameSession.Status.ACTIVE).count(), 3)

    def test_seat_must_be_between_1_and_5(self):
        for seat in (0, 6):
            with self.subTest(seat=seat), transaction.atomic(), self.assertRaises(IntegrityError):
                make_session(self.user, player_seat=seat)

    def test_at_most_four_bots(self):
        with transaction.atomic(), self.assertRaises(IntegrityError):
            make_session(self.user, bot_count=5)

    def test_finished_at_is_set_exactly_when_the_session_is_closed(self):
        with transaction.atomic(), self.assertRaises(IntegrityError):
            make_session(self.user, finished_at=timezone.now())

        session = make_session(self.user)
        session.status = GameSession.Status.ABANDONED
        with transaction.atomic(), self.assertRaises(IntegrityError):
            session.save()


class GameRoundTests(TestCase):
    def setUp(self):
        self.session = make_session(make_user())

    def test_round_numbers_are_unique_within_a_session(self):
        GameRound.objects.create(game_session=self.session, round_no=1, stake=100)

        with transaction.atomic(), self.assertRaises(IntegrityError):
            GameRound.objects.create(game_session=self.session, round_no=1, stake=50)

    def test_new_round_is_unsettled(self):
        game_round = GameRound.objects.create(game_session=self.session, round_no=1, stake=100)

        self.assertFalse(game_round.is_settled)
        self.assertIsNone(game_round.payout)
        self.assertIsNone(game_round.result)

    def test_result_payout_and_finished_at_are_set_together(self):
        with transaction.atomic(), self.assertRaises(IntegrityError):
            GameRound.objects.create(game_session=self.session, round_no=1, stake=100, payout=200)

        game_round = GameRound.objects.create(
            game_session=self.session, round_no=2, stake=100,
            payout=250, result=GameRound.Result.BLACKJACK, finished_at=timezone.now(),
        )
        self.assertTrue(game_round.is_settled)

    def test_stake_and_payout_cannot_be_negative(self):
        with transaction.atomic(), self.assertRaises(IntegrityError):
            GameRound.objects.create(game_session=self.session, round_no=1, stake=-1)
        with transaction.atomic(), self.assertRaises(IntegrityError):
            GameRound.objects.create(
                game_session=self.session, round_no=1, stake=10,
                payout=-1, result=GameRound.Result.LOSS, finished_at=timezone.now(),
            )

    def test_rounds_are_listed_in_order(self):
        for round_no in (2, 1, 3):
            GameRound.objects.create(game_session=self.session, round_no=round_no)

        self.assertEqual([r.round_no for r in self.session.rounds.all()], [1, 2, 3])


class GameMoveTests(TestCase):
    def setUp(self):
        session = make_session(make_user())
        self.round = GameRound.objects.create(game_session=session, round_no=1, stake=100)

    def test_add_move_numbers_moves_in_playing_order(self):
        self.round.add_move(GameMove.Action.BET, payload={'amount': 100})
        self.round.add_move(GameMove.Action.HIT)
        self.round.add_move(GameMove.Action.STAND, actor='bot-2', hand_index=1)

        moves = list(self.round.moves.values_list('seq', 'actor', 'hand_index', 'action', 'payload'))
        self.assertEqual(moves, [
            (1, 'player', 0, 'bet', {'amount': 100}),
            (2, 'player', 0, 'hit', {}),
            (3, 'bot-2', 1, 'stand', {}),
        ])

    def test_seq_is_unique_within_a_round(self):
        GameMove.objects.create(game_round=self.round, seq=1, action=GameMove.Action.BET)

        with transaction.atomic(), self.assertRaises(IntegrityError):
            GameMove.objects.create(game_round=self.round, seq=1, action=GameMove.Action.HIT)


class TransactionLinkTests(TestCase):
    def setUp(self):
        user = make_user()
        self.wallet = open_wallet(user)
        self.round = GameRound.objects.create(game_session=make_session(user), round_no=1, stake=100)

    def test_transaction_points_to_the_round_it_settles(self):
        entry = debit(self.wallet, Transaction.Type.BET, 100, 'Blackjack: bet')
        entry.game_round = self.round
        entry.save()

        self.assertEqual(list(self.round.transactions.all()), [entry])

    def test_ledger_entry_survives_when_its_round_is_deleted(self):
        entry = debit(self.wallet, Transaction.Type.BET, 100)
        entry.game_round = self.round
        entry.save()

        self.round.game_session.delete()

        entry.refresh_from_db()
        self.assertIsNone(entry.game_round)
        self.assertEqual(entry.amount, -100)
