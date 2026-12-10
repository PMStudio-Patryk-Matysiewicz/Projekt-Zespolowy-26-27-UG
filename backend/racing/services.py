"""Racing service: opens a race with its field, day forms and Monte Carlo odds.

A race is fully described by its seed and the pool of active horses. The distance, the track,
the size and order of the field (the lanes), the day forms and the odds all come from the seed,
so the same seed with the same horses always gives the same race and the same odds.
"""

import random
import secrets
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

from game_engine.racing import HorseStats, OddsCalculator, RaceSimulator, RunningStyle
from game_engine.racing import TrackCondition as EngineTrack

from .models import Horse, Race, RaceEntry

DISTANCES = (1200, 1600, 2000, 2400)
MIN_FIELD = 6
MAX_FIELD = 8
ODDS_SIMULATIONS = 1000  # the story asks for at least 1,000 runs


class NotEnoughHorses(Exception):
    pass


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
