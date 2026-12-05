from datetime import UTC, datetime
from unittest import mock

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from accounts.models import User
from wallet.models import Transaction
from wallet.services import STARTING_POOL, open_wallet

PASSWORD = 'Zaq12wsx!'


def at(*args):
    return mock.patch('django.utils.timezone.now', return_value=datetime(*args, tzinfo=UTC))


class WalletBonusStateTests(APITestCase):
    url = reverse('wallet')

    def setUp(self):
        self.user = User.objects.create_user('gracz', 'gracz@example.com', PASSWORD)
        open_wallet(self.user)
        self.client.force_authenticate(self.user)

    def test_new_player_can_claim_the_bonus(self):
        response = self.client.get(self.url)

        self.assertEqual(response.data, {
            'balance': STARTING_POOL, 'result_7d': 0, 'bonus_available': True, 'next_bonus_at': None,
        })

    def test_after_a_claim_the_wallet_shows_when_the_bonus_returns(self):
        with at(2026, 11, 20, 8, 0):
            self.client.post(reverse('wallet-bonus'))
            response = self.client.get(self.url)

        self.assertEqual(response.data['balance'], STARTING_POOL + 500)
        self.assertIs(response.data['bonus_available'], False)
        self.assertEqual(response.json()['next_bonus_at'], '2026-11-20T23:00:00Z')

    def test_bonus_is_available_again_the_next_day(self):
        with at(2026, 11, 20, 8, 0):
            self.client.post(reverse('wallet-bonus'))
        with at(2026, 11, 21, 8, 0):
            response = self.client.get(self.url)

        self.assertIs(response.data['bonus_available'], True)
        self.assertIsNone(response.data['next_bonus_at'])


class ClaimBonusApiTests(APITestCase):
    url = reverse('wallet-bonus')

    def setUp(self):
        self.user = User.objects.create_user('gracz', 'gracz@example.com', PASSWORD)

    def test_claim_returns_200_with_the_new_balance(self):
        open_wallet(self.user)
        self.client.force_authenticate(self.user)

        with at(2026, 11, 20, 8, 0):
            response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {
            'balance': STARTING_POOL + 500,
            'result_7d': 500,
            'bonus_available': False,
            'next_bonus_at': '2026-11-20T23:00:00Z',
        })
        entry = self.user.wallet.transactions.latest('id')
        self.assertEqual((entry.type, entry.amount), (Transaction.Type.DAILY_BONUS, 500))

    def test_second_claim_on_the_same_day_returns_409_and_pays_nothing(self):
        open_wallet(self.user)
        self.client.force_authenticate(self.user)

        with at(2026, 11, 20, 8, 0):
            self.client.post(self.url)
        with at(2026, 11, 20, 18, 0):
            response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(response.json(), {
            'detail': 'Daily bonus already claimed.',
            'next_bonus_at': '2026-11-20T23:00:00Z',
        })
        self.user.wallet.refresh_from_db()
        self.assertEqual(self.user.wallet.balance, STARTING_POOL + 500)

    def test_claim_works_again_the_next_day(self):
        open_wallet(self.user)
        self.client.force_authenticate(self.user)

        with at(2026, 11, 20, 8, 0):
            self.client.post(self.url)
        with at(2026, 11, 21, 8, 0):
            response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['balance'], STARTING_POOL + 1000)

    def test_anonymous_is_rejected(self):
        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_user_without_wallet_gets_404(self):
        self.client.force_authenticate(self.user)

        response = self.client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_logged_in_session_needs_a_csrf_token(self):
        open_wallet(self.user)
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)

        response = client.post(self.url)

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.user.wallet.refresh_from_db()
        self.assertEqual(self.user.wallet.balance, STARTING_POOL)

    def test_get_only_reads_it_never_pays_the_bonus(self):
        open_wallet(self.user)
        self.client.force_authenticate(self.user)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.wallet.refresh_from_db()
        self.assertEqual(self.user.wallet.balance, STARTING_POOL)
        self.assertFalse(Transaction.objects.filter(type='bonus').exists())


class BonusStateEndpointTests(APITestCase):
    """GET /api/wallet/bonus: the shape the wallet page reads (amount, last_claimed_at, next_available_at)."""

    url = reverse('wallet-bonus')

    def setUp(self):
        self.user = User.objects.create_user('gracz', 'gracz@example.com', PASSWORD)
        open_wallet(self.user)
        self.client.force_authenticate(self.user)

    def test_requires_login(self):
        self.client.force_authenticate(None)

        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

    def test_never_claimed(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.json(), {'amount': 500, 'last_claimed_at': None, 'next_available_at': None})

    def test_after_a_claim_it_shows_the_claim_and_the_next_midnight(self):
        with at(2026, 11, 20, 8, 0):
            self.client.post(self.url)
            response = self.client.get(self.url)

        body = response.json()
        self.assertEqual(body['amount'], 500)
        self.assertTrue(body['last_claimed_at'].startswith('2026-11-20T08:00:00'))
        self.assertEqual(body['next_available_at'], '2026-11-20T23:00:00Z')

    def test_next_day_the_claim_is_remembered_but_the_bonus_is_available(self):
        with at(2026, 11, 20, 8, 0):
            self.client.post(self.url)
        with at(2026, 11, 21, 8, 0):
            body = self.client.get(self.url).json()

        self.assertTrue(body['last_claimed_at'].startswith('2026-11-20T08:00:00'))
        self.assertIsNone(body['next_available_at'])

    def test_claim_is_recorded_in_the_ledger_as_type_bonus(self):
        self.client.post(self.url)

        self.assertEqual(Transaction.objects.filter(type='bonus').count(), 1)

    def test_without_a_wallet_it_is_404(self):
        other = User.objects.create_user('bez', 'bez@example.com', PASSWORD)
        self.client.force_authenticate(other)

        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_404_NOT_FOUND)
