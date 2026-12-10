"""Racing service: opens a race with its field, day forms and Monte Carlo odds, takes bets on it
and runs it.

A race is fully described by its seed and the pool of active horses. The distance, the track,
the size and order of the field (the lanes), the day forms and the odds all come from the seed,
so the same seed with the same horses always gives the same race and the same odds.

Everything that changes a race locks its row with select_for_update() for the whole transaction,
so a bet and a run of the same race are done one after another, and the wallet row is always
locked after the race row. A race is run once: the run stores the result and pays the bets in the
same transaction, and a second run finds the race finished.
"""

import random
import secrets
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from django.db import transaction
from django.utils import timezone

from game_engine.racing import (
    BetEvaluator,
    HorseStats,
    OddsCalculator,
    RaceSimulator,
    RunningStyle,
)
from game_engine.racing import TrackCondition as EngineTrack
from wallet.models import Transaction
from wallet.services import credit, debit

from .models import Bet, BetSelection, Horse, Race, RaceEntry, RaceEvent

DISTANCES = (1200, 1600, 2000, 2400)
MIN_FIELD = 6
MAX_FIELD = 8
ODDS_SIMULATIONS = 1000  # the story asks for at least 1,000 runs
MIN_BET = 10
MAX_BET = 1000


class NotEnoughHorses(Exception):
    pass


class RaceNotOpen(Exception):
    """The race has already been run, so it takes no more bets and cannot be run again."""


class InvalidBet(ValueError):
    """A bet the player may not place; `field` names the request field that is wrong."""

    def __init__(self, field, message):
        super().__init__(message)
        self.field = field
        self.message = message


@dataclass
class RacePlan:
    seed: int
    distance: int
    track: EngineTrack
    field: list  # Horse objects in lane order, lane 1 first
    stats: list  # the same horses as engine HorseStats
    day_forms: dict  # horse id (str) -> form, rounded to the three decimals the database keeps
    win_odds: dict  # horse id (str) -> odds
    place_odds: dict


def horse_stats(horse):
    return HorseStats(
        id=str(horse.pk),
        name=horse.name,
        speed=horse.speed,
        stamina=horse.stamina,
        consistency=horse.consistency,
        style=RunningStyle(horse.running_style),
        preferred_track=EngineTrack(horse.preferred_track),
    )


def plan_race(seed, pool):
    """Works out everything about a race from the seed. Touches no database."""
    pool = sorted(pool, key=lambda horse: horse.pk)
    if len(pool) < MIN_FIELD:
        raise NotEnoughHorses(f'A race needs at least {MIN_FIELD} active horses, there are {len(pool)}.')

    rng = random.Random(seed)
    distance = rng.choice(DISTANCES)
    track = rng.choice(list(EngineTrack))
    size = rng.randint(MIN_FIELD, min(MAX_FIELD, len(pool)))
    field = rng.sample(pool, size)
    stats = [horse_stats(horse) for horse in field]
    drawn = RaceSimulator(seed, distance, track).draw_day_forms(stats, rng)
    day_forms = {horse_id: round(form, 3) for horse_id, form in drawn.items()}

    table = OddsCalculator(simulations=ODDS_SIMULATIONS).compute(stats, track, seed, distance, day_forms=day_forms)
    return RacePlan(seed, distance, track, field, stats, day_forms, table.win_odds(), table.place_odds())


def create_race(user, seed=None):
    """Opens a race for the player: field, day forms and odds are stored with it. The odds
    simulation runs before the transaction so no database lock is held while it computes."""
    seed = secrets.randbits(62) if seed is None else seed
    plan = plan_race(seed, Horse.objects.filter(is_active=True))
    with transaction.atomic():
        race = Race.objects.create(
            user=user,
            seed=plan.seed,
            distance=plan.distance,
            track_condition=plan.track.value,
            odds_snapshot={'win': plan.win_odds, 'place': plan.place_odds},
        )
        RaceEntry.objects.bulk_create(
            RaceEntry(
                race=race,
                horse=horse,
                lane=lane,
                day_form=Decimal(str(plan.day_forms[str(horse.pk)])),
                win_odds=Decimal(str(plan.win_odds[str(horse.pk)])),
                place_odds=Decimal(str(plan.place_odds[str(horse.pk)])),
            )
            for lane, horse in enumerate(plan.field, start=1)
        )
    return race


def _locked_race(user, race_id):
    """The player's own race with its row locked; Race.DoesNotExist for a missing or foreign race."""
    return Race.objects.select_for_update().get(pk=race_id, user=user)


def place_bet(user, race_id, bet_type, entry_id, amount):
    """Bets `amount` chips on one horse of an open race, at the odds the entry shows now.

    The stake leaves the wallet in the same transaction that stores the bet, so a refused debit
    leaves no bet behind. Raises Race.DoesNotExist, RaceNotOpen, InvalidBet or InsufficientFunds.
    """
    if bet_type not in Bet.Type.values:
        raise InvalidBet('bet_type', f'Bet type must be one of: {", ".join(Bet.Type.values)}.')
    if not MIN_BET <= amount <= MAX_BET:
        raise InvalidBet('amount', f'The stake must be between {MIN_BET} and {MAX_BET} chips.')

    with transaction.atomic():
        race = _locked_race(user, race_id)
        if race.status != Race.Status.OPEN:
            raise RaceNotOpen
        try:
            entry = race.entries.get(pk=entry_id)
        except RaceEntry.DoesNotExist:
            raise InvalidBet('entry', 'This horse is not in the race.') from None

        odds = entry.win_odds if bet_type == Bet.Type.WIN else entry.place_odds
        bet = Bet.objects.create(race=race, user=user, bet_type=bet_type, amount=amount, odds_at_bet=odds)
        BetSelection.objects.create(bet=bet, race_entry=entry)
        debit(user.wallet, Transaction.Type.BET, amount, f'Race #{race.pk}: {bet_type} bet on {entry.horse}', bet=bet)
    return bet


def run_race(user, race_id):
    """Runs the race from its seed, stores the result and pays the bets, all in one transaction.

    The simulation gets the stored lane order and day forms, the same input the odds were
    calculated from. Raises Race.DoesNotExist or RaceNotOpen (the race was already run).
    """
    with transaction.atomic():
        race = _locked_race(user, race_id)
        if race.status != Race.Status.OPEN:
            raise RaceNotOpen

        entries = list(race.entries.select_related('horse').order_by('lane'))
        by_horse = {str(entry.horse_id): entry for entry in entries}
        result = RaceSimulator(race.seed, race.distance, EngineTrack(race.track_condition)).run(
            [horse_stats(entry.horse) for entry in entries],
            day_forms={str(entry.horse_id): float(entry.day_form) for entry in entries},
        )

        positions = {horse_id: place for place, horse_id in enumerate(result.finishing_order, start=1)}
        for horse_id, entry in by_horse.items():
            if horse_id in positions:
                entry.status = RaceEntry.Status.FINISHED
                entry.final_position = positions[horse_id]
                entry.finish_time = Decimal(str(result.finish_times[horse_id]))
            else:
                entry.status = RaceEntry.Status.DNF
        RaceEntry.objects.bulk_update(entries, ['status', 'final_position', 'finish_time'])
        RaceEvent.objects.bulk_create(
            RaceEvent(race=race, race_entry=by_horse[event.horse_id], tick=event.tick, type=event.type.value, effect=event.effect)
            for event in result.events
        )

        race.trajectory = result.trajectory
        race.status = Race.Status.FINISHED
        race.finished_at = timezone.now()
        race.save(update_fields=['trajectory', 'status', 'finished_at'])

        _settle_bets(race, result)
    return race


def _settle_bets(race, result):
    """Pays the winning bets as `win` ledger entries and marks the rest lost. Called with the race
    row locked and the race already finished, so it runs once per race."""
    wallet = race.user.wallet
    bets = race.bets.filter(status=Bet.Status.PENDING).prefetch_related('selections__race_entry')
    for bet in bets:
        selection = [str(link.race_entry.horse_id) for link in bet.selections.all()]
        if BetEvaluator.is_winning(bet.bet_type, selection, result):
            bet.payout = int((bet.amount * bet.odds_at_bet).to_integral_value(rounding=ROUND_DOWN))
            bet.status = Bet.Status.WON
            credit(wallet, Transaction.Type.WIN, bet.payout, f'Race #{race.pk}: {bet.bet_type} bet won', bet=bet)
        else:
            bet.payout = 0
            bet.status = Bet.Status.LOST
        bet.save(update_fields=['status', 'payout'])
