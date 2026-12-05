"""Edge cases of POST /api/auth/register that test_register.py does not cover."""

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from wallet.models import Transaction, Wallet

PASSWORD = 'Zaq12wsx!'


class RegisterEdgeCaseTests(APITestCase):
    url = reverse('auth-register')

    def payload(self, **overrides):
        data = {
            'username': 'gracz',
            'email': 'gracz@example.com',
            'display_name': 'Gracz Jeden',
            'password': PASSWORD,
        }
        data.update(overrides)
        return data

    def post_invalid(self, **overrides):
        response = self.client.post(self.url, self.payload(**overrides), format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        return response

    def assert_nothing_created(self):
        self.assertFalse(User.objects.exists())
        self.assertFalse(Wallet.objects.exists())
        self.assertFalse(Transaction.objects.exists())
        self.assertNotIn('_auth_user_id', self.client.session)

    # --- e-mail ---------------------------------------------------------------------------

    def test_email_without_at_sign_is_rejected_under_the_field(self):
        response = self.post_invalid(email='gracz.example.com')

        self.assertEqual(list(response.data), ['email'])
        self.assert_nothing_created()

    def test_email_without_domain_is_rejected(self):
        response = self.post_invalid(email='gracz@')

        self.assertEqual(list(response.data), ['email'])

    def test_email_with_spaces_inside_is_rejected(self):
        response = self.post_invalid(email='gra cz@example.com')

        self.assertEqual(list(response.data), ['email'])

    def test_blank_email_is_rejected(self):
        response = self.post_invalid(email='')

        self.assertEqual(list(response.data), ['email'])

    # --- username -------------------------------------------------------------------------

    def test_username_with_a_space_inside_is_rejected(self):
        response = self.post_invalid(username='jan kowalski')

        self.assertEqual(list(response.data), ['username'])
        self.assert_nothing_created()

    def test_username_made_only_of_spaces_is_rejected_as_blank(self):
        response = self.post_invalid(username='   ')

        self.assertEqual(list(response.data), ['username'])

    def test_username_longer_than_150_characters_is_rejected(self):
        response = self.post_invalid(username='a' * 151)

        self.assertEqual(list(response.data), ['username'])
        self.assertIn('150', str(response.data['username'][0]))
        self.assert_nothing_created()

    def test_username_of_exactly_150_characters_is_accepted(self):
        response = self.client.post(self.url, self.payload(username='a' * 150), format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_username_with_forbidden_characters_is_rejected(self):
        response = self.post_invalid(username='gracz!#$')

        self.assertEqual(list(response.data), ['username'])

    # --- display_name ---------------------------------------------------------------------

    def test_display_name_longer_than_50_characters_is_rejected(self):
        response = self.post_invalid(display_name='x' * 51)

        self.assertEqual(list(response.data), ['display_name'])
        self.assertIn('50', str(response.data['display_name'][0]))
        self.assert_nothing_created()

    def test_display_name_of_exactly_50_characters_is_accepted(self):
        response = self.client.post(self.url, self.payload(display_name='x' * 50), format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(User.objects.get().display_name, 'x' * 50)

    # --- password -------------------------------------------------------------------------

    def test_password_made_only_of_digits_is_rejected_as_entirely_numeric(self):
        # Not on the list of common passwords, so only the numeric validator can reject it.
        response = self.post_invalid(password='48271905')

        self.assertEqual(list(response.data), ['password'])
        self.assertIn('entirely numeric', ' '.join(map(str, response.data['password'])))
        self.assert_nothing_created()

    def test_password_shorter_than_8_characters_is_rejected(self):
        response = self.post_invalid(password='Zq1!x')

        self.assertEqual(list(response.data), ['password'])
        self.assertIn('too short', ' '.join(map(str, response.data['password'])))

    def test_password_equal_to_the_email_is_rejected_as_too_similar(self):
        response = self.post_invalid(email='kowalski99@example.com', password='kowalski99@example.com')

        self.assertEqual(list(response.data), ['password'])

    def test_blank_password_is_rejected(self):
        response = self.post_invalid(password='')

        self.assertEqual(list(response.data), ['password'])

    def test_password_with_edge_spaces_is_kept_as_typed(self):
        response = self.client.post(self.url, self.payload(password='  Zaq12wsx!  '), format='json')

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(User.objects.get().check_password('  Zaq12wsx!  '))

    # --- several errors at once -----------------------------------------------------------

    def test_every_invalid_field_is_reported_in_one_response(self):
        response = self.post_invalid(username='jan kowalski', email='zly', display_name='x' * 51)

        self.assertEqual(set(response.data), {'username', 'email', 'display_name'})
        self.assert_nothing_created()

    def test_password_rules_are_checked_only_after_the_other_fields_are_valid(self):
        # The password validators need the whole user (similarity to username and e-mail),
        # so DRF runs them in validate(), which is skipped while a field error exists.
        response = self.post_invalid(email='zly', password='1')

        self.assertEqual(list(response.data), ['email'])

        response = self.post_invalid(password='1')

        self.assertEqual(list(response.data), ['password'])

    # --- body that is not the expected object ---------------------------------------------

    def test_empty_body_reports_the_required_fields(self):
        response = self.client.post(self.url, data='', content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.data), {'username', 'email', 'password'})
        self.assert_nothing_created()

    def test_empty_json_object_reports_the_required_fields(self):
        response = self.client.post(self.url, data='{}', content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.data), {'username', 'email', 'password'})

    def test_malformed_json_is_a_400_not_a_server_error(self):
        response = self.client.post(self.url, data='{"username": ', content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assert_nothing_created()

    def test_json_array_instead_of_an_object_is_rejected(self):
        response = self.client.post(self.url, data='[]', content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assert_nothing_created()

    def test_json_string_instead_of_an_object_is_rejected(self):
        response = self.client.post(self.url, data='"gracz"', content_type='application/json')

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assert_nothing_created()

    def test_null_fields_are_rejected(self):
        response = self.client.post(
            self.url, data={'username': None, 'email': None, 'password': None}, format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.data), {'username', 'email', 'password'})
        self.assert_nothing_created()

    def test_fields_of_the_wrong_type_are_rejected(self):
        response = self.client.post(
            self.url, data={'username': ['a'], 'email': {'x': 1}, 'password': ['p']}, format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(response.data), {'username', 'email', 'password'})
        self.assert_nothing_created()

    def test_form_data_works_like_json(self):
        response = self.client.post(self.url, self.payload(email='zly'))

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(list(response.data), ['email'])

    def test_unknown_fields_are_ignored(self):
        response = self.client.post(
            self.url, self.payload(is_staff=True, is_superuser=True, balance=999999), format='json',
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get()
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.wallet.balance, 5000)
