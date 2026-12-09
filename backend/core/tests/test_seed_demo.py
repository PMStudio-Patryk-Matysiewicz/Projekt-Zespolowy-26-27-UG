from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Sum
from django.test import TestCase

from core.management.commands.seed_demo import DEMO_PLAYERS
from wallet.models import Transaction, Wallet
from wallet.services import STARTING_POOL, open_wallet

User = get_user_model()


def run(*args):
    out = StringIO()
    call_command('seed_demo', *args, stdout=out)
    return out.getvalue()


class SeedDemoTests(TestCase):
    def test_creates_every_demo_account_with_a_wallet(self):
        run('--password', 'Demo-Pass-2026')

        self.assertEqual(User.objects.count(), len(DEMO_PLAYERS))
        for username, display_name, _history in DEMO_PLAYERS:
            user = User.objects.get(username=username)
            self.assertEqual(user.display_name, display_name)
            self.assertTrue(user.wallet)

    def test_the_given_password_works_for_every_account(self):
        run('--password', 'Demo-Pass-2026')

        for username, _name, _history in DEMO_PLAYERS:
            self.assertTrue(self.client.login(username=username, password='Demo-Pass-2026'))

    def test_the_given_password_is_not_printed(self):
        self.assertNotIn('Demo-Pass-2026', run('--password', 'Demo-Pass-2026'))

    def test_a_generated_password_is_printed_once_and_works(self):
        output = run()

        line = next(line for line in output.splitlines() if line.startswith('Password for all of them'))
        password = line.rsplit(': ', 1)[1]
        self.assertEqual(output.count(password), 1)
        self.assertTrue(self.client.login(username='ela', password=password))

    def test_ledger_matches_the_balance_and_never_goes_negative(self):
        run('--password', 'Demo-Pass-2026')

        for wallet in Wallet.objects.all():
            total = wallet.transactions.aggregate(total=Sum('amount'))['total']
            self.assertEqual(total, wallet.balance)
            running = 0
            for entry in wallet.transactions.all():
                running += entry.amount
                self.assertEqual(entry.balance_after, running)
                self.assertGreaterEqual(running, 0)

    def test_first_entry_is_the_starting_pool(self):
        run('--password', 'Demo-Pass-2026')

        for wallet in Wallet.objects.all():
            first = wallet.transactions.first()
            self.assertEqual(first.type, Transaction.Type.STARTING_POOL)
            self.assertEqual(first.amount, STARTING_POOL)

    def test_balances_are_distinct_so_the_leaderboard_has_an_order(self):
        run('--password', 'Demo-Pass-2026')

        balances = list(Wallet.objects.values_list('balance', flat=True))
        self.assertEqual(len(set(balances)), len(DEMO_PLAYERS))

    def test_running_twice_creates_nothing_new(self):
        run('--password', 'Demo-Pass-2026')
        transactions = Transaction.objects.count()

        output = run('--password', 'Other-Pass-2026')

        self.assertIn('Nothing to do', output)
        self.assertEqual(User.objects.count(), len(DEMO_PLAYERS))
        self.assertEqual(Transaction.objects.count(), transactions)
        self.assertTrue(self.client.login(username='ela', password='Demo-Pass-2026'))

    def test_an_existing_account_is_left_untouched_and_the_rest_is_created(self):
        existing = User.objects.create_user(username='ania', email='ania@real.pl', password='Real-Pass-2026')
        open_wallet(existing)

        output = run('--password', 'Demo-Pass-2026')

        self.assertIn('Skipped ania', output)
        self.assertEqual(User.objects.count(), len(DEMO_PLAYERS))
        existing.refresh_from_db()
        self.assertEqual(existing.email, 'ania@real.pl')
        self.assertTrue(existing.check_password('Real-Pass-2026'))
        self.assertEqual(existing.wallet.balance, STARTING_POOL)
        self.assertEqual(existing.wallet.transactions.count(), 1)

    def test_a_weak_password_is_rejected_and_nothing_is_created(self):
        with self.assertRaises(CommandError):
            run('--password', '123')

        self.assertEqual(User.objects.count(), 0)
