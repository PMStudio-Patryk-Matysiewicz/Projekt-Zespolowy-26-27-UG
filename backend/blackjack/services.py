"""BlackjackService: a player's table is an active blackjack GameSession with the engine state in JSONB.

Every function that changes a table locks its session row with select_for_update() for the whole
transaction, so two requests from the same player are played one after another. The wallet row is
always locked after the session row.

Bots sit on the free seats. Their chips and the shared Hi-Lo running count live only in
GameSession.state (`bots`, `count`), next to the engine state; bots play their hands automatically
whenever the turn reaches them, and a bot that cannot cover the minimum bet leaves the table.
"""

import secrets

from django.db import IntegrityError, transaction
from django.utils import timezone

from game_engine.blackjack import Action as EngineAction
from game_engine.blackjack import BlackjackGame, IllegalAction, Phase, Result
from game_engine.bots import BlackjackBot, Difficulty, HiLoCounter
from games.models import (
    FIRST_SEAT,
    LAST_SEAT,
    MAX_BOTS,
    GameMove,
    GameRound,
    GameSession,
)
from wallet.models import Transaction, Wallet
from wallet.services import credit, debit

MIN_BET = 10
MAX_BET = 1000
BOT_CHIPS = 1000
BOT_DIFFICULTIES = (Difficulty.EASY.value, Difficulty.MEDIUM.value)


class TableAlreadyOpen(Exception):
    pass


class NoOpenTable(Exception):
    pass


class RoundInProgress(Exception):
    pass


class InvalidSeat(ValueError):
    pass


class InvalidBots(ValueError):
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


class _Table:
    """The engine game of a session together with the bots' chips and the Hi-Lo running count."""

    def __init__(self, session):
        self.session = session
        self.game = BlackjackGame.from_dict(session.state)
        self.bots = session.state.get('bots', {})
        self.count = session.state.get('count', 0)

    def save(self):
        self.session.state = _state(self.game, self.bots, self.count)
        self.session.save(update_fields=['state'])

    def bot(self):
        bot = BlackjackBot(self.session.bot_difficulty or Difficulty.EASY, min_bet=MIN_BET)
        bot.counter.running_count = self.count
        return bot


def _state(game, bots, count):
    return {**game.to_dict(), 'bots': bots, 'count': count}


def _bot_actor(seat):
    return f'bot-{seat}'


def _bot_bets(table):
    """Each bot sizes its bet from the count it has seen; a shoe about to be reshuffled resets the count."""
    if table.game.shoe.needs_shuffle:
        table.count = 0
    bot = table.bot()
    view = {'shoe': {'remaining': table.game.shoe.remaining}}
    return {seat: bot.choose_bet(view, chips=info['chips']) for seat, info in table.bots.items()}


def _play_bots(table, game_round):
    """Play the bots' hands while the turn is on a bot seat. Double and split only when the bot can pay."""
    game = table.game
    bot = table.bot()
    while game.phase == Phase.PLAYER_TURNS and game.turn[0] in table.bots:
        seat, index = game.turn
        hand = game.hands[seat][index]
        chips = table.bots[seat]['chips']
        legal = [
            a for a in game.available_actions(seat)
            if a not in (EngineAction.DOUBLE, EngineAction.SPLIT) or chips >= hand.bet
        ]
        move = EngineAction(bot.choose_action(hand, game.dealer.cards[0], legal))
        extra = 0
        if move in (EngineAction.DOUBLE, EngineAction.SPLIT):
            extra = hand.bet
            table.bots[seat]['chips'] -= extra
        getattr(game, move.value)(seat)
        game_round.add_move(
            GameMove.Action(move.value), actor=_bot_actor(seat), hand_index=index,
            payload={'amount': extra} if extra else {},
        )


def _settle_bots(table):
    """Pay the bots, count every card shown this round and let bots without chips leave."""
    game = table.game
    for seat, summary in game.settlement().items():
        if seat in table.bots:
            table.bots[seat]['chips'] += summary['payout']

    counter = HiLoCounter(table.count)
    for hand in [*(h for hands in game.hands.values() for h in hands), game.dealer]:
        for card in hand.cards:
            counter.observe(card)
    table.count = counter.running_count

    for seat in [s for s, info in table.bots.items() if info['chips'] < MIN_BET]:
        del table.bots[seat]
        game.seats.remove(seat)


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


def open_table(user, seat, bot_count=0, difficulty=Difficulty.EASY):
    """Open a table at seat 1–5 with a freshly shuffled shoe; one open table per player.

    Up to four bots of one difficulty take the lowest free seats, each with BOT_CHIPS chips.
    """
    if not FIRST_SEAT <= seat <= LAST_SEAT:
        raise InvalidSeat(f'Seat must be between {FIRST_SEAT} and {LAST_SEAT}.')
    if not 0 <= bot_count <= MAX_BOTS:
        raise InvalidBots(f'Bot count must be between 0 and {MAX_BOTS}.')
    if difficulty not in BOT_DIFFICULTIES:
        raise InvalidBots(f'Difficulty must be one of: {", ".join(BOT_DIFFICULTIES)}.')
    if _tables(user).exists():
        raise TableAlreadyOpen

    bot_seats = [s for s in range(FIRST_SEAT, LAST_SEAT + 1) if s != seat][:bot_count]
    seats = [str(s) for s in sorted([seat, *bot_seats])]
    game = BlackjackGame(seats=seats, seed=secrets.randbits(63))
    bots = {str(s): {'chips': BOT_CHIPS} for s in bot_seats}
    try:
        with transaction.atomic():
            return GameSession.objects.create(
                user=user,
                game_type=GameSession.GameType.BLACKJACK,
                player_seat=seat,
                bot_count=bot_count,
                bot_difficulty=str(difficulty) if bot_count else None,
                state=_state(game, bots, 0),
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
    """Take the stake from the wallet, let the bots bet and deal a round.

    Bots seated before the player play their hands at once; a blackjack on the deal settles the round.
    """
    if not MIN_BET <= amount <= MAX_BET:
        raise InvalidBet(f'Bet must be between {MIN_BET} and {MAX_BET} chips.')

    session = _locked_table(user)
    table = _Table(session)
    game = table.game
    if game.phase == Phase.PLAYER_TURNS:
        raise RoundInProgress

    seat = str(session.player_seat)
    bets = {seat: amount, **_bot_bets(table)}
    game.start_round(bets)
    game_round = GameRound.objects.create(game_session=session, round_no=game.round_no, stake=amount)
    wallet = Wallet.objects.get(user=user)
    debit(wallet, Transaction.Type.BET, amount, f'Blackjack: round {game.round_no} bet', game_round=game_round)
    for s in game.seats:
        if s == seat:
            game_round.add_move(GameMove.Action.BET, payload={'amount': amount})
        else:
            table.bots[s]['chips'] -= bets[s]
            game_round.add_move(GameMove.Action.BET, actor=_bot_actor(s), payload={'amount': bets[s]})

    _finish_moves(table, game_round, seat, wallet)
    return game_round


def _finish_moves(table, game_round, seat, wallet):
    _play_bots(table, game_round)
    if table.game.phase == Phase.SETTLED:
        _settle(game_round, table.game, seat, wallet)
        _settle_bots(table)
    table.save()


@transaction.atomic
def play_action(user, action, hand_index):
    """Play hit, stand, double or split on the hand that has the turn.

    Double and split take another stake equal to the hand's bet. Bots seated after the player then
    play, the dealer plays and the round is settled in the same transaction. If anything fails (an
    illegal move, too few chips) nothing is saved: the state, the wallet and the history stay as they were.
    """
    session = _locked_table(user)
    table = _Table(session)
    game = table.game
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

    _finish_moves(table, game_round, seat, wallet)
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
    table = _Table(session)
    return {
        'id': session.pk,
        'seat': session.player_seat,
        'min_bet': MIN_BET,
        'max_bet': MAX_BET,
        'balance': Wallet.objects.values_list('balance', flat=True).get(user_id=session.user_id),
        'bot_difficulty': session.bot_difficulty,
        'bots': {seat: {'chips': info['chips']} for seat, info in table.bots.items()},
        **table.game.view_for(str(session.player_seat)),
    }
