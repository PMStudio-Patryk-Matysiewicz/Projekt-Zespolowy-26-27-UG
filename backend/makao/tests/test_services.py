from unittest.mock import patch

from django.test import TestCase

from games.models import GameMove, GameRound, GameSession
from games.services import history, summary
from makao.services import (
    GameAlreadyOpen,
    GameFinished,
    InvalidBots,
    InvalidFee,
    InvalidMove,
    NoOpenGame,
    draw_cards,
    game_view,
    get_game,
    leave_game,
    play_cards,
    start_game,
    wait_turn,
)
from wallet.models import Transaction, Wallet
from wallet.services import STARTING_POOL, InsufficientFunds, debit

from .helpers import make_player, rig_game, start_player_first

VIEW_KEYS = {
    'id', 'bot_difficulty', 'fee', 'pool', 'balance', 'phase', 'players', 'hand', 'top', 'pile',
    'turn', 'penalty', 'skip', 'demand', 'actions', 'winner', 'log', 'result',
}

# The bot holds nothing that fits the 5 of hearts, so it only draws and the player stays in front.
BOT_STUCK = ['9C', '8C']


def balance(user):
    return Wallet.objects.get(user=user).balance


class StartGameTests(TestCase):
    def setUp(self):
        self.user = make_player()

    def test_start_takes_the_fee_and_opens_one_round(self):
        session = start_player_first(self.user, fee=200, bot_count=2, difficulty='medium')
        self.assertEqual(session.game_type, GameSession.GameType.MAKAO)
        self.assertEqual((session.status, session.bot_count, session.bot_difficulty), ('active', 2, 'medium'))
        self.assertEqual(balance(self.user), STARTING_POOL - 200)
        game_round = session.rounds.get()
        self.assertEqual((game_round.round_no, game_round.stake, game_round.payout, game_round.result), (1, 200, None, None))
        entry = Transaction.objects.get(type=Transaction.Type.BET)
        self.assertEqual((entry.amount, entry.game_round), (-200, game_round))
        self.assertEqual(game_round.moves.get().action, GameMove.Action.BET)

    def test_the_game_is_dealt_for_the_player_and_the_bots(self):
        session = start_player_first(self.user, bot_count=3)
        view = game_view(session)
        self.assertEqual(set(view), VIEW_KEYS)
        self.assertEqual([p['id'] for p in view['players']], ['player', 'bot-1', 'bot-2', 'bot-3'])
        self.assertEqual(len(view['hand']), 5)
        self.assertEqual(view['pool'], 400)
        self.assertEqual(view['turn'], 'player')
        self.assertEqual(view['phase'], 'playing')

    def test_hard_bots_answer_the_move_of_the_player(self):
        session = start_player_first(self.user, bot_count=3, difficulty='hard')
        self.assertEqual(session.bot_difficulty, 'hard')
        draw_cards(self.user)
        self.assertIn(game_view(get_game(self.user))['turn'], ('player', None))
        actors = {move.actor for move in session.rounds.get().moves.all()}
        self.assertTrue({'bot-1', 'bot-2', 'bot-3'} <= actors)

    def test_bots_that_start_play_before_the_player(self):
        # Seed 1 with two players gives the turn to bot-1; it plays or draws, then it is the player's turn.
        with patch('makao.services.secrets.randbits', return_value=1):
            session = start_game(self.user, 100, 1, 'easy')
        view = game_view(session)
        self.assertEqual(view['turn'], 'player')
        self.assertTrue(any(move.actor == 'bot-1' for move in session.rounds.get().moves.all()))

    def test_invalid_start_changes_nothing(self):
        for fee, bots, difficulty, error in [
            (99, 1, 'easy', InvalidFee), (1001, 1, 'easy', InvalidFee),
            (100, 0, 'easy', InvalidBots), (100, 4, 'easy', InvalidBots), (100, 1, 'impossible', InvalidBots),
        ]:
            with self.subTest(fee=fee, bots=bots, difficulty=difficulty), self.assertRaises(error):
                start_game(self.user, fee, bots, difficulty)
        self.assertEqual(GameSession.objects.count(), 0)
        self.assertEqual(balance(self.user), STARTING_POOL)

    def test_too_few_chips_changes_nothing(self):
        debit(Wallet.objects.get(user=self.user), Transaction.Type.BET, STARTING_POOL - 50, 'spent')
        with self.assertRaises(InsufficientFunds):
            start_game(self.user, 100, 1, 'easy')
        self.assertEqual(GameSession.objects.count(), 0)
        self.assertEqual(GameRound.objects.count(), 0)
        self.assertEqual(balance(self.user), 50)

    def test_only_one_open_game(self):
        start_player_first(self.user)
        with self.assertRaises(GameAlreadyOpen):
            start_game(self.user, 100, 1, 'easy')
        self.assertEqual(balance(self.user), STARTING_POOL - 100)

    def test_starting_after_a_finished_game_closes_it(self):
        old = start_player_first(self.user)
        rig_game(self.user, {'player': ['5D'], 'bot-1': BOT_STUCK}, '5H')
        play_cards(self.user, ['5D'])
        new = start_player_first(self.user)
        old.refresh_from_db()
        self.assertEqual(old.status, GameSession.Status.FINISHED)
        self.assertEqual(get_game(self.user).pk, new.pk)

    def test_no_game_open(self):
        with self.assertRaises(NoOpenGame):
            get_game(self.user)


class PlayTests(TestCase):
    def setUp(self):
        self.user = make_player()
        start_player_first(self.user)

    def test_playing_a_card_records_the_move_and_the_bots_answer(self):
        rig_game(self.user, {'player': ['5D', '9S', '8S'], 'bot-1': BOT_STUCK}, '5H', pile=['2C', '3C'])
        play_cards(self.user, ['5D'])
        view = game_view(get_game(self.user))
        self.assertEqual(view['hand'], ['9S', '8S'])
        self.assertEqual(view['players'][1]['cards'], 3)
        self.assertEqual(view['turn'], 'player')
        moves = list(get_game(self.user).rounds.get().moves.order_by('seq').values_list('actor', 'action', 'payload'))
        self.assertEqual(moves[-2], ('player', 'play', {'cards': ['5D'], 'demand': None, 'makao': False}))
        self.assertEqual(moves[-1], ('bot-1', 'draw', {'count': 1}))

    def test_an_illegal_play_changes_nothing(self):
        rig_game(self.user, {'player': ['6D', '9S', '8S'], 'bot-1': BOT_STUCK}, '5H')
        before = get_game(self.user).state
        for cards, demand in [(['6D'], None), (['7C'], None), (['9S', '8S'], None), (['XX'], None)]:
            with self.subTest(cards=cards), self.assertRaises(InvalidMove):
                play_cards(self.user, cards, demand)
        self.assertEqual(get_game(self.user).state, before)

    def test_draw_takes_one_card_and_the_bot_plays(self):
        rig_game(self.user, {'player': ['6D', '9S'], 'bot-1': BOT_STUCK}, '5H', pile=['2C', '3C', '4C'])
        draw_cards(self.user)
        view = game_view(get_game(self.user))
        self.assertEqual(view['hand'], ['6D', '9S', '2C'])
        self.assertEqual(view['players'][1]['cards'], 3)

    def test_wait_needs_a_four(self):
        rig_game(self.user, {'player': ['6D', '9S'], 'bot-1': BOT_STUCK}, '5H')
        with self.assertRaises(InvalidMove):
            wait_turn(self.user)

    def test_moves_are_refused_when_it_is_not_the_players_turn(self):
        rig_game(self.user, {'player': ['5D', '9S'], 'bot-1': BOT_STUCK}, '5H', turn='bot-1')
        with self.assertRaises(InvalidMove):
            play_cards(self.user, ['5D'])
        with self.assertRaises(InvalidMove):
            draw_cards(self.user)

    def test_no_game_no_moves(self):
        leave_game(self.user)
        for move in (lambda: play_cards(self.user, ['5D']), lambda: draw_cards(self.user), lambda: wait_turn(self.user)):
            with self.assertRaises(NoOpenGame):
                move()


class WaitTests(TestCase):
    def setUp(self):
        self.user = make_player()
        start_player_first(self.user, difficulty='medium')

    def test_a_four_from_the_bot_makes_the_player_wait(self):
        rig_game(self.user, {'player': ['6D', '9S'], 'bot-1': ['4H', '9D', '8D']}, '5H', pile=['2C', '3C'])
        draw_cards(self.user)
        view = game_view(get_game(self.user))
        self.assertEqual((view['skip'], view['actions']), (1, {'play': [], 'draw': False, 'wait': True}))
        with self.assertRaises(InvalidMove):
            draw_cards(self.user)
        wait_turn(self.user)
        view = game_view(get_game(self.user))
        self.assertEqual((view['skip'], view['turn']), (0, 'player'))
        moves = list(get_game(self.user).rounds.get().moves.order_by('seq').values_list('actor', 'payload'))
        self.assertIn(('player', {'count': 0, 'wait': True}), moves)


class SettlementTests(TestCase):
    def setUp(self):
        self.user = make_player()
        start_player_first(self.user, fee=100, bot_count=1, difficulty='medium')

    def test_the_winner_takes_the_whole_pool(self):
        rig_game(self.user, {'player': ['5D'], 'bot-1': BOT_STUCK}, '5H')
        play_cards(self.user, ['5D'])
        session = get_game(self.user)
        game_round = session.rounds.get()
        self.assertEqual((game_round.stake, game_round.payout, game_round.result), (100, 200, GameRound.Result.WIN))
        self.assertIsNotNone(game_round.finished_at)
        win = Transaction.objects.get(type=Transaction.Type.WIN)
        self.assertEqual((win.amount, win.game_round), (200, game_round))
        self.assertEqual(balance(self.user), STARTING_POOL + 100)
        view = game_view(session)
        self.assertEqual((view['phase'], view['winner'], view['turn']), ('finished', 'player', None))
        self.assertEqual(view['result'], {'won': True, 'payout': 200, 'net': 100})
        self.assertEqual(session.status, GameSession.Status.ACTIVE)

    def test_a_bot_win_costs_the_fee(self):
        rig_game(self.user, {'player': ['6D', '9S'], 'bot-1': ['5C']}, '5H')
        draw_cards(self.user)
        session = get_game(self.user)
        game_round = session.rounds.get()
        self.assertEqual((game_round.payout, game_round.result), (0, GameRound.Result.LOSS))
        self.assertIsNotNone(game_round.finished_at)
        self.assertFalse(Transaction.objects.filter(type=Transaction.Type.WIN).exists())
        self.assertEqual(balance(self.user), STARTING_POOL - 100)
        view = game_view(session)
        self.assertEqual((view['phase'], view['winner']), ('finished', 'bot-1'))
        self.assertEqual(view['result'], {'won': False, 'payout': 0, 'net': -100})

    def test_nothing_can_be_played_after_the_end(self):
        rig_game(self.user, {'player': ['5D'], 'bot-1': BOT_STUCK}, '5H')
        play_cards(self.user, ['5D'])
        for move in (lambda: play_cards(self.user, ['5D']), lambda: draw_cards(self.user), lambda: wait_turn(self.user)):
            with self.assertRaises(GameFinished):
                move()
        self.assertEqual(balance(self.user), STARTING_POOL + 100)

    def test_the_pool_grows_with_the_bots(self):
        leave_game(self.user)
        start_player_first(self.user, fee=300, bot_count=3)
        rig_game(self.user, {'player': ['5D'], 'bot-1': BOT_STUCK, 'bot-2': BOT_STUCK, 'bot-3': BOT_STUCK}, '5H')
        play_cards(self.user, ['5D'])
        self.assertEqual(balance(self.user), STARTING_POOL - 100 - 300 + 1200)

    def test_history_lists_the_game(self):
        rig_game(self.user, {'player': ['5D'], 'bot-1': BOT_STUCK}, '5H')
        play_cards(self.user, ['5D'])
        row = history(self.user, 'makao')[0]
        self.assertEqual((row['game'], row['stake'], row['payout'], row['result']), ('makao', 100, 200, 'win'))
        self.assertEqual(summary(self.user, 'makao')['net'], 100)
        self.assertEqual(list(history(self.user, 'blackjack')), [])


class LeaveTests(TestCase):
    def setUp(self):
        self.user = make_player()
        start_player_first(self.user)

    def test_leaving_midgame_loses_the_fee(self):
        session = leave_game(self.user)
        self.assertEqual(session.status, GameSession.Status.ABANDONED)
        self.assertIsNotNone(session.finished_at)
        game_round = session.rounds.get()
        self.assertEqual((game_round.payout, game_round.result), (0, GameRound.Result.LOSS))
        self.assertEqual(balance(self.user), STARTING_POOL - 100)
        with self.assertRaises(NoOpenGame):
            get_game(self.user)

    def test_leaving_a_finished_game_just_closes_it(self):
        rig_game(self.user, {'player': ['5D'], 'bot-1': BOT_STUCK}, '5H')
        play_cards(self.user, ['5D'])
        session = leave_game(self.user)
        self.assertEqual(session.status, GameSession.Status.FINISHED)
        self.assertEqual(balance(self.user), STARTING_POOL + 100)

    def test_a_new_game_after_leaving(self):
        leave_game(self.user)
        start_player_first(self.user)
        self.assertEqual(GameSession.objects.filter(status='active').count(), 1)
