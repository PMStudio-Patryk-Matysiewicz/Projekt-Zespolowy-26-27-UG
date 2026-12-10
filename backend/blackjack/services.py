"""BlackjackService: a player's table is an active blackjack GameSession with the engine state in JSONB.

Every function that changes a table locks its session row with select_for_update() for the whole
transaction, so two requests from the same player are played one after another. The wallet row is
always locked after the session row.
"""

import secrets

from django.db import IntegrityError, transaction
from django.utils import timezone

from game_engine.blackjack import Action as EngineAction
from game_engine.blackjack import BlackjackGame, IllegalAction, Phase, Result
from games.models import FIRST_SEAT, LAST_SEAT, GameMove, GameRound, GameSession
from wallet.models import Transaction, Wallet
from wallet.services import credit, debit

MIN_BET = 10
MAX_BET = 1000


class TableAlreadyOpen(Exception):
    pass


class NoOpenTable(Exception):
    pass


class RoundInProgress(Exception):
    pass


class InvalidSeat(ValueError):
    pass


class InvalidBet(ValueError):
    pass


class InvalidMove(ValueError):
    pass


def _tables(user):
    return GameSession.objects.filter(
        user=user, game_type=GameSession.GameType.BLACKJACK, status=GameSession.Status.ACTIVE,
    )


def _locked_table(user):
    try:
        return _tables(user).select_for_update().get()
    except GameSession.DoesNotExist:
        raise NoOpenTable from None


def _save_state(session, game):
    session.state = game.to_dict()
    session.save(update_fields=['state'])


def _round_result(game, seat, stake, payout):
    hands = game.hands[seat]
    if len(hands) == 1 and hands[0].result == Result.BLACKJACK:
        return GameRound.Result.BLACKJACK
    if payout > stake:
        return GameRound.Result.WIN
    if payout == stake:
        return GameRound.Result.PUSH
    return GameRound.Result.LOSS


def _settle(game_round, game, seat, wallet):
    """Credit the payout of a settled round and close the round."""
    summary = game.settlement()[seat]
    stake, payout = summary['stake'], summary['payout']
    if payout:
        credit(
            wallet,
            Transaction.Type.WIN if payout > stake else Transaction.Type.REFUND,
            payout,
            f'Blackjack: round {game_round.round_no} payout',
            game_round=game_round,
        )
    game_round.stake = stake
    game_round.payout = payout
    game_round.result = _round_result(game, seat, stake, payout)
    game_round.finished_at = timezone.now()
    game_round.save(update_fields=['stake', 'payout', 'result', 'finished_at'])


def open_table(user, seat):
    """Open a table at seat 1–5 with a freshly shuffled shoe; one open table per player."""
    if not FIRST_SEAT <= seat <= LAST_SEAT:
        raise InvalidSeat(f'Seat must be between {FIRST_SEAT} and {LAST_SEAT}.')
    if _tables(user).exists():
        raise TableAlreadyOpen

    game = BlackjackGame(seats=[str(seat)], seed=secrets.randbits(63))
    try:
        with transaction.atomic():
            return GameSession.objects.create(
                user=user,
                game_type=GameSession.GameType.BLACKJACK,
                player_seat=seat,
                state=game.to_dict(),
            )
    except IntegrityError:
        if _tables(user).exists():
            raise TableAlreadyOpen from None
        raise


def get_table(user):
    try:
        return _tables(user).get()
    except GameSession.DoesNotExist:
        raise NoOpenTable from None


@transaction.atomic
def place_bet(user, amount):
    """Take the stake from the wallet and deal a round. A blackjack on the deal settles it at once."""
    if not MIN_BET <= amount <= MAX_BET:
        raise InvalidBet(f'Bet must be between {MIN_BET} and {MAX_BET} chips.')

    session = _locked_table(user)
    game = BlackjackGame.from_dict(session.state)
    if game.phase == Phase.PLAYER_TURNS:
        raise RoundInProgress

    seat = str(session.player_seat)
    game.start_round({seat: amount})
    game_round = GameRound.objects.create(game_session=session, round_no=game.round_no, stake=amount)
    wallet = Wallet.objects.get(user=user)
    debit(wallet, Transaction.Type.BET, amount, f'Blackjack: round {game.round_no} bet', game_round=game_round)
    game_round.add_move(GameMove.Action.BET, payload={'amount': amount})

    if game.phase == Phase.SETTLED:
        _settle(game_round, game, seat, wallet)
    _save_state(session, game)
    return game_round


@transaction.atomic
def play_action(user, action, hand_index):
    """Play hit, stand, double or split on the hand that has the turn.

    Double and split take another stake equal to the hand's bet. The move that finishes the last hand
    lets the dealer play and settles the round in the same transaction. If anything fails (an illegal
    move, too few chips) nothing is saved: the state, the wallet and the history stay as they were.
    """
    session = _locked_table(user)
    game = BlackjackGame.from_dict(session.state)
    seat = str(session.player_seat)

    if game.phase != Phase.PLAYER_TURNS or game.turn != (seat, hand_index):
        raise InvalidMove('This hand does not have the turn.')
    try:
        move = EngineAction(action)
    except ValueError:
        raise InvalidMove(f'Unknown action: {action}.') from None
    if move not in game.available_actions(seat):
        raise InvalidMove(f'{move.value} is not allowed now.')

    game_round = session.rounds.get(round_no=game.round_no)
    wallet = Wallet.objects.get(user=user)
    extra = 0
    if move in (EngineAction.DOUBLE, EngineAction.SPLIT):
        extra = game.hands[seat][hand_index].bet
        debit(wallet, Transaction.Type.BET, extra, f'Blackjack: round {game.round_no} {move.value}', game_round=game_round)
        game_round.stake += extra
        game_round.save(update_fields=['stake'])

    try:
        getattr(game, move.value)(seat)
    except IllegalAction as error:
        raise InvalidMove(str(error)) from error
    game_round.add_move(GameMove.Action(move.value), hand_index=hand_index, payload={'amount': extra} if extra else {})

    if game.phase == Phase.SETTLED:
        _settle(game_round, game, seat, wallet)
    _save_state(session, game)
    return game_round


@transaction.atomic
def leave_table(user):
    """Close the table between rounds; its rounds and moves stay in the history."""
    session = _locked_table(user)
    if BlackjackGame.from_dict(session.state).phase == Phase.PLAYER_TURNS:
        raise RoundInProgress

    session.status = GameSession.Status.FINISHED
    session.finished_at = timezone.now()
    session.save(update_fields=['status', 'finished_at'])
    return session


def table_view(session):
    """The table as the player sees it, in the shape of BlackjackTable from docs/api/blackjack.yaml."""
    game = BlackjackGame.from_dict(session.state)
    return {
        'id': session.pk,
        'seat': session.player_seat,
        'min_bet': MIN_BET,
        'max_bet': MAX_BET,
        'balance': Wallet.objects.values_list('balance', flat=True).get(user_id=session.user_id),
        **game.view_for(str(session.player_seat)),
    }
