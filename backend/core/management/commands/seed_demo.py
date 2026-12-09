import secrets

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from wallet.models import Transaction
from wallet.services import open_wallet, post_transaction

T = Transaction.Type

# Every account starts with the usual 5,000 chips from open_wallet and then gets a short history
# posted through the ledger, so balances differ (the leaderboard has an order) and the transaction
# list is not empty. The final balances are all distinct.
DEMO_PLAYERS = [
    ('ela', 'Ela M.', [
        (T.BET, -500, 'Blackjack bet'),
        (T.WIN, 4500, 'Blackjack win'),
    ]),
    ('bartek', 'Bartek', [
        (T.BET, -1000, 'Blackjack bet'),
        (T.WIN, 2500, 'Blackjack win'),
        (T.BET, -200, 'Blackjack bet'),
        (T.DAILY_BONUS, 500, 'Daily bonus'),
    ]),
    ('ania', 'Ania K.', [
        (T.BET, -500, 'Blackjack bet'),
        (T.WIN, 1000, 'Blackjack win'),
        (T.BET, -300, 'Blackjack bet'),
        (T.WIN, 900, 'Blackjack win'),
        (T.DAILY_BONUS, 500, 'Daily bonus'),
    ]),
    ('celina', 'Celina', [
        (T.BET, -800, 'Blackjack bet'),
        (T.BET, -400, 'Blackjack bet'),
        (T.WIN, 600, 'Blackjack win'),
    ]),
    ('darek', 'Darek', [
        (T.BET, -1000, 'Blackjack bet'),
        (T.BET, -1000, 'Blackjack bet'),
        (T.WIN, 1200, 'Blackjack win'),
    ]),
]


class Command(BaseCommand):
    help = (
        'Create demo player accounts with a short chip history (safe to run again: '
        'accounts that already exist are left untouched).'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--password',
            help='Password for the new demo accounts. When omitted, a random one is generated and printed once.',
        )

    def handle(self, *args, **options):
        password = options['password']
        generated = password is None
        if generated:
            password = secrets.token_urlsafe(9)
        else:
            try:
                validate_password(password)
            except ValidationError as error:
                raise CommandError('; '.join(error.messages)) from error

        User = get_user_model()
        created = []
        for username, display_name, history in DEMO_PLAYERS:
            if User.objects.filter(username=username).exists():
                self.stdout.write(f'Skipped {username}: the account already exists.')
                continue
            with transaction.atomic():
                user = User.objects.create_user(
                    username=username,
                    email=f'{username}@example.com',
                    password=password,
                    display_name=display_name,
                )
                wallet = open_wallet(user)
                for type, amount, description in history:
                    post_transaction(wallet, type, amount, description)
            created.append(f'{username} ({display_name}): {wallet.balance} chips')

        if not created:
            self.stdout.write('Nothing to do: all demo accounts already exist.')
            return
        self.stdout.write(self.style.SUCCESS(f'Created {len(created)} demo accounts:'))
        for line in created:
            self.stdout.write(f'  {line}')
        if generated:
            self.stdout.write(f'Password for all of them (shown once): {password}')
