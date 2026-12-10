from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from racing.models import MAX_STAT, MIN_STAT, Horse, Race


class SeedHorsesTests(TestCase):
    """The data migration puts the starting field into every database, tests included."""

    def test_there_are_twelve_active_horses_with_distinct_names(self):
        horses = Horse.objects.all()

        self.assertEqual(horses.count(), 12)
        self.assertEqual(horses.filter(is_active=True).count(), 12)
        self.assertEqual(len({h.name for h in horses}), 12)

    def test_every_running_style_has_four_horses(self):
        for style in Horse.RunningStyle.values:
            with self.subTest(style=style):
                self.assertEqual(Horse.objects.filter(running_style=style).count(), 4)

    def test_every_track_is_preferred_by_some_horse(self):
        self.assertEqual(set(Horse.objects.values_list('preferred_track', flat=True)), {'dry', 'wet', 'muddy'})

    def test_stats_are_in_range_and_not_all_alike(self):
        for horse in Horse.objects.all():
            for stat in (horse.speed, horse.stamina, horse.consistency):
                self.assertTrue(MIN_STAT <= stat <= MAX_STAT, horse)
        self.assertGreater(len({h.speed for h in Horse.objects.all()}), 6)


class RacingAdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('admin', 'admin@example.com', 'Zaq12wsx!')
        self.client.force_login(self.admin)

    def test_the_changelists_open(self):
        for model in ('horse', 'race', 'raceevent'):
            with self.subTest(model=model):
                self.assertEqual(self.client.get(reverse(f'admin:racing_{model}_changelist')).status_code, 200)

    def test_the_horse_list_shows_the_seeded_horses(self):
        response = self.client.get(reverse('admin:racing_horse_changelist'))

        self.assertContains(response, 'Błyskawica')
        self.assertContains(response, 'Bałtycki Wiatr')

    def test_a_horse_can_be_added_in_the_admin(self):
        response = self.client.post(reverse('admin:racing_horse_add'), {
            'name': 'Nowy', 'speed': 75, 'stamina': 75, 'consistency': 75,
            'running_style': 'closer', 'preferred_track': 'wet', 'is_active': 'on',
        })

        self.assertEqual(response.status_code, 302)
        self.assertTrue(Horse.objects.filter(name='Nowy').exists())

    def test_the_admin_refuses_a_stat_above_100(self):
        response = self.client.post(reverse('admin:racing_horse_add'), {
            'name': 'Za mocny', 'speed': 150, 'stamina': 75, 'consistency': 75,
            'running_style': 'closer', 'preferred_track': 'wet',
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Horse.objects.filter(name='Za mocny').exists())

    def test_a_race_page_opens_with_its_entries(self):
        race = Race.objects.create(user=self.admin, seed=1, distance=1600, track_condition='dry')

        self.assertEqual(self.client.get(reverse('admin:racing_race_change', args=[race.pk])).status_code, 200)
