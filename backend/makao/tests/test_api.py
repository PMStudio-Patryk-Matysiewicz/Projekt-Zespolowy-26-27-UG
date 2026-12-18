from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from games.models import GameSession
from wallet.models import Transaction
from wallet.services import STARTING_POOL

from .helpers import make_player, rig_game, start_player_first
from .test_services import BOT_STUCK, VIEW_KEYS, balance

GAME = reverse('makao-game')
PLAY = reverse('makao-play')
DRAW = reverse('makao-draw')
WAIT = reverse('makao-wait')
LEAVE = reverse('makao-leave')
HISTORY = reverse('history')


class MakaoApiTestCase(APITestCase):
    def setUp(self):
        self.user = make_player()
        self.client.force_authenticate(self.user)

    def start(self, **data):
        return self.client.post(GAME, {'fee': 100, **data}, format='json')


class AuthenticationTests(APITestCase):
    def test_every_endpoint_needs_a_login(self):
        for method, url in [('get', GAME), ('post', GAME), ('post', PLAY), ('post', DRAW), ('post', WAIT), ('post', LEAVE)]:
            with self.subTest(method=method, url=url):
                response = getattr(self.client, method)(url, {}, format='json')
                self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class StartApiTests(MakaoApiTestCase):
    def test_no_game_gives_404(self):
        response = self.client.get(GAME)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.json(), {'detail': 'No open makao game.'})

    def test_start_returns_the_game(self):
        response = self.start(bot_count=2, difficulty='medium')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        body = response.json()
        self.assertEqual(set(body), VIEW_KEYS)
        self.assertEqual((body['fee'], body['pool'], body['bot_difficulty']), (100, 300, 'medium'))
        self.assertEqual(body['balance'], STARTING_POOL - 100)
        self.assertEqual(self.client.get(GAME).json()['id'], body['id'])

    def test_defaults_are_one_easy_bot(self):
        body = self.start().json()
        self.assertEqual((len(body['players']), body['bot_difficulty']), (2, 'easy'))

    def test_invalid_start_is_a_400_with_the_field(self):
        for data, field in [
            ({'fee': 99}, 'fee'), ({'fee': 1001}, 'fee'), ({'fee': 'abc'}, 'fee'), ({}, 'fee'),
            ({'bot_count': 0}, 'bot_count'), ({'bot_count': 4}, 'bot_count'),
            ({'difficulty': 'impossible'}, 'difficulty'),
        ]:
            with self.subTest(data=data):
                payload = data if field == 'fee' else {'fee': 100, **data}
                response = self.client.post(GAME, payload, format='json')
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn(field, response.json())
        self.assertEqual(balance(self.user), STARTING_POOL)

    def test_second_start_is_a_409(self):
        self.start()
        response = self.start()
        self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)

    def test_too_few_chips(self):
        self.user.wallet.balance = 50
        self.user.wallet.save()
        response = self.start()
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.json(), {'fee': ['Za mało żetonów.']})


class MoveApiTests(MakaoApiTestCase):
    def setUp(self):
        super().setUp()
        start_player_first(self.user)

    def test_play_returns_the_updated_game(self):
        rig_game(self.user, {'player': ['5D', '9S', '8S'], 'bot-1': BOT_STUCK}, '5H', pile=['2C'])
        response = self.client.post(PLAY, {'cards': ['5D']}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        body = response.json()
        self.assertEqual(body['hand'], ['9S', '8S'])
        self.assertEqual(body['top'], '5D')
        self.assertEqual(body['turn'], 'player')

    def test_an_illegal_play_is_a_400(self):
        rig_game(self.user, {'player': ['6D', '9S', '8S'], 'bot-1': BOT_STUCK}, '5H')
        for data in ({'cards': ['6D']}, {'cards': ['7C']}, {'cards': []}, {'cards': ['6D'], 'makao': 'maybe'}, {}):
            with self.subTest(data=data):
                response = self.client.post(PLAY, data, format='json')
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_a_jack_needs_a_demand(self):
        rig_game(self.user, {'player': ['JH', '9S', '8S'], 'bot-1': BOT_STUCK}, '5H')
        response = self.client.post(PLAY, {'cards': ['JH']}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        response = self.client.post(PLAY, {'cards': ['JH'], 'demand': '7'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_forgetting_makao_costs_cards(self):
        rig_game(self.user, {'player': ['5D', '9S'], 'bot-1': BOT_STUCK}, '5H')
        body = self.client.post(PLAY, {'cards': ['5D']}, format='json').json()
        self.assertEqual(len(body['hand']), 6)

    def test_draw(self):
        rig_game(self.user, {'player': ['6D', '9S'], 'bot-1': BOT_STUCK}, '5H', pile=['2C', '3C'])
        body = self.client.post(DRAW).json()
        self.assertEqual(body['hand'], ['6D', '9S', '2C'])

    def test_wait_without_a_four_is_a_400(self):
        self.assertEqual(self.client.post(WAIT).status_code, status.HTTP_400_BAD_REQUEST)

    def test_winning_pays_the_pool_and_the_game_stays_readable(self):
        rig_game(self.user, {'player': ['5D'], 'bot-1': BOT_STUCK}, '5H')
        body = self.client.post(PLAY, {'cards': ['5D']}, format='json').json()
        self.assertEqual((body['phase'], body['winner']), ('finished', 'player'))
        self.assertEqual(body['result'], {'won': True, 'payout': 200, 'net': 100})
        self.assertEqual(body['balance'], STARTING_POOL + 100)
        self.assertEqual(self.client.get(GAME).json()['phase'], 'finished')
        for url in (PLAY, DRAW, WAIT):
            response = self.client.post(url, {'cards': ['5D']}, format='json')
            self.assertEqual(response.status_code, status.HTTP_409_CONFLICT)
        self.assertEqual(Transaction.objects.filter(type='win').count(), 1)

    def test_moves_without_a_game_give_404(self):
        self.client.post(LEAVE)
        for url in (PLAY, DRAW, WAIT):
            response = self.client.post(url, {'cards': ['5D']}, format='json')
            self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class LeaveApiTests(MakaoApiTestCase):
    def test_leave_closes_the_game_and_keeps_the_history(self):
        start_player_first(self.user)
        self.assertEqual(self.client.post(LEAVE).status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(self.client.get(GAME).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(GameSession.objects.get().status, 'abandoned')
        entry = self.client.get(HISTORY, {'game': 'makao'}).json()['results'][0]
        self.assertEqual((entry['game'], entry['stake'], entry['payout'], entry['result']), ('makao', 100, 0, 'loss'))

    def test_leave_without_a_game_is_a_404(self):
        self.assertEqual(self.client.post(LEAVE).status_code, status.HTTP_404_NOT_FOUND)


class HistoryApiTests(MakaoApiTestCase):
    def test_makao_shows_up_next_to_the_other_games(self):
        start_player_first(self.user)
        rig_game(self.user, {'player': ['5D'], 'bot-1': BOT_STUCK}, '5H')
        self.client.post(PLAY, {'cards': ['5D']}, format='json')
        body = self.client.get(HISTORY).json()
        self.assertEqual([e['game'] for e in body['results']], ['makao'])
        self.assertEqual(body['results'][0]['details']['round_no'], 1)
        self.assertEqual((body['summary']['games'], body['summary']['wins'], body['summary']['net']), (1, 1, 100))
        self.assertEqual(self.client.get(HISTORY, {'game': 'blackjack'}).json()['count'], 0)
        self.assertEqual(self.client.get(HISTORY, {'game': 'chess'}).status_code, status.HTTP_400_BAD_REQUEST)
