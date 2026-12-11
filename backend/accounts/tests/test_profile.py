from importlib import import_module

from django.apps import apps
from django.db import IntegrityError, connection, transaction
from django.test import TransactionTestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from accounts.models import User
from accounts.tests.test_session import PASSWORD, make_player
from wallet.services import STARTING_POOL

PROFILE = reverse('auth-profile')
PASSWORD_URL = reverse('auth-password')
NEW_PASSWORD = 'Qaz34edcR!'


class ProfileTests(APITestCase):
    def setUp(self):
        self.user = make_player(display_name='Gracz Jeden')
        self.client.force_authenticate(self.user)

    def test_the_profile_shows_username_display_name_join_date_and_balance(self):
        response = self.client.get(PROFILE)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(set(response.data), {'username', 'display_name', 'date_joined', 'balance'})
        self.assertEqual(response.data['username'], 'gracz')
        self.assertEqual(response.data['display_name'], 'Gracz Jeden')
        self.assertEqual(response.data['balance'], STARTING_POOL)
        self.assertEqual(response.json()['date_joined'], self.user.date_joined.isoformat().replace('+00:00', 'Z'))

    def test_the_profile_needs_a_login(self):
        self.client.force_authenticate(None)

        self.assertEqual(self.client.get(PROFILE).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.patch(PROFILE, {'display_name': 'Nowa Nazwa'}, format='json').status_code, 403)

    def test_the_display_name_can_be_changed(self):
        response = self.client.patch(PROFILE, {'display_name': 'Mistrz Ruletki'}, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['display_name'], 'Mistrz Ruletki')
        self.user.refresh_from_db()
        self.assertEqual(self.user.display_name, 'Mistrz Ruletki')

    def test_spaces_are_trimmed_and_collapsed(self):
        response = self.client.patch(PROFILE, {'display_name': '  Mistrz   Ruletki  '}, format='json')

        self.assertEqual(response.data['display_name'], 'Mistrz Ruletki')

    def test_keeping_your_own_name_is_allowed_even_in_other_letter_case(self):
        response = self.client.patch(PROFILE, {'display_name': 'GRACZ JEDEN'}, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['display_name'], 'GRACZ JEDEN')

    def test_a_name_taken_by_another_player_is_refused_ignoring_case(self):
        make_player('drugi', 'drugi@example.com', display_name='Hazardzista')

        for name in ('Hazardzista', 'hazardzista', 'HAZARDZISTA'):
            with self.subTest(name=name):
                response = self.client.patch(PROFILE, {'display_name': name}, format='json')

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(response.data['display_name'][0], 'This display name is already taken.')
        self.user.refresh_from_db()
        self.assertEqual(self.user.display_name, 'Gracz Jeden')

    def test_the_username_of_another_player_cannot_be_taken_as_a_display_name(self):
        make_player('Krupier', 'krupier@example.com')

        response = self.client.patch(PROFILE, {'display_name': 'krupier'}, format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('display_name', response.data)

    def test_the_own_username_is_allowed_as_a_display_name(self):
        response = self.client.patch(PROFILE, {'display_name': 'gracz'}, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_too_short_and_too_long_names_are_refused(self):
        for name in ('ab', ' a ', 'x' * 51):
            with self.subTest(name=name):
                response = self.client.patch(PROFILE, {'display_name': name}, format='json')

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertEqual(list(response.data), ['display_name'])

    def test_an_empty_name_clears_it_and_the_username_shows_instead(self):
        response = self.client.patch(PROFILE, {'display_name': '   '}, format='json')

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['display_name'], '')
        self.user.refresh_from_db()
        self.assertEqual(str(self.user), 'gracz')

    def test_two_players_may_both_have_no_name(self):
        other = make_player('drugi', 'drugi@example.com')

        self.assertEqual(self.client.patch(PROFILE, {'display_name': ''}, format='json').status_code, 200)
        self.client.force_authenticate(other)
        self.assertEqual(self.client.patch(PROFILE, {'display_name': ''}, format='json').status_code, 200)

    def test_only_the_display_name_can_be_changed(self):
        response = self.client.patch(
            PROFILE,
            {'username': 'haker', 'balance': 999999, 'date_joined': '2000-01-01T00:00:00Z', 'display_name': 'Nowa Nazwa'},
            format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, 'gracz')
        self.assertEqual(self.user.wallet.balance, STARTING_POOL)
        self.assertGreater(self.user.date_joined.year, 2000)

    def test_put_is_not_allowed(self):
        response = self.client.put(PROFILE, {'display_name': 'Nowa Nazwa'}, format='json')

        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_the_database_refuses_two_equal_names_even_if_validation_is_skipped(self):
        other = make_player('drugi', 'drugi@example.com')
        other.display_name = 'gracz jeden'

        with self.assertRaises(IntegrityError), transaction.atomic():
            other.save()

    def test_the_ranking_shows_the_new_name(self):
        self.client.patch(PROFILE, {'display_name': 'Mistrz Ruletki'}, format='json')

        rows = self.client.get(reverse('leaderboard')).json()

        self.assertEqual([row['display_name'] for row in rows if row['is_current_player']], ['Mistrz Ruletki'])


class RegisterWithDisplayNameTests(APITestCase):
    def payload(self, **extra):
        return {'username': 'nowy', 'email': 'nowy@example.com', 'password': PASSWORD, **extra}

    def test_a_taken_display_name_is_refused_at_registration(self):
        make_player(display_name='Gracz Jeden')

        response = self.client.post(reverse('auth-register'), self.payload(display_name='gracz jeden'), format='json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['display_name'][0], 'This display name is already taken.')
        self.assertFalse(User.objects.filter(username='nowy').exists())

    def test_registration_without_a_display_name_still_works_for_many_players(self):
        for number in range(2):
            response = self.client.post(
                reverse('auth-register'),
                {'username': f'nowy{number}', 'email': f'nowy{number}@example.com', 'password': PASSWORD},
                format='json',
            )

            self.assertEqual(response.status_code, status.HTTP_201_CREATED)
            self.client.post(reverse('auth-logout'))


class PasswordChangeTests(APITestCase):
    def setUp(self):
        self.user = make_player()
        self.client.force_authenticate(self.user)

    def change(self, current=PASSWORD, new=NEW_PASSWORD):
        return self.client.post(PASSWORD_URL, {'current_password': current, 'new_password': new}, format='json')

    def test_the_password_changes_after_the_current_one_is_given(self):
        response = self.change()

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(NEW_PASSWORD))
        self.assertFalse(self.user.check_password(PASSWORD))

    def test_a_wrong_current_password_changes_nothing(self):
        response = self.change(current='Zle-haslo-1')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['current_password'][0], 'The current password is wrong.')
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_a_weak_new_password_is_refused_with_the_registration_rules(self):
        for weak in ('short1!', '12345678', 'password', 'gracz1234'):
            with self.subTest(new=weak):
                response = self.change(new=weak)

                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn('new_password', response.data)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_the_new_password_must_differ_from_the_current_one(self):
        response = self.change(new=PASSWORD)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(response.data['new_password'], ['The new password must differ from the current one.'])

    def test_missing_fields_are_400s(self):
        for payload in ({}, {'current_password': PASSWORD}, {'new_password': NEW_PASSWORD}):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post(PASSWORD_URL, payload, format='json').status_code, 400)

    def test_it_needs_a_login(self):
        self.client.force_authenticate(None)

        self.assertEqual(self.change().status_code, status.HTTP_403_FORBIDDEN)

    def test_the_player_stays_logged_in_and_can_log_in_with_the_new_password(self):
        client = APIClient()
        client.post(reverse('auth-login'), {'login': 'gracz', 'password': PASSWORD}, format='json')

        response = client.post(
            PASSWORD_URL, {'current_password': PASSWORD, 'new_password': NEW_PASSWORD}, format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(client.get(reverse('auth-me')).status_code, status.HTTP_200_OK)
        fresh = APIClient()
        self.assertEqual(
            fresh.post(reverse('auth-login'), {'login': 'gracz', 'password': NEW_PASSWORD}, format='json').status_code, 200,
        )
        self.assertEqual(
            fresh.post(reverse('auth-login'), {'login': 'gracz', 'password': PASSWORD}, format='json').status_code, 400,
        )


class DuplicateNamesMigrationTests(TransactionTestCase):
    """Accounts that chose the same name before names had to be unique keep working after the migration."""

    def test_the_oldest_keeps_the_name_and_the_others_get_their_id(self):
        migration = import_module('accounts.migrations.0002_unique_display_name')
        User.objects.all().delete()
        with connection.schema_editor() as editor:
            editor.remove_constraint(User, User._meta.constraints[1])
        try:
            first = make_player('pierwszy', 'p1@example.com', display_name='Marek')
            second = make_player('drugi', 'p2@example.com', display_name='MAREK')
            third = make_player('trzeci', 'p3@example.com', display_name='marek')
            User.objects.filter(pk=first.pk).update(date_joined=timezone.now() - timezone.timedelta(days=3))
            User.objects.filter(pk=second.pk).update(date_joined=timezone.now() - timezone.timedelta(days=2))

            migration.rename_duplicates(apps, None)

            names = {u.username: u.display_name for u in User.objects.all()}
            self.assertEqual(names['pierwszy'], 'Marek')
            self.assertEqual(names['drugi'], f'MAREK {second.pk}')
            self.assertEqual(names['trzeci'], f'marek {third.pk}')
        finally:
            User.objects.all().delete()
            with connection.schema_editor() as editor:
                editor.add_constraint(User, User._meta.constraints[1])


class ProfileSchemaTests(APITestCase):
    def test_the_generated_schema_has_the_profile_operations_of_the_contract(self):
        schema = self.client.get('/api/schema/', {'format': 'json'}).json()

        operations = {
            (path, method): item['operationId']
            for path in ('/api/auth/profile', '/api/auth/password')
            for method, item in schema['paths'][path].items()
        }
        self.assertEqual(operations, {
            ('/api/auth/profile', 'get'): 'auth_profile_retrieve',
            ('/api/auth/profile', 'patch'): 'auth_profile_partial_update',
            ('/api/auth/password', 'post'): 'auth_password_create',
        })
