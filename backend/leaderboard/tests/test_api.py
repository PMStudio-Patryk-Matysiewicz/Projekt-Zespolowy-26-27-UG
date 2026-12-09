from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from leaderboard.services import TOP_LIMIT
from wallet.models import Transaction
from wallet.services import STARTING_POOL, open_wallet, post_transaction

PASSWORD = 'Zaq12wsx!'


def make_player(username, balance=STARTING_POOL, display_name='', **extra):
    """A player whose wallet holds `balance` chips."""
    user = User.objects.create_user(username, f'{username}@example.com', PASSWORD, display_name=display_name, **extra)
    wallet = open_wallet(user)
    if balance != STARTING_POOL:
        post_transaction(wallet, Transaction.Type.WIN, balance - STARTING_POOL, 'test')
    return user


class LeaderboardApiTests(APITestCase):
    url = reverse('leaderboard')

    def test_is_public(self):
        make_player('gracz')

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_empty_list_when_nobody_has_a_wallet(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])

    def test_players_are_ranked_by_balance_descending(self):
        make_player('srodek', balance=8000)
        make_player('ostatni', balance=1200)
        make_player('lider', balance=15000)

        response = self.client.get(self.url)

        self.assertEqual(
            [(row['rank'], row['display_name'], row['balance']) for row in response.data],
            [(1, 'lider', 15000), (2, 'srodek', 8000), (3, 'ostatni', 1200)],
        )

    def test_row_has_exactly_the_documented_fields(self):
        make_player('gracz')

        row = self.client.get(self.url).data[0]

        self.assertEqual(set(row), {'rank', 'display_name', 'balance', 'is_current_player'})

    def test_shows_display_name_and_falls_back_to_username(self):
        make_player('ania', balance=9000, display_name='Ania Kowalska')
        make_player('bez_nazwy', balance=7000)

        names = [row['display_name'] for row in self.client.get(self.url).data]

        self.assertEqual(names, ['Ania Kowalska', 'bez_nazwy'])

    def test_returns_only_the_top_twenty(self):
        for number in range(TOP_LIMIT + 5):
            make_player(f'gracz{number:02d}', balance=1000 + number * 10)

        response = self.client.get(self.url)

        self.assertEqual(len(response.data), TOP_LIMIT)
        self.assertEqual(response.data[0]['display_name'], f'gracz{TOP_LIMIT + 4:02d}')
        self.assertEqual(response.data[-1]['rank'], TOP_LIMIT)
        self.assertEqual(response.data[-1]['balance'], 1000 + 5 * 10)

    def test_equal_balances_keep_the_order_of_account_creation(self):
        make_player('pierwszy', balance=5000)
        make_player('drugi', balance=5000)
        make_player('trzeci', balance=5000)

        names = [row['display_name'] for row in self.client.get(self.url).data]

        self.assertEqual(names, ['pierwszy', 'drugi', 'trzeci'])

    def test_inactive_accounts_are_left_out(self):
        make_player('aktywny', balance=3000)
        make_player('zablokowany', balance=99000, is_active=False)

        names = [row['display_name'] for row in self.client.get(self.url).data]

        self.assertEqual(names, ['aktywny'])

    def test_user_without_a_wallet_is_not_listed(self):
        make_player('gracz')
        User.objects.create_user('bez_portfela', 'bp@example.com', PASSWORD)

        names = [row['display_name'] for row in self.client.get(self.url).data]

        self.assertEqual(names, ['gracz'])

    def test_marks_only_the_logged_in_player(self):
        make_player('lider', balance=9000)
        me = make_player('ja', balance=4000)
        make_player('ostatni', balance=1000)
        self.client.force_authenticate(me)

        response = self.client.get(self.url)

        self.assertEqual(
            [(row['display_name'], row['is_current_player']) for row in response.data],
            [('lider', False), ('ja', True), ('ostatni', False)],
        )

    def test_nobody_is_marked_for_a_visitor(self):
        make_player('lider', balance=9000)
        make_player('drugi', balance=4000)

        self.assertFalse(any(row['is_current_player'] for row in self.client.get(self.url).data))

    def test_logged_in_player_outside_the_top_is_not_added(self):
        for number in range(TOP_LIMIT):
            make_player(f'gracz{number:02d}', balance=5000 + number)
        me = make_player('ja', balance=100)
        self.client.force_authenticate(me)

        response = self.client.get(self.url)

        self.assertEqual(len(response.data), TOP_LIMIT)
        self.assertFalse(any(row['is_current_player'] for row in response.data))

    def test_uses_one_query_regardless_of_the_number_of_players(self):
        for number in range(TOP_LIMIT):
            make_player(f'gracz{number:02d}', balance=2000 + number)

        with self.assertNumQueries(1):
            self.client.get(self.url)

    def test_only_get_is_allowed(self):
        for method in (self.client.post, self.client.put, self.client.patch, self.client.delete):
            self.assertEqual(method(self.url).status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_appears_in_the_openapi_schema(self):
        response = self.client.get('/api/schema/', HTTP_ACCEPT='application/vnd.oai.openapi+json')

        operation = response.json()['paths']['/api/leaderboard']['get']
        self.assertEqual(operation['tags'], ['leaderboard'])
