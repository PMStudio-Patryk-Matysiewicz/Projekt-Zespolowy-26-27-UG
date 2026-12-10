from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from .models import Transaction, Wallet

STARTING_POOL = 5000
DAILY_BONUS_AMOUNT = 500
# The bonus is available once per calendar day in this zone, regardless of the server's UTC clock.
BONUS_TIME_ZONE = ZoneInfo('Europe/Warsaw')


class InsufficientFunds(Exception):
    pass


class BonusAlreadyClaimed(Exception):
    def __init__(self, next_bonus_at):
        super().__init__(f'Daily bonus already claimed, next one at {next_bonus_at.isoformat()}.')
        self.next_bonus_at = next_bonus_at


@transaction.atomic
def open_wallet(user):
    wallet = Wallet.objects.create(user=user, balance=STARTING_POOL)
    Transaction.objects.create(
        wallet=wallet,
        type=Transaction.Type.STARTING_POOL,
        amount=STARTING_POOL,
        balance_after=STARTING_POOL,
        description='Starting pool',
    )
    return wallet


@transaction.atomic
def post_transaction(wallet, type, amount, description='', game_round=None, bet=None):
    """Apply a signed amount to the wallet under a row lock and record it in the ledger.
    A ledger entry belongs to a game round, to a racing bet, or to neither."""
    if amount == 0:
        raise ValueError('Transaction amount must not be zero.')

    locked = Wallet.objects.select_for_update().get(pk=wallet.pk)
    new_balance = locked.balance + amount
    if new_balance < 0:
        raise InsufficientFunds(f'Balance {locked.balance} is too low for {amount}.')

    locked.balance = new_balance
    locked.save(update_fields=['balance', 'updated_at'])
    wallet.balance = new_balance
    return Transaction.objects.create(
        wallet=locked, type=type, amount=amount, balance_after=new_balance,
        description=description, game_round=game_round, bet=bet,
    )


def credit(wallet, type, amount, description='', game_round=None, bet=None):
    """Add chips (amount > 0) through post_transaction: same row lock, same ledger entry."""
    if amount <= 0:
        raise ValueError('Credit amount must be positive.')
    return post_transaction(wallet, type, amount, description, game_round, bet)


def debit(wallet, type, amount, description='', game_round=None, bet=None):
    """Take chips (amount > 0, stored as a negative ledger entry); InsufficientFunds if the balance is too low."""
    if amount <= 0:
        raise ValueError('Debit amount must be positive.')
    return post_transaction(wallet, type, -amount, description, game_round, bet)


def _warsaw_midnight(day):
    return datetime.combine(day, time.min, tzinfo=BONUS_TIME_ZONE)


def _bonus_day_start(now):
    """Start of the current calendar day in Europe/Warsaw, as an aware datetime."""
    return _warsaw_midnight(now.astimezone(BONUS_TIME_ZONE).date())


def next_bonus_at(wallet):
    """When the wallet's owner can claim the bonus again (UTC), or None if it is available now."""
    start = _bonus_day_start(timezone.now())
    claimed_today = wallet.transactions.filter(
        type=Transaction.Type.DAILY_BONUS, created_at__gte=start,
    ).exists()
    if not claimed_today:
        return None
    return _warsaw_midnight(start.date() + timedelta(days=1)).astimezone(UTC)


@transaction.atomic
def claim_daily_bonus(user):
    """Pay the daily bonus once per calendar day (Europe/Warsaw).

    The check runs under the wallet row lock, so two parallel claims cannot both pay.
    Raises Wallet.DoesNotExist for a user without a wallet and BonusAlreadyClaimed on a second claim.
    """
    wallet = Wallet.objects.select_for_update().get(user=user)
    next_at = next_bonus_at(wallet)
    if next_at is not None:
        raise BonusAlreadyClaimed(next_at)
    return credit(wallet, Transaction.Type.DAILY_BONUS, DAILY_BONUS_AMOUNT, 'Daily bonus')


def bonus_status(wallet):
    """Data for GET /api/wallet/bonus: what the bonus pays and when it was last claimed / can be claimed again."""
    last = wallet.transactions.filter(type=Transaction.Type.DAILY_BONUS).order_by('-created_at', '-id').first()
    return {
        'amount': DAILY_BONUS_AMOUNT,
        'last_claimed_at': last.created_at if last else None,
        'next_available_at': next_bonus_at(wallet),
    }


def result_last_7_days(wallet):
    """Net chips gained (or lost) in the last 7 days; the starting pool is not a result."""
    since = timezone.now() - timedelta(days=7)
    total = (
        wallet.transactions
        .filter(created_at__gte=since)
        .exclude(type=Transaction.Type.STARTING_POOL)
        .aggregate(total=Sum('amount'))['total']
    )
    return total or 0


def wallet_summary(wallet):
    """Data for GET /api/wallet: balance, the 7-day result and the state of the daily bonus."""
    next_at = next_bonus_at(wallet)
    return {
        'balance': wallet.balance,
        'result_7d': result_last_7_days(wallet),
        'bonus_available': next_at is None,
        'next_bonus_at': next_at,
    }
