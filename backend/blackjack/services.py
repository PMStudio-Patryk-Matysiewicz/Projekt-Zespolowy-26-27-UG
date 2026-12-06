import secrets

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404

from game_engine.blackjack import Action, BlackjackGame, IllegalAction, Phase
from wallet.models import Transaction, Wallet
from wallet.services import credit, debit

from .models import BlackjackTable

MIN_BET = 10
MAX_BET = 1000


class TableAlreadyOpen(Exception):
    pass


class RoundInProgress(Exception):
    pass


class InvalidMove(Exception):
    pass


def _view(table, game):
    view = game.view_for(str(table.seat))
    view.update({
        'id': table.pk,
        'seat': table.seat,
        'min_bet': MIN_BET,
        'max_bet': MAX_BET,
        'balance': Wallet.objects.get(user=table.user).balance,
    })
    return view


def _save(table, game):
    table.state = game.to_dict()
    table.save(update_fields=['state', 'updated_at'])


def _settle(wallet, game, seat):
    summary = game.settlement()[str(seat)]
    payout = summary['payout']
    if payout:
        transaction_type = Transaction.Type.WIN if payout > summary['stake'] else Transaction.Type.REFUND
        credit(
            wallet,
            transaction_type,
            payout,
            f'Blackjack: round {game.round_no} payout',
        )


def open_table(user, seat):
    try:
        with transaction.atomic():
            if BlackjackTable.objects.filter(user=user).exists():
                raise TableAlreadyOpen
            game = BlackjackGame(seats=[str(seat)], seed=secrets.randbits(64))
            table = BlackjackTable.objects.create(user=user, seat=seat, state=game.to_dict())
            return _view(table, game)
    except IntegrityError:
        if BlackjackTable.objects.filter(user=user).exists():
            raise TableAlreadyOpen from None
        raise


def get_table(user):
    table = get_object_or_404(BlackjackTable, user=user)
    return _view(table, BlackjackGame.from_dict(table.state))


@transaction.atomic
def place_bet(user, amount):
    table = get_object_or_404(BlackjackTable.objects.select_for_update(), user=user)
    game = BlackjackGame.from_dict(table.state)
    wallet = get_object_or_404(Wallet.objects.select_for_update(), user=user)

    debit(wallet, Transaction.Type.BET, amount, 'Blackjack: bet')
    try:
        game.start_round({str(table.seat): amount})
    except IllegalAction as exc:
        raise InvalidMove(str(exc)) from exc

    if game.phase == Phase.SETTLED:
        _settle(wallet, game, table.seat)
    _save(table, game)
    return _view(table, game)


@transaction.atomic
def play_action(user, action, hand_index):
    table = get_object_or_404(BlackjackTable.objects.select_for_update(), user=user)
    game = BlackjackGame.from_dict(table.state)
    seat = str(table.seat)

    if game.turn is None or game.turn != (seat, hand_index):
        raise InvalidMove('This hand does not have the turn.')

    try:
        action = Action(action)
    except ValueError:
        raise InvalidMove('Unknown action.') from None

    wallet = get_object_or_404(Wallet.objects.select_for_update(), user=user)
    if action in (Action.DOUBLE, Action.SPLIT):
        debit(wallet, Transaction.Type.BET, game.hands[seat][hand_index].bet, f'Blackjack: {action.value}')

    try:
        getattr(game, action.value)(seat)
    except IllegalAction as exc:
        raise InvalidMove(str(exc)) from exc

    if game.phase == Phase.SETTLED:
        _settle(wallet, game, table.seat)
    _save(table, game)
    return _view(table, game)


@transaction.atomic
def leave_table(user):
    table = get_object_or_404(BlackjackTable.objects.select_for_update(), user=user)
    game = BlackjackGame.from_dict(table.state)
    if game.phase == Phase.PLAYER_TURNS:
        raise RoundInProgress
    table.delete()
