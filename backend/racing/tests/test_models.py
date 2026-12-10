from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from racing.models import Horse, Race, RaceEntry, RaceEvent


def make_horse(name='Testowy', **extra):
    fields = dict(
        speed=80, stamina=70, consistency=60, running_style=Horse.RunningStyle.STALKER, preferred_track='dry',
    )
    return Horse.objects.create(name=name, **{**fields, **extra})


class RacingTestCase(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('gracz', 'gracz@example.com', 'Zaq12wsx!')
        self.race = Race.objects.create(user=self.user, seed=7, distance=1600, track_condition='dry')

    def fails(self, **kwargs):
        """Create must be refused by the database; the savepoint keeps the test transaction usable."""
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create(**kwargs)


class HorseTests(TestCase):
    def test_name_is_unique(self):
        make_horse('Jedyny')

        with self.assertRaises(IntegrityError), transaction.atomic():
            make_horse('Jedyny')

    def test_stats_must_be_between_1_and_100_in_the_database(self):
        for field in ('speed', 'stamina', 'consistency'):
            for value in (0, 101):
                with self.subTest(field=field, value=value), self.assertRaises(IntegrityError), transaction.atomic():
                    make_horse(f'{field}{value}', **{field: value})

    def test_stats_are_validated_by_forms_too(self):
        horse = Horse(name='Za szybki', speed=101, stamina=70, consistency=60, running_style='closer', preferred_track='wet')

        with self.assertRaises(ValidationError) as caught:
            horse.full_clean()

        self.assertIn('speed', caught.exception.message_dict)

    def test_a_horse_is_active_by_default_and_prints_its_name(self):
        horse = make_horse('Kasztan')

        self.assertTrue(horse.is_active)
        self.assertEqual(str(horse), 'Kasztan')


class RaceTests(RacingTestCase):
    def create(self, **kwargs):
        return Race.objects.create(**{'user': self.user, 'seed': 1, 'distance': 1600, 'track_condition': 'dry', **kwargs})

    def test_a_new_race_is_open_and_not_finished(self):
        self.assertEqual((self.race.status, self.race.finished_at), ('open', None))
        self.assertIsNone(self.race.trajectory)

    def test_distance_must_be_positive(self):
        self.fails(distance=0)

    def test_a_finished_race_needs_a_finish_time_and_an_open_one_must_not_have_it(self):
        self.fails(status='finished')
        self.fails(status='open', finished_at=timezone.now())
        self.create(status='finished', finished_at=timezone.now())

    def test_trajectory_and_odds_keep_their_json(self):
        self.race.trajectory = [{'tick': 0, 'positions': {'1': 0.0}}]
        self.race.odds_snapshot = {'win': {'1': '3.50'}, 'place': {'1': '1.60'}}
        self.race.save()

        self.race.refresh_from_db()
        self.assertEqual(self.race.odds_snapshot['win']['1'], '3.50')
        self.assertEqual(self.race.trajectory[0]['tick'], 0)

    def test_deleting_the_player_deletes_the_race_with_its_entries(self):
        RaceEntry.objects.create(race=self.race, horse=make_horse(), lane=1)

        self.user.delete()

        self.assertFalse(Race.objects.exists())
        self.assertFalse(RaceEntry.objects.exists())


class RaceEntryTests(RacingTestCase):
    def setUp(self):
        super().setUp()
        self.horse = make_horse()

    def create(self, **kwargs):
        return RaceEntry.objects.create(**{'race': self.race, 'horse': self.horse, 'lane': 1, **kwargs})

    def test_defaults_are_a_neutral_form_and_a_running_horse(self):
        entry = self.create()

        entry.refresh_from_db()
        self.assertEqual((str(entry.day_form), entry.status, entry.final_position), ('1.000', 'running', None))
        self.assertEqual((entry.win_odds, entry.place_odds, entry.finish_time), (None, None, None))

    def test_a_horse_starts_only_once_per_race(self):
        self.create()

        self.fails(lane=2)

    def test_a_lane_is_taken_by_one_horse(self):
        self.create()

        with self.assertRaises(IntegrityError), transaction.atomic():
            RaceEntry.objects.create(race=self.race, horse=make_horse('Drugi'), lane=1)

    def test_the_same_horse_and_lane_may_start_in_another_race(self):
        self.create()
        other = Race.objects.create(user=self.user, seed=8, distance=1200, track_condition='wet')

        RaceEntry.objects.create(race=other, horse=self.horse, lane=1)

    def test_lane_starts_at_one(self):
        self.fails(lane=0)

    def test_odds_are_at_least_one(self):
        self.fails(win_odds='0.99')
        self.fails(place_odds='0.50')
        self.create(win_odds='1.00', place_odds='1.00')

    def test_day_form_stays_in_a_sane_range(self):
        self.fails(day_form='0.400')
        self.fails(day_form='1.600')
        self.create(day_form='0.950')

    def test_a_position_belongs_only_to_a_horse_that_finished(self):
        self.fails(status='finished')
        self.fails(status='finished', final_position=0)
        self.fails(status='dnf', final_position=1)
        self.fails(status='running', final_position=1)
        self.create(status='finished', final_position=1, finish_time='96.250')

    def test_a_dnf_horse_has_no_position(self):
        entry = self.create(status='dnf')

        self.assertIsNone(entry.final_position)

    def test_a_horse_that_has_run_cannot_be_deleted(self):
        self.create()

        with self.assertRaises(ProtectedError):
            self.horse.delete()


class RaceEventTests(RacingTestCase):
    def test_events_are_listed_in_the_order_of_the_run(self):
        entry = RaceEntry.objects.create(race=self.race, horse=make_horse(), lane=1)
        RaceEvent.objects.create(race=self.race, race_entry=entry, tick=40, type='fall')
        RaceEvent.objects.create(race=self.race, race_entry=entry, tick=5, type='bad_start', effect={'ticks': 3})

        self.assertEqual([e.tick for e in self.race.events.all()], [5, 40])
        self.assertEqual(self.race.events.first().effect, {'ticks': 3})

    def test_deleting_the_race_deletes_its_events(self):
        entry = RaceEntry.objects.create(race=self.race, horse=make_horse(), lane=1)
        RaceEvent.objects.create(race=self.race, race_entry=entry, tick=1, type='stumble')

        self.race.delete()

        self.assertFalse(RaceEvent.objects.exists())
