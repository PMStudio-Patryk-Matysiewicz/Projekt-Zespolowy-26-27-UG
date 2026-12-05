from datetime import UTC, datetime
from unittest import mock

from django.test import TestCase

from accounts.models import User
from wallet.models import Transaction, Wallet
from wallet.services import (
    DAILY_BONUS_AMOUNT,
    STARTING_POOL,
    BonusAlreadyClaimed,
    claim_daily_bonus,
    next_bonus_at,
    open_wallet,
    wallet_summary,
)

PASSWORD = 'Zaq12wsx!'


def at(*args):
    """Freeze "now" at the given UTC moment (also used for created_at of new ledger entries)."""
    return mock.patch('django.utils.timezone.now', return_value=datetime(*args, tzinfo=UTC))


def make_wallet(username='gracz'):
    return open_wallet(User.objects.create_user(username, f'{username}@example.com', PASSWORD))


class ClaimDailyBonusTests(TestCase):
    def setUp(self):
        self.wallet = make_wallet()
        self.user = self.wallet.user

    def test_claim_pays_500_and_records_a_daily_bonus_entry(self):
        self.assertEqual(DAILY_BONUS_AMOUNT, 500)

        entry = claim_daily_bonus(self.user)

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, STARTING_POOL + 500)
        self.assertEqual(entry.type, Transaction.Type.DAILY_BONUS)
        self.assertEqual(entry.amount, 500)
        self.assertEqual(entry.balance_after, STARTING_POOL + 500)

    def test_second_claim_on_the_same_day_is_rejected_and_pays_nothing(self):
        with at(2026, 11, 20, 8, 0):
            claim_daily_bonus(self.user)
        with at(2026, 11, 20, 20, 0), self.assertRaises(BonusAlreadyClaimed):
            claim_daily_bonus(self.user)

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, STARTING_POOL + 500)
        self.assertEqual(self.wallet.transactions.filter(type=Transaction.Type.DAILY_BONUS).count(), 1)

    def test_rejection_tells_when_the_bonus_returns(self):
        with at(2026, 11, 20, 8, 0):
            claim_daily_bonus(self.user)
        with at(2026, 11, 20, 20, 0), self.assertRaises(BonusAlreadyClaimed) as raised:
            claim_daily_bonus(self.user)

        # Midnight in Warsaw (CET, UTC+1) after 20 November.
        self.assertEqual(raised.exception.next_bonus_at, datetime(2026, 11, 20, 23, 0, tzinfo=UTC))

    def test_bonus_can_be_claimed_again_the_next_calendar_day(self):
        with at(2026, 11, 20, 8, 0):
            claim_daily_bonus(self.user)
        with at(2026, 11, 21, 8, 0):
            claim_daily_bonus(self.user)

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, STARTING_POOL + 1000)

    def test_day_changes_at_midnight_in_warsaw_not_in_utc_winter(self):
        # 22:30 UTC is 23:30 in Warsaw (UTC+1): still 20 November.
        with at(2026, 11, 20, 22, 30):
            claim_daily_bonus(self.user)
        with at(2026, 11, 20, 22, 59), self.assertRaises(BonusAlreadyClaimed):
            claim_daily_bonus(self.user)
        # 23:00 UTC is 00:00 on 21 November in Warsaw: a new day, although UTC is still the 20th.
        with at(2026, 11, 20, 23, 0):
            claim_daily_bonus(self.user)

        self.assertEqual(self.wallet.transactions.filter(type=Transaction.Type.DAILY_BONUS).count(), 2)

    def test_day_changes_at_midnight_in_warsaw_not_in_utc_summer(self):
        # Summer time is UTC+2, so midnight in Warsaw is 22:00 UTC.
        with at(2026, 7, 10, 21, 30):
            claim_daily_bonus(self.user)
        with at(2026, 7, 10, 21, 59), self.assertRaises(BonusAlreadyClaimed):
            claim_daily_bonus(self.user)
        with at(2026, 7, 10, 22, 0):
            claim_daily_bonus(self.user)

        self.assertEqual(self.wallet.transactions.filter(type=Transaction.Type.DAILY_BONUS).count(), 2)

    def test_claims_of_different_players_are_independent(self):
        other = make_wallet('inny')

        claim_daily_bonus(self.user)
        claim_daily_bonus(other.user)

        other.refresh_from_db()
        self.assertEqual(other.balance, STARTING_POOL + 500)

    def test_other_ledger_entries_do_not_count_as_a_claim(self):
        self.wallet.transactions.create(
            type=Transaction.Type.WIN, amount=100, balance_after=STARTING_POOL + 100,
        )

        claim_daily_bonus(self.user)

        self.assertEqual(self.wallet.transactions.filter(type=Transaction.Type.DAILY_BONUS).count(), 1)

    def test_user_without_wallet_cannot_claim(self):
        user = User.objects.create_user('bez', 'bez@example.com', PASSWORD)

        with self.assertRaises(Wallet.DoesNotExist):
            claim_daily_bonus(user)


class NextBonusAtTests(TestCase):
    def setUp(self):
        self.wallet = make_wallet()

    def test_bonus_is_available_before_the_first_claim(self):
        self.assertIsNone(next_bonus_at(self.wallet))

    def test_after_a_claim_it_points_to_the_next_midnight_in_warsaw(self):
        with at(2026, 7, 10, 9, 0):
            claim_daily_bonus(self.wallet.user)
            result = next_bonus_at(self.wallet)

        self.assertEqual(result, datetime(2026, 7, 10, 22, 0, tzinfo=UTC))

    def test_it_is_available_again_on_the_next_day(self):
        with at(2026, 11, 20, 8, 0):
            claim_daily_bonus(self.wallet.user)
        with at(2026, 11, 21, 8, 0):
            self.assertIsNone(next_bonus_at(self.wallet))

    def test_summary_combines_balance_and_bonus_state(self):
        with at(2026, 11, 20, 8, 0):
            self.assertEqual(wallet_summary(self.wallet), {
                'balance': STARTING_POOL,
                'result_7d': 0,
                'bonus_available': True,
                'next_bonus_at': None,
            })
            claim_daily_bonus(self.wallet.user)
            self.wallet.refresh_from_db()
            self.assertEqual(wallet_summary(self.wallet), {
                'balance': STARTING_POOL + 500,
                'result_7d': 500,
                'bonus_available': False,
                'next_bonus_at': datetime(2026, 11, 20, 23, 0, tzinfo=UTC),
            })
