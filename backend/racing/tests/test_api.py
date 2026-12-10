import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from game_engine.racing import TICK_SECONDS
from racing import services
from racing.models import Horse, Race, RaceEntry, RaceEvent
from racing.services import DISTANCES, create_race, place_bet
from wallet.services import open_wallet

User = get_user_model()
CREATE = reverse('racing-race-create')

RACE_KEYS = {
    'id', 'status', 'distance', 'track_condition', 'created_at', 'finished_at',
    'tick_seconds', 'entries', 'bets', 'trajectory', 'events',
}
ENTRY_KEYS = {'id', 'lane', 'horse', 'day_form', 'win_odds', 'place_odds', 'status', 'final_position', 'finish_time'}
HORSE_KEYS = {'id', 'name', 'speed', 'stamina', 'consistency', 'running_style', 'preferred_track'}


def detail_url(pk):
    return reverse('racing-race-detail', kwargs={'pk': pk})


def bets_url(pk):
    return reverse('racing-race-bets', kwargs={'pk': pk})


def run_url(pk):
    return reverse('racing-race-run', kwargs={'pk': pk})


class RacingApiTestCase(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='rider', email='rider@example.com', password='x-Pass-12345')
        open_wallet(self.user)
        self.client.force_authenticate(self.user)

    def fast_odds(self):
        patcher = mock.patch.object(services, 'ODDS_SIMULATIONS', 100)
        patcher.start()
        self.addCleanup(patcher.stop)


class AuthenticationTests(APITestCase):
    def test_every_endpoint_needs_a_login(self):
        for method, url in [
            ('post', CREATE), ('get', detail_url(1)), ('post', bets_url(1)), ('post', run_url(1)),
        ]:
            with self.subTest(method=method, url=url):
                self.assertEqual(getattr(self.client, method)(url).status_code, 403)


class CreateRaceApiTests(RacingApiTestCase):
    def test_opens_a_race_with_the_full_field_and_odds(self):
        response = self.client.post(CREATE)

        self.assertEqual(response.status_code, 201)
        body = response.json()
        self.assertEqual(set(body), RACE_KEYS)
        self.assertEqual(body['status'], 'open')
        self.assertIn(body['distance'], DISTANCES)
        self.assertIn(body['track_condition'], {'dry', 'wet', 'muddy'})
        self.assertEqual(body['tick_seconds'], TICK_SECONDS)
        self.assertEqual((body['trajectory'], body['events'], body['finished_at']), (None, [], None))
        self.assertTrue(6 <= len(body['entries']) <= 8)
        for lane, entry in enumerate(body['entries'], start=1):
            self.assertEqual(set(entry), ENTRY_KEYS)
            self.assertEqual(set(entry['horse']), HORSE_KEYS)
            self.assertEqual(entry['lane'], lane)
            self.assertEqual(entry['status'], 'running')
            self.assertTrue(0.85 <= entry['day_form'] <= 1.15)
            self.assertTrue(1.01 <= entry['win_odds'] <= 100)
            self.assertTrue(1.01 <= entry['place_odds'] <= entry['win_odds'])
            self.assertEqual((entry['final_position'], entry['finish_time']), (None, None))

    def test_the_seed_is_never_sent(self):
        self.fast_odds()

        body = self.client.post(CREATE).json()

        self.assertNotIn('seed', body)
        self.assertNotIn('seed', json.dumps(body))

    def test_the_race_is_stored_for_the_player(self):
        self.fast_odds()

        body = self.client.post(CREATE).json()

        race = Race.objects.get(pk=body['id'])
        self.assertEqual(race.user, self.user)
        self.assertEqual(race.entries.count(), len(body['entries']))

    def test_the_returned_race_is_the_one_the_get_shows(self):
        self.fast_odds()

        created = self.client.post(CREATE)

        self.assertEqual(self.client.get(detail_url(created.json()['id'])).json(), created.json())

    def test_each_post_opens_another_race(self):
        self.fast_odds()

        first = self.client.post(CREATE).json()['id']
        second = self.client.post(CREATE).json()['id']

        self.assertNotEqual(first, second)
        self.assertEqual(Race.objects.filter(user=self.user).count(), 2)

    def test_too_few_active_horses_gives_503_and_stores_nothing(self):
        Horse.objects.exclude(pk__in=Horse.objects.order_by('pk')[:5].values('pk')).update(is_active=False)

        response = self.client.post(CREATE)

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'detail': 'Not enough active horses to start a race.'})
        self.assertEqual(Race.objects.count(), 0)


class RetrieveRaceApiTests(RacingApiTestCase):
    def setUp(self):
        super().setUp()
        self.fast_odds()

    def test_unknown_race_is_a_404(self):
        self.assertEqual(self.client.get(detail_url(9999)).status_code, 404)

    def test_another_players_race_is_a_404(self):
        other = User.objects.create_user(username='other', email='other@example.com', password='x-Pass-12345')
        race = create_race(other, seed=3)

        self.assertEqual(self.client.get(detail_url(race.pk)).status_code, 404)

    def test_a_finished_race_shows_the_result_trajectory_and_events(self):
        race = create_race(self.user, seed=8)
        entries = list(race.entries.all())
        for position, entry in enumerate(entries, start=1):
            entry.status = RaceEntry.Status.FINISHED
            entry.final_position = position
            entry.finish_time = 90 + position
            entry.save()
        RaceEvent.objects.create(
            race=race, race_entry=entries[0], tick=4, type=RaceEvent.Type.STUMBLE,
            effect={'speed_penalty': 0.2, 'ticks': 2},
        )
        race.status = Race.Status.FINISHED
        race.finished_at = timezone.now()
        race.trajectory = [{'tick': 1, 'positions': {str(e.horse_id): 30.5 for e in entries}}]
        race.save()

        body = self.client.get(detail_url(race.pk)).json()

        self.assertEqual(body['status'], 'finished')
        self.assertIsNotNone(body['finished_at'])
        self.assertEqual([e['final_position'] for e in body['entries']], list(range(1, len(entries) + 1)))
        self.assertEqual(body['entries'][0]['finish_time'], 91.0)
        self.assertEqual(body['trajectory'][0]['tick'], 1)
        self.assertEqual(set(body['trajectory'][0]['positions']), {str(e.horse_id) for e in entries})
        self.assertEqual(
            body['events'],
            [{'tick': 4, 'entry': entries[0].pk, 'type': 'stumble', 'effect': {'speed_penalty': 0.2, 'ticks': 2}}],
        )

    def test_the_number_of_queries_does_not_grow_with_the_field(self):
        race = create_race(self.user, seed=21)
        for entry in race.entries.all()[:3]:
            place_bet(self.user, race.pk, 'win', entry.pk, 20)

        with self.assertNumQueries(6):
            self.client.get(detail_url(race.pk))


class SchemaTests(APITestCase):
    def test_the_generated_schema_has_the_racing_operations(self):
        schema = self.client.get('/api/schema/', {'format': 'json'}).json()

        operations = {
            (path, method): item['operationId']
            for path, methods in schema['paths'].items() if path.startswith('/api/racing/')
            for method, item in methods.items()
        }
        self.assertEqual(operations, {
            ('/api/racing/races', 'post'): 'racing_races_create',
            ('/api/racing/races/{id}', 'get'): 'racing_races_retrieve',
            ('/api/racing/races/{id}/bets', 'post'): 'racing_races_bets_create',
            ('/api/racing/races/{id}/run', 'post'): 'racing_races_run',
        })
        self.assertEqual(
            set(schema['components']['schemas']['Race']['properties']),
            RACE_KEYS,
        )
