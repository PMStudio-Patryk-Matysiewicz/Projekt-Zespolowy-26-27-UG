from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from blackjack.services import open_table
from blackjack.tests.test_moves import DOUBLE_ON_11, HIT_TO_21, STAND_ON_20
from blackjack.tests.test_services import TABLE_KEYS, balance, make_player, stack_shoe
from games.models import GameSession
from wallet.models import Transaction
from wallet.services import STARTING_POOL, debit

TABLE = reverse('blackjack-table')
BET = reverse('blackjack-bet')
LEAVE = reverse('blackjack-leave')


def action_url(name):
    return reverse('blackjack-action', kwargs={'action': name})


class BlackjackApiTestCase(APITestCase):
    def setUp(self):
        self.user = make_player()
        self.client.force_authenticate(self.user)

    def open(self, seat=3):
        return self.client.post(TABLE, {'seat': seat}, format='json')

    def deal(self, cards, amount=100):
        """Open a table, put the cards on top of the shoe and bet."""
        session = open_table(self.user, 3)
        stack_shoe(session, cards)
        return self.client.post(BET, {'amount': amount}, format='json')


class AuthenticationTests(APITestCase):
    def test_every_endpoint_needs_a_login(self):
        for method, url in [
            ('get', TABLE), ('post', TABLE), ('post', BET), ('post', LEAVE),
            ('post', action_url('hit')), ('post', action_url('stand')),
            ('post', action_url('double')), ('post', action_url('split')),
        ]:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, {}, format='json')
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class OpenTableApiTests(BlackjackApiTestCase):
    def test_no_table_gives_404(self):
        response = self.client.get(TABLE)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {'detail': 'No open blackjack table.'})

    def test_opens_a_table_in_the_betting_phase(self):
        response = self.open(4)

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(set(body), TABLE_KEYS)
        self.assertEqual((body['seat'], body['phase'], body['round_no'], body['seats']), (4, 'betting', 0, ['4']))
        self.assertEqual((body['min_bet'], body['max_bet'], body['balance']), (10, 1000, STARTING_POOL))
        self.assertEqual((body['actions'], body['turn'], body['hands']), ([], None, {}))
        self.assertEqual(body['dealer'], {'cards': [], 'total': 0})
        self.assertEqual(body['shoe'], {'remaining': 312, 'reshuffled': False})

    def test_the_table_survives_a_page_refresh(self):
        opened = self.open().json()

        again = self.client.get(TABLE)

        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json(), opened)

    def test_a_seat_outside_1_to_5_or_missing_is_rejected(self):
        for payload in [{'seat': 0}, {'seat': 6}, {'seat': 'x'}, {}]:
            with self.subTest(payload=payload):
                response = self.client.post(TABLE, payload, format='json')
                self.assertEqual(response.status_code, 400)
                self.assertIn('seat', response.json())
        self.assertFalse(GameSession.objects.exists())

    def test_a_second_table_is_a_conflict(self):
        self.open()

        response = self.open(2)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {'detail': 'A blackjack table is already open.'})

    def test_another_players_table_is_not_visible(self):
        self.open()
        self.client.force_authenticate(make_player('drugi'))

        self.assertEqual(self.client.get(TABLE).status_code, 404)


class BetApiTests(BlackjackApiTestCase):
    def test_a_bet_takes_the_stake_and_deals_the_round(self):
        self.open()

        response = self.client.post(BET, {'amount': 100}, format='json')

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual((body['phase'], body['round_no'], body['balance']), ('player_turns', 1, STARTING_POOL - 100))
        self.assertEqual(body['turn'], {'seat': '3', 'hand': 0})
        self.assertIn('hit', body['actions'])
        self.assertEqual(len(body['hands']['3'][0]['cards']), 2)
        self.assertEqual(Transaction.objects.filter(type='bet').count(), 1)

    def test_the_hole_card_is_hidden_during_the_round(self):
        self.deal(HIT_TO_21)

        dealer = self.client.get(TABLE).json()['dealer']

        self.assertEqual(dealer['cards'], ['KS', None])
        self.assertEqual(dealer['total'], 10)

    def test_a_blackjack_on_the_deal_settles_at_once(self):
        response = self.deal(['AS', '9D', 'KH', '7C'])

        body = response.json()
        self.assertEqual(body['phase'], 'settled')
        self.assertEqual(body['hands']['3'][0]['result'], 'blackjack')
        self.assertEqual(body['hands']['3'][0]['payout'], 250)
        self.assertEqual(body['balance'], STARTING_POOL + 150)

    def test_an_amount_outside_the_limits_is_rejected(self):
        self.open()

        for amount in (9, 1001, 0, -5, 'x'):
            with self.subTest(amount=amount):
                response = self.client.post(BET, {'amount': amount}, format='json')
                self.assertEqual(response.status_code, 400)
                self.assertIn('amount', response.json())
        self.assertEqual(balance(self.user), STARTING_POOL)

    def test_too_few_chips_is_a_400_with_a_message(self):
        debit(self.user.wallet, Transaction.Type.BET, STARTING_POOL - 50, 'test')
        self.open()

        response = self.client.post(BET, {'amount': 100}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {'amount': ['Za mało żetonów.']})
        self.assertEqual(balance(self.user), 50)

    def test_no_table_gives_404(self):
        response = self.client.post(BET, {'amount': 100}, format='json')

        self.assertEqual(response.status_code, 404)

    def test_a_bet_during_a_round_is_a_conflict(self):
        self.deal(HIT_TO_21)

        response = self.client.post(BET, {'amount': 100}, format='json')

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {'detail': 'Finish the current round first.'})
        self.assertEqual(balance(self.user), STARTING_POOL - 100)


class ActionApiTests(BlackjackApiTestCase):
    def test_hit_updates_the_table_and_can_settle_the_round(self):
        self.deal(HIT_TO_21)

        response = self.client.post(action_url('hit'), {'hand': 0}, format='json')

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body['phase'], 'settled')
        self.assertEqual(body['dealer']['cards'], ['KS', '6D', '2C'])
        self.assertEqual(body['hands']['3'][0]['result'], 'win')
        self.assertEqual((body['actions'], body['turn']), ([], None))
        self.assertEqual(body['balance'], STARTING_POOL + 100)

    def test_stand_settles_and_the_next_round_can_start(self):
        self.deal(STAND_ON_20)

        settled = self.client.post(action_url('stand'), {'hand': 0}, format='json').json()
        self.assertEqual((settled['phase'], settled['balance']), ('settled', STARTING_POOL + 100))

        again = self.client.post(BET, {'amount': 10}, format='json')
        self.assertEqual((again.status_code, again.json()['round_no']), (200, 2))

    def test_double_returns_the_doubled_hand(self):
        self.deal(DOUBLE_ON_11)

        body = self.client.post(action_url('double'), {'hand': 0}, format='json').json()

        hand = body['hands']['3'][0]
        self.assertEqual((hand['doubled'], hand['bet'], hand['payout']), (True, 200, 400))
        self.assertEqual(body['balance'], STARTING_POOL + 200)

    def test_an_action_that_is_not_listed_is_a_400(self):
        self.deal(HIT_TO_21)  # 9 and 7 are not a pair

        response = self.client.post(action_url('split'), {'hand': 0}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertIn('hand', response.json())

    def test_a_hand_without_the_turn_is_a_400(self):
        self.deal(HIT_TO_21)

        response = self.client.post(action_url('hit'), {'hand': 1}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {'hand': ['This hand does not have the turn.']})

    def test_a_missing_or_negative_hand_is_a_400(self):
        self.deal(HIT_TO_21)

        for payload in [{}, {'hand': -1}, {'hand': 'x'}]:
            with self.subTest(payload=payload):
                response = self.client.post(action_url('hit'), payload, format='json')
                self.assertEqual(response.status_code, 400)

    def test_double_without_chips_is_a_400_and_the_hand_stays_playable(self):
        debit(self.user.wallet, Transaction.Type.BET, STARTING_POOL - 150, 'test')
        self.deal(DOUBLE_ON_11)

        response = self.client.post(action_url('double'), {'hand': 0}, format='json')

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {'hand': ['Za mało żetonów na ten ruch.']})
        table = self.client.get(TABLE).json()
        self.assertEqual((table['phase'], table['balance']), ('player_turns', 50))
        self.assertIn('stand', table['actions'])

    def test_an_unknown_action_is_not_a_route(self):
        self.open()

        response = self.client.post('/api/blackjack/table/surrender', {'hand': 0}, format='json')

        self.assertEqual(response.status_code, 404)

    def test_no_table_gives_404(self):
        response = self.client.post(action_url('hit'), {'hand': 0}, format='json')

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {'detail': 'No open blackjack table.'})


class LeaveApiTests(BlackjackApiTestCase):
    def test_leaving_between_rounds_closes_the_table(self):
        self.open()

        response = self.client.post(LEAVE)

        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get(TABLE).status_code, 404)
        self.assertEqual(GameSession.objects.get().status, 'finished')

    def test_leaving_during_a_round_is_a_conflict(self):
        self.deal(HIT_TO_21)

        response = self.client.post(LEAVE)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.client.get(TABLE).status_code, 200)

    def test_no_table_gives_404(self):
        self.assertEqual(self.client.post(LEAVE).status_code, 404)

    def test_a_new_table_can_be_opened_after_leaving(self):
        self.open()
        self.client.post(LEAVE)

        self.assertEqual(self.open(5).status_code, 201)


class SchemaTests(APITestCase):
    def test_the_generated_schema_has_the_contract_operations(self):
        schema = self.client.get('/api/schema/', {'format': 'json'}).json()

        operations = {
            (path, method): item['operationId']
            for path, methods in schema['paths'].items() if path.startswith('/api/blackjack/')
            for method, item in methods.items()
        }
        self.assertEqual(operations, {
            ('/api/blackjack/table', 'get'): 'blackjack_table_retrieve',
            ('/api/blackjack/table', 'post'): 'blackjack_table_open',
            ('/api/blackjack/table/bet', 'post'): 'blackjack_table_bet',
            ('/api/blackjack/table/leave', 'post'): 'blackjack_table_leave',
            ('/api/blackjack/table/{action}', 'post'): 'blackjack_table_action',
        })
        parameter = schema['paths']['/api/blackjack/table/{action}']['post']['parameters'][0]
        self.assertEqual(set(parameter['schema']['enum']), {'hit', 'stand', 'double', 'split'})
