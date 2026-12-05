from datetime import UTC, datetime, timedelta
from unittest import mock

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from wallet.models import Transaction
from wallet.services import (
    STARTING_POOL,
    credit,
    debit,
    open_wallet,
    result_last_7_days,
)

PASSWORD = 'Zaq12wsx!'
NOW = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


def at(moment):
    return mock.patch('django.utils.timezone.now', return_value=moment)


def make_wallet(username='gracz'):
    return open_wallet(User.objects.create_user(username, f'{username}@example.com', PASSWORD))


class TransactionListTests(APITestCase):
    url = reverse('wallet-transactions')

    def setUp(self):
        self.wallet = make_wallet()
        self.client.force_authenticate(self.wallet.user)
        # The starting pool was created at the real "now"; put it before the frozen moments used below.
        Transaction.objects.update(created_at=NOW - timedelta(days=1))

    def fill(self):
        """Starting pool, then bet, win, bet, bonus, one minute apart."""
        with at(NOW):
            debit(self.wallet, Transaction.Type.BET, 100, 'Blackjack: zakład')
        with at(NOW + timedelta(minutes=1)):
            credit(self.wallet, Transaction.Type.WIN, 200, 'Blackjack: wygrana')
        with at(NOW + timedelta(minutes=2)):
            debit(self.wallet, Transaction.Type.BET, 50, 'Blackjack: zakład')
        with at(NOW + timedelta(minutes=3)):
            credit(self.wallet, Transaction.Type.DAILY_BONUS, 500, 'Daily bonus')

    def test_lists_entries_newest_first_with_the_ledger_fields(self):
        self.fill()

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 5)
        results = response.data['results']
        self.assertEqual(
            [entry['type'] for entry in results],
            ['bonus', 'bet', 'win', 'bet', 'starting_pool'],
        )
        self.assertEqual(set(results[0]), {'id', 'type', 'amount', 'balance_after', 'description', 'created_at'})
        self.assertEqual(results[0]['amount'], 500)
        self.assertEqual(results[0]['balance_after'], STARTING_POOL + 550)
        self.assertEqual(results[1]['amount'], -50)
        self.assertEqual(results[0]['description'], 'Daily bonus')

    def test_entries_with_the_same_timestamp_keep_a_stable_newest_first_order(self):
        with at(NOW):
            debit(self.wallet, Transaction.Type.BET, 10, 'pierwszy')
            debit(self.wallet, Transaction.Type.BET, 20, 'drugi')

        results = self.client.get(self.url, {'type': 'bet'}).data['results']

        self.assertEqual([entry['description'] for entry in results], ['drugi', 'pierwszy'])

    def test_results_are_paginated(self):
        self.fill()

        first = self.client.get(self.url, {'page_size': 2})
        second = self.client.get(self.url, {'page_size': 2, 'page': 2})

        self.assertEqual(first.data['count'], 5)
        self.assertEqual(len(first.data['results']), 2)
        self.assertIsNone(first.data['previous'])
        self.assertIn('page=2', first.data['next'])
        self.assertEqual([e['type'] for e in second.data['results']], ['win', 'bet'])

    def test_default_page_size_is_20_and_capped_at_100(self):
        for _ in range(25):
            credit(self.wallet, Transaction.Type.REFUND, 1)

        default = self.client.get(self.url)
        capped = self.client.get(self.url, {'page_size': 1000})

        self.assertEqual(len(default.data['results']), 20)
        self.assertEqual(default.data['count'], 26)
        self.assertEqual(len(capped.data['results']), 26)

    def test_page_beyond_the_end_is_404(self):
        response = self.client.get(self.url, {'page': 99})

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_filters_by_one_type(self):
        self.fill()

        response = self.client.get(self.url, {'type': 'bet'})

        self.assertEqual(response.data['count'], 2)
        self.assertEqual({entry['type'] for entry in response.data['results']}, {'bet'})

    def test_filters_by_several_types(self):
        self.fill()

        response = self.client.get(self.url + '?type=win&type=bonus')

        self.assertEqual([entry['type'] for entry in response.data['results']], ['bonus', 'win'])

    def test_filter_with_no_match_returns_an_empty_page(self):
        self.fill()

        response = self.client.get(self.url, {'type': 'refund'})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 0)
        self.assertEqual(response.data['results'], [])

    def test_unknown_type_is_a_400_naming_the_allowed_values(self):
        response = self.client.get(self.url, {'type': 'jackpot'})

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(list(response.data), ['type'])
        message = str(response.data['type'][0])
        self.assertIn('jackpot', message)
        self.assertIn('bonus', message)

    def test_days_returns_a_plain_array_of_the_window(self):
        self.fill()
        Transaction.objects.filter(type='starting_pool').update(created_at=NOW - timedelta(days=40))

        with at(NOW + timedelta(hours=1)):
            response = self.client.get(self.url, {'days': 30})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIsInstance(response.json(), list)
        self.assertEqual([entry['type'] for entry in response.json()], ['bonus', 'bet', 'win', 'bet'])

    def test_days_keeps_everything_newer_than_the_cutoff_and_nothing_older(self):
        self.fill()
        old = Transaction.objects.get(type='starting_pool')
        Transaction.objects.filter(pk=old.pk).update(created_at=NOW - timedelta(days=3, minutes=1))

        with at(NOW + timedelta(hours=1)):
            three = self.client.get(self.url, {'days': 3}).json()
            four = self.client.get(self.url, {'days': 4}).json()

        self.assertEqual(len(three), 4)
        self.assertEqual(len(four), 5)

    def test_days_can_be_combined_with_type(self):
        self.fill()

        with at(NOW + timedelta(hours=1)):
            response = self.client.get(self.url, {'days': 30, 'type': 'bet'})

        self.assertEqual([entry['amount'] for entry in response.json()], [-50, -100])

    def test_days_is_not_capped_by_the_page_size(self):
        for _ in range(25):
            credit(self.wallet, Transaction.Type.REFUND, 1)

        self.assertEqual(len(self.client.get(self.url, {'days': 30}).json()), 26)

    def test_invalid_days_is_a_400(self):
        for value in ('0', '-1', '91', 'abc', '', '1.5'):
            with self.subTest(days=value):
                response = self.client.get(self.url, {'days': value})

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(list(response.data), ['days'])

    def test_shows_only_own_entries(self):
        self.fill()
        other = make_wallet('inny')
        credit(other, Transaction.Type.WIN, 9999, 'cudza wygrana')

        response = self.client.get(self.url)

        self.assertEqual(response.data['count'], 5)
        self.assertNotIn('cudza wygrana', [entry['description'] for entry in response.data['results']])

    def test_user_without_a_wallet_gets_an_empty_list(self):
        newcomer = User.objects.create_user('bez', 'bez@example.com', PASSWORD)
        self.client.force_authenticate(newcomer)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['count'], 0)

    def test_anonymous_is_rejected(self):
        self.client.force_authenticate(None)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_post_is_not_allowed(self):
        response = self.client.post(self.url, {})

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)


class SevenDayResultTests(APITestCase):
    url = reverse('wallet')

    def setUp(self):
        self.wallet = make_wallet()
        self.client.force_authenticate(self.wallet.user)

    def age(self, entry, **delta):
        """Move a ledger entry into the past (created_at is auto_now_add, so update() it)."""
        Transaction.objects.filter(pk=entry.pk).update(created_at=NOW - timedelta(**delta))

    def test_new_player_has_a_zero_result_because_the_starting_pool_is_not_counted(self):
        with at(NOW):
            response = self.client.get(self.url)

        self.assertEqual(response.data['result_7d'], 0)

    def test_result_is_the_sum_of_bets_wins_and_refunds_from_the_last_7_days(self):
        with at(NOW):
            debit(self.wallet, Transaction.Type.BET, 300)
            credit(self.wallet, Transaction.Type.WIN, 800)
            debit(self.wallet, Transaction.Type.BET, 100)
            credit(self.wallet, Transaction.Type.REFUND, 50)
            response = self.client.get(self.url)

        self.assertEqual(response.data['result_7d'], -300 + 800 - 100 + 50)
        self.assertEqual(response.data['balance'], STARTING_POOL + 450)

    def test_net_loss_is_negative(self):
        with at(NOW):
            debit(self.wallet, Transaction.Type.BET, 1200)
            response = self.client.get(self.url)

        self.assertEqual(response.data['result_7d'], -1200)

    def test_daily_bonus_counts_as_a_gain(self):
        with at(NOW):
            credit(self.wallet, Transaction.Type.DAILY_BONUS, 500)
            response = self.client.get(self.url)

        self.assertEqual(response.data['result_7d'], 500)

    def test_entries_older_than_7_days_are_left_out(self):
        recent = debit(self.wallet, Transaction.Type.BET, 100)
        old_win = credit(self.wallet, Transaction.Type.WIN, 1000)
        just_outside = credit(self.wallet, Transaction.Type.WIN, 7)
        just_inside = credit(self.wallet, Transaction.Type.WIN, 3)
        self.age(recent, days=1)
        self.age(old_win, days=30)
        self.age(just_outside, days=7, seconds=1)
        self.age(just_inside, days=6, hours=23)

        with at(NOW):
            self.assertEqual(result_last_7_days(self.wallet), -100 + 3)

    def test_result_belongs_to_the_player_only(self):
        other = make_wallet('inny')
        with at(NOW):
            credit(other, Transaction.Type.WIN, 5000)
            response = self.client.get(self.url)

        self.assertEqual(response.data['result_7d'], 0)
