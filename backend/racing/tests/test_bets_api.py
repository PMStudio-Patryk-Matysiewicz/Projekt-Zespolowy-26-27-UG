from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from racing.models import Bet, Race, RaceEntry
from racing.services import MAX_BET, MIN_BET, create_race
from racing.tests.test_api import RacingApiTestCase, bets_url, detail_url, run_url
from wallet.models import Transaction
from wallet.services import STARTING_POOL, debit, open_wallet

User = get_user_model()

BET_KEYS = {'id', 'bet_type', 'entry', 'amount', 'odds', 'status', 'payout', 'created_at'}


class BetTestCase(RacingApiTestCase):
    def setUp(self):
        super().setUp()
        self.fast_odds()
        self.race = create_race(self.user, seed=11)
        self.entry = self.race.entries.order_by('lane').first()

    def bet(self, amount=100, bet_type='win', entry=None, race=None):
        entry = entry or self.entry
        race = race or self.race
        return self.client.post(bets_url(race.pk), {'bet_type': bet_type, 'entry': entry.pk, 'amount': amount}, format='json')

    def balance(self):
        self.user.wallet.refresh_from_db()
        return self.user.wallet.balance


class PlaceBetApiTests(BetTestCase):
    def test_a_win_bet_is_stored_and_the_stake_leaves_the_wallet(self):
        response = self.bet(100, 'win')

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(set(body), BET_KEYS | {'balance'})
        self.assertEqual((body['bet_type'], body['entry'], body['amount']), ('win', self.entry.pk, 100))
        self.assertEqual((body['status'], body['payout']), ('pending', None))
        self.assertEqual(body['odds'], float(self.entry.win_odds))
        self.assertEqual(body['balance'], STARTING_POOL - 100)
        self.assertEqual(self.balance(), STARTING_POOL - 100)

    def test_a_place_bet_uses_the_place_odds(self):
        body = self.bet(100, 'place').json()

        self.assertEqual(body['odds'], float(self.entry.place_odds))

    def test_the_stake_is_a_bet_transaction_linked_to_the_bet(self):
        bet_id = self.bet(250).json()['id']

        entry = Transaction.objects.get(bet_id=bet_id)
        self.assertEqual((entry.type, entry.amount, entry.balance_after), ('bet', -250, STARTING_POOL - 250))
        self.assertIsNone(entry.game_round)

    def test_the_bet_keeps_the_odds_it_was_placed_at(self):
        bet_id = self.bet(100).json()['id']
        RaceEntry.objects.filter(pk=self.entry.pk).update(win_odds=99)

        self.assertEqual(Bet.objects.get(pk=bet_id).odds_at_bet, self.entry.win_odds)

    def test_a_race_takes_several_bets(self):
        self.bet(100, 'win')
        self.bet(50, 'place')
        self.bet(30, 'win', entry=self.race.entries.order_by('lane').last())

        self.assertEqual(self.race.bets.count(), 3)
        self.assertEqual(self.balance(), STARTING_POOL - 180)

    def test_the_race_lists_its_bets(self):
        bet_id = self.bet(100).json()['id']

        bets = self.client.get(detail_url(self.race.pk)).json()['bets']

        self.assertEqual([bet['id'] for bet in bets], [bet_id])
        self.assertEqual(set(bets[0]), BET_KEYS)

    def test_the_stake_limits_are_inclusive(self):
        self.assertEqual(self.bet(MIN_BET).status_code, 201)
        self.assertEqual(self.bet(MAX_BET).status_code, 201)

    def test_a_stake_outside_the_limits_is_a_400_and_costs_nothing(self):
        for amount in (0, -5, MIN_BET - 1, MAX_BET + 1):
            with self.subTest(amount=amount):
                response = self.bet(amount)

                self.assertEqual(response.status_code, 400)
                self.assertIn('amount', response.json())
        self.assertEqual(self.race.bets.count(), 0)
        self.assertEqual(self.balance(), STARTING_POOL)

    def test_a_stake_above_the_balance_is_refused_and_nothing_is_stored(self):
        debit(self.user.wallet, Transaction.Type.BET, STARTING_POOL - 50, 'test')

        response = self.bet(100)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {'amount': ['Za mało żetonów.']})
        self.assertEqual(self.race.bets.count(), 0)
        self.assertEqual(self.balance(), 50)

    def test_the_whole_balance_can_be_staked_when_it_fits_the_limits(self):
        debit(self.user.wallet, Transaction.Type.BET, STARTING_POOL - 40, 'test')

        self.assertEqual(self.bet(40).status_code, 201)
        self.assertEqual(self.balance(), 0)

    def test_bad_requests_are_400s(self):
        other = create_race(self.user, seed=12).entries.first()
        cases = {
            'unknown bet type': ({'bet_type': 'exacta', 'entry': self.entry.pk, 'amount': 100}, 'bet_type'),
            'missing type': ({'entry': self.entry.pk, 'amount': 100}, 'bet_type'),
            'missing entry': ({'bet_type': 'win', 'amount': 100}, 'entry'),
            'missing amount': ({'bet_type': 'win', 'entry': self.entry.pk}, 'amount'),
            'amount not a number': ({'bet_type': 'win', 'entry': self.entry.pk, 'amount': 'lots'}, 'amount'),
            'horse not in this race': ({'bet_type': 'win', 'entry': other.pk, 'amount': 100}, 'entry'),
            'no such entry': ({'bet_type': 'win', 'entry': 999999, 'amount': 100}, 'entry'),
        }
        for name, (payload, field) in cases.items():
            with self.subTest(name):
                response = self.client.post(bets_url(self.race.pk), payload, format='json')

                self.assertEqual(response.status_code, 400)
                self.assertIn(field, response.json())
        self.assertEqual(self.race.bets.count(), 0)
        self.assertEqual(self.balance(), STARTING_POOL)

    def test_an_unknown_race_is_a_404(self):
        self.assertEqual(self.client.post(bets_url(99999), {'bet_type': 'win', 'entry': 1, 'amount': 100}).status_code, 404)

    def test_another_players_race_is_a_404_and_costs_nothing(self):
        other = User.objects.create_user(username='other', email='other@example.com', password='x-Pass-12345')
        open_wallet(other)
        foreign = create_race(other, seed=13)

        response = self.bet(100, entry=foreign.entries.first(), race=foreign)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(foreign.bets.count(), 0)
        self.assertEqual(self.balance(), STARTING_POOL)

    def test_a_race_that_was_run_takes_no_more_bets(self):
        self.client.post(run_url(self.race.pk))

        response = self.bet(100)

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {'detail': 'This race has already been run.'})
        self.assertEqual(self.race.bets.count(), 0)


class RunRaceApiTests(BetTestCase):
    def test_running_stores_the_result_the_events_and_the_trajectory(self):
        response = self.client.post(run_url(self.race.pk))

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body['status'], 'finished')
        self.assertIsNotNone(body['finished_at'])
        self.assertTrue(body['trajectory'])
        positions = sorted(e['final_position'] for e in body['entries'] if e['status'] == 'finished')
        self.assertEqual(positions, list(range(1, len(positions) + 1)))
        for entry in body['entries']:
            self.assertIn(entry['status'], {'finished', 'dnf'})
            if entry['status'] == 'finished':
                self.assertGreater(entry['finish_time'], 0)
            else:
                self.assertEqual((entry['final_position'], entry['finish_time']), (None, None))
        self.assertEqual(self.client.get(detail_url(self.race.pk)).json(), body)

    def test_the_seed_still_stays_hidden(self):
        body = self.client.post(run_url(self.race.pk)).json()

        self.assertNotIn('seed', body)

    def test_the_same_seed_gives_the_same_result(self):
        first = create_race(self.user, seed=77)
        second = create_race(self.user, seed=77)

        a = self.client.post(run_url(first.pk)).json()
        b = self.client.post(run_url(second.pk)).json()

        def outcome(body):
            return [(e['lane'], e['status'], e['final_position'], e['finish_time']) for e in body['entries']]

        def events(body):
            lanes = {entry['id']: entry['lane'] for entry in body['entries']}
            return [(e['tick'], lanes[e['entry']], e['type'], e['effect']) for e in body['events']]

        self.assertEqual(outcome(a), outcome(b))
        self.assertEqual(a['trajectory'], b['trajectory'])
        self.assertEqual(events(a), events(b))

    def test_a_race_without_bets_can_be_run(self):
        response = self.client.post(run_url(self.race.pk))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['bets'], [])
        self.assertEqual(self.balance(), STARTING_POOL)

    def test_a_second_run_is_a_409_and_changes_nothing(self):
        first = self.client.post(run_url(self.race.pk)).json()

        second = self.client.post(run_url(self.race.pk))

        self.assertEqual(second.status_code, 409)
        self.assertEqual(second.json(), {'detail': 'This race has already been run.'})
        self.assertEqual(self.client.get(detail_url(self.race.pk)).json(), first)

    def test_an_unknown_race_is_a_404(self):
        self.assertEqual(self.client.post(run_url(99999)).status_code, 404)

    def test_another_players_race_is_a_404_and_stays_open(self):
        other = User.objects.create_user(username='other', email='other@example.com', password='x-Pass-12345')
        foreign = create_race(other, seed=14)

        self.assertEqual(self.client.post(run_url(foreign.pk)).status_code, 404)

        foreign.refresh_from_db()
        self.assertEqual(foreign.status, Race.Status.OPEN)


class BetAuthTests(APITestCase):
    def test_bets_are_visible_only_through_their_own_race(self):
        owner = User.objects.create_user(username='owner', email='owner@example.com', password='x-Pass-12345')
        open_wallet(owner)
        race = create_race(owner, seed=15)
        self.client.force_authenticate(owner)
        self.client.post(bets_url(race.pk), {'bet_type': 'win', 'entry': race.entries.first().pk, 'amount': 100}, format='json')
        stranger = User.objects.create_user(username='stranger', email='stranger@example.com', password='x-Pass-12345')
        self.client.force_authenticate(stranger)

        self.assertEqual(self.client.get(detail_url(race.pk)).status_code, 404)
