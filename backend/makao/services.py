"""MakaoService: a player's game is an active makao GameSession with the engine state in JSONB.

The player pays an entry fee at the start. Every bot puts in the same fee virtually, so the pool is
fee * (bots + 1). The player's fee is a `bet` transaction taken in the same transaction that creates
the game; the winner of the game gets the whole pool, which for the player is one `win` transaction.
A game that the player leaves before the end is lost: the fee stays in the pool of the bots.

Every function that changes a game locks its session row with select_for_update() for the whole
transaction, so two requests from the same player are played one after another. The wallet row is
always locked after the session row. A finished game stays open (phase `finished`) so the player can
see the result; it is closed by `leave_game` or by starting a new game.
"""

import secrets

from django.db import IntegrityError, transaction
from django.utils import timezone

from game_engine.makao import IllegalMove, MakaoGame
from game_engine.makao_bots import DIFFICULTIES, apply_move, make_bot
from games.models import GameMove, GameRound, GameSession
from wallet.models import Transaction, Wallet
from wallet.services import credit, debit

PLAYER = 'player'
MIN_FEE = 100
MAX_FEE = 1000
MIN_BOTS = 1
MAX_BOTS = 3
BOT_DIFFICULTIES = DIFFICULTIES
BOT_STEP_LIMIT = 500


class GameAlreadyOpen(Exception):
    pass


class NoOpenGame(Exception):
    pass


class GameFinished(Exception):
    pass


class InvalidFee(ValueError):
    pass


class InvalidBots(ValueError):
    pass


class InvalidMove(ValueError):
    pass


def _games(user):
    return GameSession.objects.filter(
        user=user, game_type=GameSession.GameType.MAKAO, status=GameSession.Status.ACTIVE,
    )


def _locked_game(user):
    try:
        return _games(user).select_for_update().get()
    except GameSession.DoesNotExist:
        raise NoOpenGame from None


def _bot_actor(player):
    return player


def pool_of(session):
    return session.state['fee'] * (session.bot_count + 1)


def _state(game, fee):
    return {**game.to_dict(), 'fee': fee}


def _close(session, status):
    session.status = status
    session.finished_at = timezone.now()
    session.save(update_fields=['status', 'finished_at'])


def _record_play(game_round, player, cards, demand, makao):
    game_round.add_move(
        GameMove.Action.PLAY, actor=player,
        payload={'cards': cards, 'demand': demand, 'makao': makao},
    )


def _run_bots(session, game, game_round):
    """Let the bots play while it is a bot's turn and the game is not over."""
    bot = make_bot(session.bot_difficulty)
    steps = 0
    while not game.winner and game.current != PLAYER and steps < BOT_STEP_LIMIT:
        player = game.current
        move = bot.choose(game, player)
        before = len(game.hands[player])
        apply_move(game, player, move)
        if move['action'] == 'play':
            _record_play(game_round, player, move['cards'], move.get('demand'), move.get('makao', False))
        else:
            payload = {'count': len(game.hands[player]) - before}
            if move['action'] == 'wait':
                payload['wait'] = True
            game_round.add_move(GameMove.Action.DRAW, actor=player, payload=payload)
        steps += 1


def _settle(session, game, game_round, wallet):
    """Pay the pool to the winner and close the round. Only called once, when someone has won."""
    pool = pool_of(session)
    won = game.winner == PLAYER
    if won:
        credit(wallet, Transaction.Type.WIN, pool, f'Makao: game {session.pk} won, pool {pool}', game_round=game_round)
    game_round.payout = pool if won else 0
    game_round.result = GameRound.Result.WIN if won else GameRound.Result.LOSS
    game_round.finished_at = timezone.now()
    game_round.save(update_fields=['payout', 'result', 'finished_at'])


def _finish_moves(session, game, game_round, wallet):
    _run_bots(session, game, game_round)
    if game.winner:
        _settle(session, game, game_round, wallet)
    session.state = _state(game, session.state['fee'])
    session.save(update_fields=['state'])


def start_game(user, fee, bot_count, difficulty):
    """Pay the entry fee and deal a game against 1-3 bots; one open game per player."""
    if not MIN_FEE <= fee <= MAX_FEE:
        raise InvalidFee(f'Entry fee must be between {MIN_FEE} and {MAX_FEE} chips.')
    if not MIN_BOTS <= bot_count <= MAX_BOTS:
        raise InvalidBots(f'Bot count must be between {MIN_BOTS} and {MAX_BOTS}.')
    if difficulty not in BOT_DIFFICULTIES:
        raise InvalidBots(f'Difficulty must be one of: {", ".join(BOT_DIFFICULTIES)}.')
    try:
        with transaction.atomic():
            _close_finished_game(user)
            return _create_game(user, fee, bot_count, difficulty)
    except IntegrityError:
        if _games(user).exists():
            raise GameAlreadyOpen from None
        raise


def _close_finished_game(user):
    """A game that is over only waits for the player to leave it; starting a new game does that."""
    old = _games(user).select_for_update().first()
    if old is None:
        return
    if old.state.get('winner') is None:
        raise GameAlreadyOpen
    _close(old, GameSession.Status.FINISHED)


def _create_game(user, fee, bot_count, difficulty):
    seed = secrets.randbits(63)
    players = [PLAYER, *(f'bot-{i}' for i in range(1, bot_count + 1))]
    game = MakaoGame(players, seed=seed)
    game.turn = seed % len(players)
    session = GameSession.objects.create(
        user=user,
        game_type=GameSession.GameType.MAKAO,
        bot_count=bot_count,
        bot_difficulty=difficulty,
        state=_state(game, fee),
    )
    game_round = GameRound.objects.create(game_session=session, round_no=1, stake=fee)
    wallet = Wallet.objects.get(user=user)
    debit(wallet, Transaction.Type.BET, fee, f'Makao: game {session.pk} entry fee', game_round=game_round)
    game_round.add_move(GameMove.Action.BET, payload={'amount': fee})
    _finish_moves(session, game, game_round, wallet)
    return session


def get_game(user):
    try:
        return _games(user).get()
    except GameSession.DoesNotExist:
        raise NoOpenGame from None


def _turn_of_player(user):
    session = _locked_game(user)
    game = MakaoGame.from_dict(session.state)
    if game.winner:
        raise GameFinished
    if game.current != PLAYER:
        raise InvalidMove('It is not your turn.')
    return session, game, session.rounds.get(round_no=1), Wallet.objects.get(user=user)


@transaction.atomic
def play_cards(user, cards, demand=None, makao=False):
    """Play one or more cards of the same rank; then the bots play until it is the player's turn again.

    If anything fails (an illegal move) nothing is saved: the state, the wallet and the history stay as they were.
    """
    session, game, game_round, wallet = _turn_of_player(user)
    try:
        game.play(PLAYER, cards, demand=demand, makao=makao)
    except IllegalMove as error:
        raise InvalidMove(str(error)) from error
    _record_play(game_round, PLAYER, list(cards), demand, makao)
    _finish_moves(session, game, game_round, wallet)
    return game_round


@transaction.atomic
def draw_cards(user):
    """Draw the pending penalty, or one card when there is none."""
    session, game, game_round, wallet = _turn_of_player(user)
    before = len(game.hands[PLAYER])
    try:
        game.draw(PLAYER)
    except IllegalMove as error:
        raise InvalidMove(str(error)) from error
    game_round.add_move(GameMove.Action.DRAW, payload={'count': len(game.hands[PLAYER]) - before})
    _finish_moves(session, game, game_round, wallet)
    return game_round


@transaction.atomic
def wait_turn(user):
    """Wait out a 4 that was played on the player."""
    session, game, game_round, wallet = _turn_of_player(user)
    try:
        game.wait(PLAYER)
    except IllegalMove as error:
        raise InvalidMove(str(error)) from error
    game_round.add_move(GameMove.Action.DRAW, payload={'count': 0, 'wait': True})
    _finish_moves(session, game, game_round, wallet)
    return game_round


@transaction.atomic
def leave_game(user):
    """Close the game. Leaving before the end loses the entry fee; the round stays in the history."""
    session = _locked_game(user)
    game = MakaoGame.from_dict(session.state)
    if game.winner:
        _close(session, GameSession.Status.FINISHED)
        return session
    game_round = session.rounds.get(round_no=1)
    game_round.payout = 0
    game_round.result = GameRound.Result.LOSS
    game_round.finished_at = timezone.now()
    game_round.save(update_fields=['payout', 'result', 'finished_at'])
    _close(session, GameSession.Status.ABANDONED)
    return session


def game_view(session):
    """The game as the player sees it, in the shape of MakaoGame from docs/api/makao.yaml."""
    game = MakaoGame.from_dict(session.state)
    view = game.view_for(PLAYER)
    fee = session.state['fee']
    pool = pool_of(session)
    result = None
    if game.winner:
        result = {'won': game.winner == PLAYER, 'payout': pool if game.winner == PLAYER else 0, 'net': (pool - fee) if game.winner == PLAYER else -fee}
    return {
        'id': session.pk,
        'bot_difficulty': session.bot_difficulty,
        'fee': fee,
        'pool': pool,
        'balance': Wallet.objects.values_list('balance', flat=True).get(user_id=session.user_id),
        'result': result,
        **view,
    }
