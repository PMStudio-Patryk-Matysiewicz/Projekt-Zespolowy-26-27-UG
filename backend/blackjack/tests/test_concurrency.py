"""Parallel requests of one player on a real PostgreSQL connection per thread (see wallet/tests/test_concurrency.py)."""

from django.test import TransactionTestCase

from blackjack.services import RoundInProgress, TableAlreadyOpen, open_table, place_bet
from blackjack.tests.test_services import (
    PLAYER_16_VS_DEALER_16,
    make_player,
    stack_shoe,
)
from games.models import GameRound, GameSession
from wallet.models import Transaction, Wallet
from wallet.services import STARTING_POOL
from wallet.tests.test_concurrency import run_in_parallel

THREADS = 8


def outcome_kinds(outcomes):
    return sorted(kind if kind == 'ok' else type(value).__name__ for kind, value in outcomes)


class ParallelTableTests(TransactionTestCase):
    def setUp(self):
        self.user = make_player()

    def test_parallel_opens_create_one_table(self):
        outcomes = run_in_parallel(THREADS, lambda i: open_table(self.user, 1 + i % 5).pk)

        self.assertEqual(outcome_kinds(outcomes), ['TableAlreadyOpen'] * (THREADS - 1) + ['ok'])
        self.assertTrue(all(isinstance(v, TableAlreadyOpen) for k, v in outcomes if k == 'error'))
        self.assertEqual(GameSession.objects.filter(user=self.user).count(), 1)

    def test_parallel_bets_deal_one_round_and_take_one_stake(self):
        stack_shoe(open_table(self.user, 3), PLAYER_16_VS_DEALER_16)

        outcomes = run_in_parallel(THREADS, lambda i: place_bet(self.user, 100).pk)

        self.assertEqual(outcome_kinds(outcomes), ['RoundInProgress'] * (THREADS - 1) + ['ok'])
        self.assertTrue(all(isinstance(v, RoundInProgress) for k, v in outcomes if k == 'error'))
        self.assertEqual(Wallet.objects.get(user=self.user).balance, STARTING_POOL - 100)
        self.assertEqual(GameRound.objects.count(), 1)
        self.assertEqual(Transaction.objects.filter(type=Transaction.Type.BET).count(), 1)
