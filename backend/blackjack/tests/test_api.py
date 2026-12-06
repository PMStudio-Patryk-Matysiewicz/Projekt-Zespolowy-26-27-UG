from unittest import mock

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from wallet.models import Transaction
from wallet.services import STARTING_POOL, debit, open_wallet

PASSWORD = 'Zaq12wsx!'


class BlackjackApiTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user('gracz', 'gracz@example.com', PASSWORD)
        self.wallet = open_wallet(self.user)
        self.client.force_authenticate(self.user)
        self.table_url = reverse('blackjack-table')

    def open_table(self, seed=4, seat=3):
        with mock.patch('blackjack.services.secrets.randbits', return_value=seed):
            return self.client.post(self.table_url, {'seat': seat}, format='json')

    def test_table_requires_authentication_and_is_private_to_the_player(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.table_url).status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get(self.table_url).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.open_table().status_code, status.HTTP_201_CREATED)

        other = User.objects.create_user('inny', 'inny@example.com', PASSWORD)
        self.client.force_authenticate(other)
        self.assertEqual(self.client.get(self.table_url).status_code, status.HTTP_404_NOT_FOUND)

    def test_open_table_validates_seat_and_rejects_a_second_table(self):
        for seat in (0, 6, '3.5'):
            with self.subTest(seat=seat):
                self.assertEqual(
                    self.client.post(self.table_url, {'seat': seat}, format='json').status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

        response = self.open_table()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['seat'], 3)
        self.assertEqual(response.data['phase'], 'betting')
        self.assertEqual(self.client.get(self.table_url).data, response.data)
        self.assertEqual(self.open_table().status_code, status.HTTP_409_CONFLICT)

    def test_bet_and_stand_settle_through_the_wallet_ledger(self):
        self.open_table(seed=4)
        bet_url = reverse('blackjack-bet')
        for amount in (9, 1001, 10.5):
            with self.subTest(amount=amount):
                self.assertEqual(
                    self.client.post(bet_url, {'amount': amount}, format='json').status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

        dealt = self.client.post(bet_url, {'amount': 100}, format='json')
        self.assertEqual(dealt.status_code, status.HTTP_200_OK)
        self.assertEqual(dealt.data['balance'], STARTING_POOL - 100)
        self.assertEqual(dealt.data['phase'], 'player_turns')
        self.assertIsNone(dealt.data['dealer']['cards'][1])

        wrong_hand = self.client.post(
            reverse('blackjack-action', kwargs={'action': 'stand'}),
            {'hand': 1},
            format='json',
        )
        self.assertEqual(wrong_hand.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.wallet.transactions.count(), 2)

        settled = self.client.post(
            reverse('blackjack-action', kwargs={'action': 'stand'}),
            {'hand': 0},
            format='json',
        )
        self.assertEqual(settled.status_code, status.HTTP_200_OK)
        self.assertEqual(settled.data['phase'], 'settled')
        self.assertEqual(settled.data['hands']['3'][0]['payout'], 200)
        self.assertEqual(settled.data['balance'], STARTING_POOL + 100)
        self.assertEqual(
            list(self.wallet.transactions.values_list('type', 'amount', 'balance_after')),
            [
                (Transaction.Type.STARTING_POOL, STARTING_POOL, STARTING_POOL),
                (Transaction.Type.BET, -100, STARTING_POOL - 100),
                (Transaction.Type.WIN, 200, STARTING_POOL + 100),
            ],
        )

    def test_natural_blackjack_is_settled_and_credited_when_the_bet_is_dealt(self):
        self.open_table(seed=1)

        response = self.client.post(reverse('blackjack-bet'), {'amount': 101}, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['phase'], 'settled')
        self.assertEqual(response.data['hands']['3'][0]['result'], 'blackjack')
        self.assertEqual(response.data['hands']['3'][0]['payout'], 252)
        self.assertEqual(response.data['balance'], STARTING_POOL + 151)
        self.assertEqual(
            list(self.wallet.transactions.values_list('type', 'amount')),
            [
                (Transaction.Type.STARTING_POOL, STARTING_POOL),
                (Transaction.Type.BET, -101),
                (Transaction.Type.WIN, 252),
            ],
        )

    def test_double_debits_the_additional_stake_and_active_table_cannot_be_left(self):
        self.open_table(seed=4)
        self.client.post(reverse('blackjack-bet'), {'amount': 100}, format='json')

        leave = self.client.post(reverse('blackjack-leave'))
        self.assertEqual(leave.status_code, status.HTTP_409_CONFLICT)

        doubled = self.client.post(
            reverse('blackjack-action', kwargs={'action': 'double'}),
            {'hand': 0},
            format='json',
        )

        self.assertEqual(doubled.status_code, status.HTTP_200_OK)
        self.assertEqual(doubled.data['hands']['3'][0]['bet'], 200)
        self.assertEqual(
            list(self.wallet.transactions.values_list('type', 'amount'))[:3],
            [
                (Transaction.Type.STARTING_POOL, STARTING_POOL),
                (Transaction.Type.BET, -100),
                (Transaction.Type.BET, -100),
            ],
        )
        self.wallet.refresh_from_db()
        self.assertEqual(doubled.data['balance'], self.wallet.balance)

    def test_hit_does_not_debit_an_additional_stake(self):
        self.open_table(seed=4)
        self.client.post(reverse('blackjack-bet'), {'amount': 100}, format='json')

        response = self.client.post(
            reverse('blackjack-action', kwargs={'action': 'hit'}),
            {'hand': 0},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['hands']['3'][0]['cards']), 3)
        self.assertEqual(
            list(self.wallet.transactions.values_list('type', 'amount'))[:2],
            [
                (Transaction.Type.STARTING_POOL, STARTING_POOL),
                (Transaction.Type.BET, -100),
            ],
        )

    def test_split_debits_a_second_stake_and_plays_both_hands(self):
        self.open_table(seed=15)
        self.client.post(reverse('blackjack-bet'), {'amount': 100}, format='json')

        split = self.client.post(
            reverse('blackjack-action', kwargs={'action': 'split'}),
            {'hand': 0},
            format='json',
        )

        self.assertEqual(split.status_code, status.HTTP_200_OK)
        self.assertEqual(len(split.data['hands']['3']), 2)
        self.assertEqual(split.data['balance'], STARTING_POOL - 200)

        self.client.post(
            reverse('blackjack-action', kwargs={'action': 'stand'}),
            {'hand': 0},
            format='json',
        )
        settled = self.client.post(
            reverse('blackjack-action', kwargs={'action': 'stand'}),
            {'hand': 1},
            format='json',
        )

        self.assertEqual(settled.status_code, status.HTTP_200_OK)
        self.assertEqual(settled.data['phase'], 'settled')
        self.assertEqual(
            list(self.wallet.transactions.values_list('type', 'amount'))[:3],
            [
                (Transaction.Type.STARTING_POOL, STARTING_POOL),
                (Transaction.Type.BET, -100),
                (Transaction.Type.BET, -100),
            ],
        )
        self.wallet.refresh_from_db()
        self.assertEqual(settled.data['balance'], self.wallet.balance)

    def test_failed_double_does_not_leave_a_partial_debit(self):
        self.open_table(seed=4)
        self.client.post(reverse('blackjack-bet'), {'amount': 100}, format='json')
        debit(self.wallet, Transaction.Type.BET, STARTING_POOL - 150, 'test balance')
        transactions_before = self.wallet.transactions.count()

        response = self.client.post(
            reverse('blackjack-action', kwargs={'action': 'double'}),
            {'hand': 0},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('hand', response.data)
        self.assertEqual(self.client.get(self.table_url).data['phase'], 'player_turns')
        self.assertEqual(self.wallet.transactions.count(), transactions_before)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 50)

    def test_insufficient_balance_leaves_bet_and_ledger_unchanged(self):
        self.open_table()
        debit(self.wallet, Transaction.Type.BET, STARTING_POOL - 50, 'test balance')
        transactions_before = self.wallet.transactions.count()

        response = self.client.post(reverse('blackjack-bet'), {'amount': 100}, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('amount', response.data)
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, 50)
        self.assertEqual(self.wallet.transactions.count(), transactions_before)
        self.assertEqual(self.client.get(self.table_url).data['phase'], 'betting')

    def test_leave_removes_a_settled_table(self):
        self.open_table(seed=4)
        self.client.post(reverse('blackjack-bet'), {'amount': 100}, format='json')
        self.client.post(reverse('blackjack-action', kwargs={'action': 'stand'}), {'hand': 0}, format='json')

        response = self.client.post(reverse('blackjack-leave'))

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self.client.get(self.table_url).status_code, status.HTTP_404_NOT_FOUND)
