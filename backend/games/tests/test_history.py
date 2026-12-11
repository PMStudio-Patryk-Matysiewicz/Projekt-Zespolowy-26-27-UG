from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from accounts.models import User
from games.models import GameRound, GameSession
from racing.models import Bet, BetSelection, Horse, Race, RaceEntry

URL = reverse('history')
PASSWORD = 'Zaq12wsx!'
T0 = timezone.now() - timedelta(days=1)


def make_user(username='gracz'):
    return User.objects.create_user(username, f'{username}@example.com', PASSWORD)


def at(minutes):
    return T0 + timedelta(minutes=minutes)


def blackjack_round(user, minutes, stake, payout, result):
    session = GameSession.objects.filter(user=user, game_type=GameSession.GameType.BLACKJACK).first()
    if session is None:
        session = GameSession.objects.create(user=user, game_type=GameSession.GameType.BLACKJACK, player_seat=3)
    round_no = session.rounds.count() + 1
    return GameRound.objects.create(
        game_session=session, round_no=round_no, stake=stake, payout=payout, result=result, finished_at=at(minutes),
    )


def race_bet(user, minutes, amount, status, payout, bet_type=Bet.Type.WIN, odds='3.50'):
    race = Race.objects.create(
        user=user, seed=minutes, distance=1200, track_condition='dry',
        status=Race.Status.FINISHED if status != Bet.Status.PENDING else Race.Status.OPEN,
        finished_at=at(minutes) if status != Bet.Status.PENDING else None,
    )
    horse = Horse.objects.order_by('id').first()
    entry = RaceEntry.objects.create(race=race, horse=horse, lane=1)
    bet = Bet.objects.create(
        user=user, race=race, bet_type=bet_type, amount=amount, odds_at_bet=Decimal(odds), status=status, payout=payout,
    )
    BetSelection.objects.create(bet=bet, race_entry=entry)
    return bet


class HistoryApiTests(APITestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_authenticate(self.user)

    def get(self, **params):
        response = self.client.get(URL, params)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def test_needs_a_login(self):
        self.client.force_authenticate(None)

        self.assertEqual(self.client.get(URL).status_code, 403)

    def test_empty_history(self):
        body = self.get()

        self.assertEqual((body['count'], body['results'], body['next'], body['previous']), (0, [], None, None))
        self.assertEqual(body['summary'], {'games': 0, 'wins': 0, 'win_rate': 0.0, 'staked': 0, 'paid_out': 0, 'net': 0})

    def test_rounds_and_bets_are_listed_newest_first(self):
        first = blackjack_round(self.user, 1, 100, 200, GameRound.Result.WIN)
        bet = race_bet(self.user, 2, 50, Bet.Status.LOST, 0)
        last = blackjack_round(self.user, 3, 100, 250, GameRound.Result.BLACKJACK)

        results = self.get()['results']

        self.assertEqual([(r['game'], r['id']) for r in results], [
            ('blackjack', last.pk), ('racing', bet.pk), ('blackjack', first.pk),
        ])

    def test_an_entry_has_the_common_fields_and_game_details(self):
        game_round = blackjack_round(self.user, 1, 200, 400, GameRound.Result.WIN)
        bet = race_bet(self.user, 2, 50, Bet.Status.WON, 175, bet_type=Bet.Type.PLACE, odds='3.50')

        racing, blackjack = self.get()['results']

        self.assertEqual(
            {k: racing[k] for k in ('game', 'stake', 'payout', 'result')},
            {'game': 'racing', 'stake': 50, 'payout': 175, 'result': 'win'},
        )
        self.assertEqual(racing['details'], {
            'race_id': bet.race_id, 'bet_type': 'place', 'horse': Horse.objects.order_by('id').first().name, 'odds': 3.5,
        })
        self.assertEqual(
            {k: blackjack[k] for k in ('game', 'stake', 'payout', 'result')},
            {'game': 'blackjack', 'stake': 200, 'payout': 400, 'result': 'win'},
        )
        self.assertEqual(blackjack['details'], {'session_id': game_round.game_session_id, 'round_no': 1})
        self.assertIsNotNone(blackjack['played_at'])

    def test_unsettled_rounds_and_pending_bets_are_left_out(self):
        session = GameSession.objects.create(user=self.user, game_type=GameSession.GameType.BLACKJACK, player_seat=1)
        GameRound.objects.create(game_session=session, round_no=1, stake=100)
        race_bet(self.user, 1, 50, Bet.Status.PENDING, None)

        self.assertEqual(self.get()['count'], 0)

    def test_other_players_games_are_not_shown(self):
        other = make_user('inny')
        blackjack_round(other, 1, 100, 200, GameRound.Result.WIN)
        race_bet(other, 2, 50, Bet.Status.WON, 100)

        body = self.get()

        self.assertEqual((body['count'], body['summary']['games']), (0, 0))

    def test_summary_counts_games_wins_and_the_net_result(self):
        blackjack_round(self.user, 1, 100, 200, GameRound.Result.WIN)
        blackjack_round(self.user, 2, 100, 250, GameRound.Result.BLACKJACK)
        blackjack_round(self.user, 3, 200, 0, GameRound.Result.LOSS)
        blackjack_round(self.user, 4, 100, 100, GameRound.Result.PUSH)
        race_bet(self.user, 5, 50, Bet.Status.WON, 175)
        race_bet(self.user, 6, 50, Bet.Status.LOST, 0)

        summary = self.get()['summary']

        self.assertEqual(summary, {
            'games': 6, 'wins': 3, 'win_rate': 0.5, 'staked': 600, 'paid_out': 725, 'net': 125,
        })

    def test_filter_by_game_limits_the_list_and_the_summary(self):
        blackjack_round(self.user, 1, 100, 200, GameRound.Result.WIN)
        race_bet(self.user, 2, 50, Bet.Status.LOST, 0)

        racing = self.get(game='racing')
        blackjack = self.get(game='blackjack')

        self.assertEqual([r['game'] for r in racing['results']], ['racing'])
        self.assertEqual((racing['summary']['games'], racing['summary']['net']), (1, -50))
        self.assertEqual([r['game'] for r in blackjack['results']], ['blackjack'])
        self.assertEqual((blackjack['summary']['games'], blackjack['summary']['net']), (1, 100))

    def test_an_unknown_game_is_rejected(self):
        response = self.client.get(URL, {'game': 'makao'})

        self.assertEqual(response.status_code, 400)
        self.assertIn('game', response.json())

    def test_the_list_is_paginated_and_the_summary_covers_every_page(self):
        for minute in range(15):
            blackjack_round(self.user, minute, 10, 20, GameRound.Result.WIN)
        for minute in range(15, 25):
            race_bet(self.user, minute, 10, Bet.Status.LOST, 0)

        first = self.get()
        second = self.get(page=2)
        small = self.get(page_size=5, page=5)

        self.assertEqual((first['count'], len(first['results']), len(second['results'])), (25, 20, 5))
        self.assertIsNotNone(first['next'])
        self.assertIsNone(second['next'])
        self.assertEqual(first['summary']['games'], 25)
        self.assertEqual(second['results'][-1]['game'], 'blackjack')
        self.assertEqual(len(small['results']), 5)
        ids = [(r['game'], r['id']) for r in first['results'] + second['results']]
        self.assertEqual(len(set(ids)), 25)

    def test_appears_in_the_openapi_schema(self):
        schema = self.client.get('/api/schema/', {'format': 'json'}).json()

        operation = schema['paths']['/api/history']['get']
        self.assertEqual({p['name'] for p in operation['parameters']}, {'game', 'page', 'page_size'})
