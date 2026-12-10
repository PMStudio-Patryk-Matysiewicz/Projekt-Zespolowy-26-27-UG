from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase

from racing import services
from racing.models import Horse, Race, RaceEntry
from racing.services import (
    DISTANCES,
    MAX_FIELD,
    MIN_FIELD,
    ODDS_SIMULATIONS,
    NotEnoughHorses,
    create_race,
    plan_race,
)

User = get_user_model()


def make_user(name='rider'):
    return User.objects.create_user(username=name, email=f'{name}@example.com', password='x-Pass-12345')


class FastOddsMixin:
    """Most tests need a race, not 1,000 simulations: 100 keep them quick and still deterministic."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(services, 'ODDS_SIMULATIONS', 100)
        patcher.start()
        self.addCleanup(patcher.stop)


def plan_summary(plan):
    return (
        plan.distance,
        plan.track,
        [h.pk for h in plan.field],
        plan.day_forms,
        plan.win_odds,
        plan.place_odds,
    )


class PlanRaceTests(FastOddsMixin, TestCase):
    def pool(self):
        return list(Horse.objects.filter(is_active=True))

    def quick_plan(self, seed):
        """Only the field, distance and track matter here, so the odds run is cut to a few simulations."""
        with mock.patch.object(services, 'ODDS_SIMULATIONS', 3):
            return plan_race(seed, self.pool())

    def test_the_same_seed_gives_the_same_race_and_odds(self):
        first = plan_race(2024, self.pool())
        second = plan_race(2024, list(reversed(self.pool())))

        self.assertEqual(plan_summary(first), plan_summary(second))

    def test_different_seeds_give_different_races(self):
        plans = {repr(plan_summary(self.quick_plan(seed))) for seed in range(12)}

        self.assertGreater(len(plans), 10)

    def test_field_distance_and_track_come_from_the_allowed_sets(self):
        for seed in range(40):
            plan = self.quick_plan(seed)

            self.assertTrue(MIN_FIELD <= len(plan.field) <= MAX_FIELD)
            self.assertEqual(len({h.pk for h in plan.field}), len(plan.field))
            self.assertIn(plan.distance, DISTANCES)
            self.assertIn(plan.track.value, {'dry', 'wet', 'muddy'})

    def test_over_many_seeds_every_size_distance_and_track_shows_up(self):
        plans = [self.quick_plan(seed) for seed in range(120)]

        self.assertEqual({len(p.field) for p in plans}, set(range(MIN_FIELD, MAX_FIELD + 1)))
        self.assertEqual({p.distance for p in plans}, set(DISTANCES))
        self.assertEqual({p.track.value for p in plans}, {'dry', 'wet', 'muddy'})

    def test_every_horse_gets_a_day_form_in_range_with_three_decimals(self):
        plan = plan_race(7, self.pool())

        self.assertEqual(set(plan.day_forms), {str(h.pk) for h in plan.field})
        for form in plan.day_forms.values():
            self.assertTrue(0.85 <= form <= 1.15)
            self.assertEqual(form, round(form, 3))

    def test_odds_are_valid_and_carry_the_margin(self):
        plan = plan_race(11, self.pool())

        for odds in [*plan.win_odds.values(), *plan.place_odds.values()]:
            self.assertTrue(1.01 <= odds <= 100.0)
        self.assertEqual(set(plan.win_odds), set(plan.day_forms))
        self.assertAlmostEqual(sum(1 / o for o in plan.win_odds.values()), 1 / 0.9, delta=0.2)
        for horse_id, win in plan.win_odds.items():
            self.assertLessEqual(plan.place_odds[horse_id], win)

    def test_inactive_horses_never_start(self):
        Horse.objects.filter(name__in=['Błyskawica', 'Kometa']).update(is_active=False)

        for seed in range(30):
            names = {h.name for h in self.quick_plan(seed).field}
            self.assertFalse(names & {'Błyskawica', 'Kometa'})

    def test_with_exactly_six_horses_the_field_is_those_six(self):
        keep = list(Horse.objects.order_by('pk')[:6])

        plan = plan_race(3, keep)

        self.assertEqual({h.pk for h in plan.field}, {h.pk for h in keep})

    def test_fewer_than_six_horses_is_an_error(self):
        with self.assertRaises(NotEnoughHorses):
            plan_race(3, list(Horse.objects.order_by('pk')[:5]))

    def test_the_default_odds_run_has_at_least_a_thousand_simulations(self):
        self.assertGreaterEqual(ODDS_SIMULATIONS, 1000)


class CreateRaceTests(FastOddsMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user()

    def test_stores_the_race_with_its_field_day_forms_and_odds(self):
        race = create_race(self.user, seed=99)

        self.assertEqual(race.user, self.user)
        self.assertEqual(race.status, Race.Status.OPEN)
        self.assertEqual(race.seed, 99)
        entries = list(race.entries.select_related('horse'))
        self.assertTrue(MIN_FIELD <= len(entries) <= MAX_FIELD)
        self.assertEqual([e.lane for e in entries], list(range(1, len(entries) + 1)))
        for entry in entries:
            key = str(entry.horse_id)
            self.assertEqual(float(entry.win_odds), race.odds_snapshot['win'][key])
            self.assertEqual(float(entry.place_odds), race.odds_snapshot['place'][key])
            self.assertTrue(0.85 <= float(entry.day_form) <= 1.15)
            self.assertEqual(entry.status, RaceEntry.Status.RUNNING)

    def test_the_same_seed_stores_the_same_race(self):
        first = create_race(self.user, seed=5)
        second = create_race(self.user, seed=5)

        def snapshot(race):
            return (
                race.distance,
                race.track_condition,
                race.odds_snapshot,
                [(e.horse_id, e.lane, e.day_form, e.win_odds, e.place_odds) for e in race.entries.all()],
            )

        self.assertNotEqual(first.pk, second.pk)
        self.assertEqual(snapshot(first), snapshot(second))

    def test_a_race_without_a_seed_gets_a_random_one(self):
        seeds = {create_race(self.user).seed for _ in range(3)}

        self.assertEqual(len(seeds), 3)

    def test_nothing_is_stored_when_there_are_too_few_horses(self):
        Horse.objects.exclude(pk__in=Horse.objects.order_by('pk')[:5].values('pk')).update(is_active=False)

        with self.assertRaises(NotEnoughHorses):
            create_race(self.user)

        self.assertEqual(Race.objects.count(), 0)

    def test_a_failure_while_saving_the_entries_leaves_no_race_behind(self):
        with mock.patch.object(RaceEntry.objects, 'bulk_create', side_effect=RuntimeError('boom')):
            with self.assertRaises(RuntimeError):
                create_race(self.user, seed=1)

        self.assertEqual(Race.objects.count(), 0)
