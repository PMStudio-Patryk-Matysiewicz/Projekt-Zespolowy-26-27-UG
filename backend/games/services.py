"""Game history: settled Blackjack and Makao rounds and settled race bets of one player as one list.

Both sources are mapped to the same columns and joined with a SQL UNION, so the database sorts and
pages the whole history and no page has to be built in Python.
"""

from django.db.models import (
    BigIntegerField,
    Case,
    CharField,
    DecimalField,
    F,
    IntegerField,
    OuterRef,
    Q,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce

from racing.models import Bet, BetSelection

from .models import GameRound

BLACKJACK = 'blackjack'
MAKAO = 'makao'
RACING = 'racing'
GAMES = (BLACKJACK, MAKAO, RACING)
ROUND_GAMES = (BLACKJACK, MAKAO)
WINNING_RESULTS = (GameRound.Result.WIN, GameRound.Result.BLACKJACK)

COLUMNS = ['game', 'id', 'played_at', 'stake', 'payout', 'result', 'ref_id', 'round_no', 'bet_type', 'horse', 'odds']


def _rounds(user, game=None):
    rounds = GameRound.objects.filter(game_session__user=user, finished_at__isnull=False)
    return rounds.filter(game_session__game_type=game) if game in ROUND_GAMES else rounds


def _bets(user):
    return Bet.objects.filter(user=user).exclude(status=Bet.Status.PENDING)


def _round_rows(user, game=None):
    return _rounds(user, game).annotate(
        game=F('game_session__game_type'),
        played_at=F('finished_at'),
        ref_id=F('game_session_id'),
        bet_type=Value(None, output_field=CharField()),
        horse=Value(None, output_field=CharField()),
        odds=Value(None, output_field=DecimalField(max_digits=8, decimal_places=2)),
    ).order_by().values(*COLUMNS)


def _bet_rows(user):
    horse = BetSelection.objects.filter(bet=OuterRef('pk')).order_by('id').values('race_entry__horse__name')[:1]
    return _bets(user).annotate(
        game=Value(RACING, output_field=CharField()),
        played_at=F('race__finished_at'),
        stake=F('amount'),
        result=Case(When(status=Bet.Status.WON, then=Value('win')), default=Value('loss'), output_field=CharField()),
        ref_id=F('race_id'),
        round_no=Value(None, output_field=IntegerField()),
        horse=Subquery(horse),
        odds=F('odds_at_bet'),
    ).order_by().values(*COLUMNS)


def history(user, game=None):
    """The player's settled games, newest first, as dicts with the keys in COLUMNS."""
    parts = []
    if game in (None, *ROUND_GAMES):
        parts.append(_round_rows(user, game))
    if game in (None, RACING):
        parts.append(_bet_rows(user))
    first, *rest = parts
    return first.union(*rest, all=True).order_by('-played_at', '-game', '-id') if rest else first.order_by('-played_at', '-id')


def summary(user, game=None):
    """Number of games, wins, win rate and chips staked, paid out and won or lost overall."""
    totals = {'games': 0, 'wins': 0, 'staked': 0, 'paid_out': 0}
    sources = []
    if game in (None, *ROUND_GAMES):
        sources.append((_rounds(user, game), 'stake', Q(result__in=WINNING_RESULTS)))
    if game in (None, RACING):
        sources.append((_bets(user), 'amount', Q(status=Bet.Status.WON)))
    for queryset, stake, won in sources:
        row = queryset.aggregate(
            games=Coalesce(Sum(Value(1)), 0),
            wins=Coalesce(Sum(Case(When(won, then=Value(1)), default=Value(0))), 0),
            staked=Coalesce(Sum(stake), 0, output_field=BigIntegerField()),
            paid_out=Coalesce(Sum('payout'), 0, output_field=BigIntegerField()),
        )
        for key in totals:
            totals[key] += row[key]
    games = totals['games']
    return {
        **totals,
        'win_rate': round(totals['wins'] / games, 4) if games else 0.0,
        'net': totals['paid_out'] - totals['staked'],
    }


def entry_view(row):
    """One history row in the shape of the API: the game-specific fields go to `details`."""
    if row['game'] in ROUND_GAMES:
        details = {'session_id': row['ref_id'], 'round_no': row['round_no']}
    else:
        details = {'race_id': row['ref_id'], 'bet_type': row['bet_type'], 'horse': row['horse'], 'odds': float(row['odds'])}
    return {
        'game': row['game'],
        'id': row['id'],
        'played_at': row['played_at'],
        'stake': row['stake'],
        'payout': row['payout'],
        'result': row['result'],
        'details': details,
    }
