"""Parallel access to one wallet on a real PostgreSQL connection per thread.

TransactionTestCase commits for real (a plain TestCase wraps everything in one transaction),
so the row lock taken by select_for_update() is what keeps these tests green.
"""

import threading
from datetime import UTC, datetime
from unittest import mock

from django.db import connection
from django.db.models import Sum
from django.test import TransactionTestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from wallet.models import Transaction, Wallet
from wallet.services import (
    DAILY_BONUS_AMOUNT,
    STARTING_POOL,
    BonusAlreadyClaimed,
    InsufficientFunds,
    claim_daily_bonus,
    credit,
    debit,
    open_wallet,
)

PASSWORD = 'Zaq12wsx!'
THREADS = 10


def run_in_parallel(count, job):
    """Run job(index) in `count` threads released at the same moment; return ('ok', result) or ('error', exception) each."""
    barrier = threading.Barrier(count)
    outcomes = [None] * count

    def worker(index):
        try:
            barrier.wait(timeout=10)
            outcomes[index] = ('ok', job(index))
        except Exception as exc:  # noqa: BLE001 - the tests count the failures by type
            outcomes[index] = ('error', exc)
        finally:
            connection.close()  # every thread has its own database connection

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert all(outcome is not None for outcome in outcomes), 'a worker did not finish'
    return outcomes


class ParallelDebitTests(TransactionTestCase):
    def setUp(self):
        self.wallet = open_wallet(User.objects.create_user('gracz', 'gracz@example.com', PASSWORD))

    def assert_ledger_is_consistent(self):
        self.wallet.refresh_from_db()
        ledger_sum = self.wallet.transactions.aggregate(total=Sum('amount'))['total']
        self.assertEqual(ledger_sum, self.wallet.balance)
        self.assertEqual(self.wallet.transactions.order_by('-id').first().balance_after, self.wallet.balance)
        self.assertFalse(self.wallet.transactions.filter(balance_after__lt=0).exists())

    def test_parallel_debits_never_take_the_balance_below_zero(self):
        # 10 x 1,000 against 5,000: exactly five fit.
        outcomes = run_in_parallel(
            THREADS, lambda _: debit(Wallet.objects.get(pk=self.wallet.pk), Transaction.Type.BET, 1000),
        )

        successes = [o for o in outcomes if o[0] == 'ok']
        failures = [o for o in outcomes if o[0] == 'error']
        self.assertEqual(len(successes), 5)
        self.assertEqual(len(failures), 5)
        self.assertTrue(all(isinstance(error, InsufficientFunds) for _, error in failures))
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 0)
        self.assert_ledger_is_consistent()

    def test_parallel_debits_with_a_remainder(self):
        # 20 x 300 against 5,000: 16 fit (4,800), 200 is left.
        outcomes = run_in_parallel(
            20, lambda _: debit(Wallet.objects.get(pk=self.wallet.pk), Transaction.Type.BET, 300),
        )

        self.assertEqual(sum(1 for o in outcomes if o[0] == 'ok'), 16)
        self.assertTrue(all(isinstance(o[1], InsufficientFunds) for o in outcomes if o[0] == 'error'))
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 200)
        self.assert_ledger_is_consistent()

    def test_every_thread_holding_the_same_stale_instance_still_cannot_overspend(self):
        # All threads get the same Python object with balance 5,000 loaded before any debit happened.
        stale = Wallet.objects.get(pk=self.wallet.pk)

        outcomes = run_in_parallel(THREADS, lambda _: debit(stale, Transaction.Type.BET, 2000))

        self.assertEqual(sum(1 for o in outcomes if o[0] == 'ok'), 2)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 1000)
        self.assert_ledger_is_consistent()

    def test_parallel_credits_are_all_counted(self):
        run_in_parallel(
            THREADS, lambda _: credit(Wallet.objects.get(pk=self.wallet.pk), Transaction.Type.WIN, 100),
        )

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, STARTING_POOL + THREADS * 100)
        self.assert_ledger_is_consistent()


class ParallelBonusClaimTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user('gracz', 'gracz@example.com', PASSWORD)
        self.wallet = open_wallet(self.user)
        # A fixed "now" keeps the test deterministic when it runs around midnight.
        patcher = mock.patch(
            'django.utils.timezone.now', return_value=datetime(2026, 11, 20, 12, 0, tzinfo=UTC),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def bonus_entries(self):
        return self.wallet.transactions.filter(type=Transaction.Type.DAILY_BONUS)

    def test_parallel_claims_pay_exactly_once(self):
        outcomes = run_in_parallel(THREADS, lambda _: claim_daily_bonus(self.user))

        successes = [o for o in outcomes if o[0] == 'ok']
        failures = [o for o in outcomes if o[0] == 'error']
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(failures), THREADS - 1)
        self.assertTrue(all(isinstance(error, BonusAlreadyClaimed) for _, error in failures))
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, STARTING_POOL + DAILY_BONUS_AMOUNT)
        self.assertEqual(self.bonus_entries().count(), 1)

    def test_parallel_requests_to_the_endpoint_pay_exactly_once(self):
        url = reverse('wallet-bonus')

        def post(_):
            client = APIClient()
            client.force_authenticate(self.user)
            return client.post(url).status_code

        outcomes = run_in_parallel(THREADS, post)

        codes = sorted(result for _, result in outcomes)
        self.assertEqual(codes, [status.HTTP_200_OK] + [status.HTTP_409_CONFLICT] * (THREADS - 1))
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, STARTING_POOL + DAILY_BONUS_AMOUNT)
        self.assertEqual(self.bonus_entries().count(), 1)

    def test_claims_of_different_players_do_not_block_each_other(self):
        other = User.objects.create_user('inny', 'inny@example.com', PASSWORD)
        open_wallet(other)
        users = [self.user, other]

        outcomes = run_in_parallel(2, lambda index: claim_daily_bonus(users[index]))

        self.assertEqual([o[0] for o in outcomes], ['ok', 'ok'])
        self.assertEqual(Transaction.objects.filter(type=Transaction.Type.DAILY_BONUS).count(), 2)
