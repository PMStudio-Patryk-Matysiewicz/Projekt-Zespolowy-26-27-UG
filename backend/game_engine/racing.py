"""Horse race simulation and Monte Carlo odds. Pure Python, no Django.

A race is a list of horses run over a distance in metres on a track. Time moves in ticks
of TICK_SECONDS. Every tick each running horse picks an effort (its PacingStrategy), may
get a random event (EventGenerator) and moves forward. The same seed, horses, distance and
track always give the same race, events and trajectory included.

Odds are decimal and include the stake: odds 3.0 on a bet of 100 pays 300 on a win.
"""

import random
from dataclasses import dataclass, field
from enum import StrEnum

TICK_SECONDS = 2.0
MAX_TICKS = 600
MIN_FIELD = 2

TOP_SPEED_BASE = 16.0  # m/s for a horse with speed 0
TOP_SPEED_PER_POINT = 0.022  # extra m/s for every speed point
FATIGUE_THRESHOLD = 0.3  # below this energy a horse slows down
FATIGUE_MAX_LOSS = 0.25  # speed lost when energy is empty
ENERGY_COST_SCALE = 1.3  # energy used by an average horse at full effort over a 1600 m race
EXPECTED_SPEED = 16.8  # m/s, only used to estimate how many ticks a race takes
REFERENCE_DISTANCE = 1600
WOBBLE_MEMORY = 0.8
WOBBLE_SIGMA = 0.006
DAY_FORM_SIGMA = 0.035
DAY_FORM_MIN = 0.85
DAY_FORM_MAX = 1.15
PLACE_SLOTS = 3


class RunningStyle(StrEnum):
    FRONT_RUNNER = 'front_runner'
    CLOSER = 'closer'
    STALKER = 'stalker'


class TrackCondition(StrEnum):
    DRY = 'dry'
    WET = 'wet'
    MUDDY = 'muddy'

    def speed_modifier(self, horse):
        """Wet ground slows everybody down; a horse on its preferred track loses less."""
        base = {'dry': 1.0, 'wet': 0.985, 'muddy': 0.97}[self.value]
        return base + (0.02 if horse.preferred_track == self else 0.0)


class EventType(StrEnum):
    STUMBLE = 'stumble'
    BURST = 'burst'
    INJURY = 'injury'
    FALL = 'fall'
    BAD_START = 'bad_start'


class BetType(StrEnum):
    WIN = 'win'
    PLACE = 'place'
    QUINELLA = 'quinella'
    EXACTA = 'exacta'
    TRIFECTA = 'trifecta'


BET_SELECTION_SIZE = {
    BetType.WIN: 1,
    BetType.PLACE: 1,
    BetType.QUINELLA: 2,
    BetType.EXACTA: 2,
    BetType.TRIFECTA: 3,
}


@dataclass(frozen=True, slots=True)
class HorseStats:
    id: str
    name: str
    speed: int
    stamina: int
    consistency: int
    style: RunningStyle
    preferred_track: TrackCondition

    @property
    def top_speed(self):
        return TOP_SPEED_BASE + self.speed * TOP_SPEED_PER_POINT

    @property
    def energy_capacity(self):
        """Stamina 1..100 gives 0.6..1.4, so a horse with stamina 50 is about 1.0."""
        return 0.6 + self.stamina / 100 * 0.8

    @property
    def steadiness(self):
        """Consistency 1..100 gives 1.49..0.5: the higher the consistency, the fewer mishaps."""
        return 1.5 - self.consistency / 100


@dataclass(frozen=True, slots=True)
class RaceView:
    """What a PacingStrategy may look at when it picks the effort for one tick."""

    progress: float  # 0..1 of the distance covered by this horse
    rank: int  # 1 = in front, among the horses still running
    field_size: int
    gap_to_leader: float  # metres behind the leader (0 for the leader)


class RunnerState:
    __slots__ = (
        'horse',
        'position',
        'energy',
        'day_form',
        'speed_penalty',
        'penalty_ticks',
        'injury',
        'boost',
        'boost_ticks',
        'wobble',
        'finished',
        'dnf',
        'finish_time',
        'strategy',
        'track_modifier',
        'tick_energy_cost',
    )

    def __init__(self, horse, day_form, track, strategy, distance):
        self.horse = horse
        self.position = 0.0
        self.energy = 1.0
        self.day_form = day_form
        self.speed_penalty = 0.0
        self.penalty_ticks = 0  # ticks left of a temporary penalty (stumble, bad start)
        self.injury = 0.0  # permanent penalty until the end of the race
        self.boost = 0.0
        self.boost_ticks = 0
        self.wobble = 0.0
        self.finished = False
        self.dnf = False
        self.finish_time = None
        self.strategy = strategy
        self.track_modifier = track.speed_modifier(horse)
        # Energy is sized for a race of REFERENCE_DISTANCE, so a longer race tires every horse more.
        reference_ticks = REFERENCE_DISTANCE / EXPECTED_SPEED / TICK_SECONDS
        self.tick_energy_cost = ENERGY_COST_SCALE / (reference_ticks * horse.energy_capacity)

    @property
    def running(self):
        return not self.finished and not self.dnf

    def speed_at(self, effort):
        """Speed in m/s for the given effort (0.6..1.0) in the current state."""
        fatigue = 1.0
        if self.energy < FATIGUE_THRESHOLD:
            fatigue = 1.0 - FATIGUE_MAX_LOSS * (1.0 - self.energy / FATIGUE_THRESHOLD)
        modifiers = (1.0 - self.speed_penalty) * (1.0 - self.injury) * (1.0 + self.boost) * (1.0 + self.wobble)
        return self.horse.top_speed * self.day_form * self.track_modifier * effort * fatigue * modifiers


class PacingStrategy:
    """Chooses how hard a horse runs. Returns the effort, a fraction of top speed (0.6..1.0)."""

    def decide(self, runner, view):
        raise NotImplementedError


class FrontRunnerPacing(PacingStrategy):
    """Goes out hard, holds on, tries to keep the lead."""

    def decide(self, runner, view):
        if view.progress < 0.35:
            return 1.0
        if view.progress > 0.9:
            return 0.98
        return 0.935


class CloserPacing(PacingStrategy):
    """Waits at the back and makes up the ground in the last part of the race."""

    def decide(self, runner, view):
        if view.progress < 0.6:
            return 0.9
        return 1.0


class StalkerPacing(PacingStrategy):
    """Stays just behind the leaders and pushes harder when it falls back or the finish nears."""

    def decide(self, runner, view):
        if view.progress > 0.75:
            return 1.0
        effort = 0.93
        if view.rank > 3:
            effort += 0.025
        return min(effort, 1.0)


PACING = {
    RunningStyle.FRONT_RUNNER: FrontRunnerPacing(),
    RunningStyle.CLOSER: CloserPacing(),
    RunningStyle.STALKER: StalkerPacing(),
}


@dataclass(slots=True)
class RaceEvent:
    tick: int
    horse_id: str
    type: EventType
    effect: dict = field(default_factory=dict)

    def apply(self, runner):
        effect = self.effect
        if self.type == EventType.FALL:
            runner.dnf = True
        elif self.type == EventType.BURST:
            runner.boost = effect['boost']
            runner.boost_ticks = effect['ticks']
            runner.energy = max(0.0, runner.energy - effect['energy_cost'])
        elif self.type == EventType.INJURY:
            runner.injury = max(runner.injury, effect['speed_penalty'])
        else:
            runner.speed_penalty = max(runner.speed_penalty, effect['speed_penalty'])
            runner.penalty_ticks = max(runner.penalty_ticks, effect['ticks'])

    def to_dict(self):
        return {'tick': self.tick, 'horse_id': self.horse_id, 'type': self.type.value, 'effect': self.effect}


class EventGenerator:
    """Rolls random mishaps and bursts. Rates are chances per horse per race for an average
    horse; they are turned into a chance per tick. One random number per runner per tick keeps
    the stream of random numbers (and so the race) easy to reproduce."""

    BASE_RATES = {
        EventType.STUMBLE: 0.10,
        EventType.BURST: 0.10,
        EventType.INJURY: 0.03,
        EventType.FALL: 0.01,
    }
    BAD_START_RATE = 0.05

    def __init__(self, base_rates=None, bad_start_rate=None):
        self.base_rates = dict(self.BASE_RATES if base_rates is None else base_rates)
        self.bad_start_rate = self.BAD_START_RATE if bad_start_rate is None else bad_start_rate

    def roll_start(self, runner, rng):
        """The start of the race (tick 0): the only moment a bad start can happen."""
        if rng.random() < self.bad_start_rate * runner.horse.steadiness:
            return RaceEvent(0, runner.horse.id, EventType.BAD_START, {'speed_penalty': 0.5, 'ticks': 2})
        return None

    def roll(self, runner, tick, expected_ticks, rng):
        """At most one event for this runner on this tick, or None."""
        steadiness = runner.horse.steadiness
        scale = steadiness / expected_ticks
        tiredness = 1.0 + 1.5 * (1.0 - runner.energy)
        rates = self.base_rates
        fall = rates[EventType.FALL] * scale
        injury = rates[EventType.INJURY] * scale
        stumble = rates[EventType.STUMBLE] * scale * tiredness
        burst = rates[EventType.BURST] * scale if runner.energy > 0.2 else 0.0

        u = rng.random()
        if u < fall:
            return RaceEvent(tick, runner.horse.id, EventType.FALL, {})
        u -= fall
        if u < injury:
            if runner.injury:
                return None
            penalty = round(0.10 + 0.12 * rng.random(), 3)
            return RaceEvent(tick, runner.horse.id, EventType.INJURY, {'speed_penalty': penalty, 'ticks': -1})
        u -= injury
        if u < stumble:
            penalty = round(0.12 + 0.13 * rng.random(), 3)
            return RaceEvent(tick, runner.horse.id, EventType.STUMBLE, {'speed_penalty': penalty, 'ticks': 2})
        u -= stumble
        if u < burst:
            boost = round(0.04 + 0.04 * rng.random(), 3)
            return RaceEvent(tick, runner.horse.id, EventType.BURST, {'boost': boost, 'ticks': 3, 'energy_cost': 0.04})
        return None


@dataclass(slots=True)
class RaceResult:
    finishing_order: list  # horse ids of the horses that finished, winner first
    dnf: list  # horse ids that did not finish
    finish_times: dict  # horse id -> seconds, finished horses only
    events: list
    day_forms: dict  # horse id -> form used in this race
    trajectory: list  # [{'tick': n, 'positions': {horse id: metres}}], empty when not recorded

    def to_dict(self):
        return {
            'finishing_order': self.finishing_order,
            'dnf': self.dnf,
            'finish_times': self.finish_times,
            'events': [e.to_dict() for e in self.events],
            'day_forms': self.day_forms,
            'trajectory': self.trajectory,
        }


class RaceSimulator:
    def __init__(self, seed, distance, track, event_generator=None):
        if distance <= 0:
            raise ValueError('distance must be positive')
        self.seed = seed
        self.distance = distance
        self.track = TrackCondition(track)
        self.events = event_generator or EventGenerator()

    def draw_day_forms(self, horses, rng):
        forms = {}
        for horse in horses:
            sigma = DAY_FORM_SIGMA * horse.steadiness
            forms[horse.id] = min(DAY_FORM_MAX, max(DAY_FORM_MIN, rng.gauss(1.0, sigma)))
        return forms

    def run(self, horses, day_forms=None, record=True):
        """Runs the race. `day_forms` (horse id -> form) is drawn from the seed when not given.
        `record=False` skips the trajectory, which is what the odds simulations use."""
        horses = list(horses)
        if len(horses) < MIN_FIELD:
            raise ValueError('a race needs at least two horses')
        if len({h.id for h in horses}) != len(horses):
            raise ValueError('horse ids must be unique')

        rng = random.Random(self.seed)
        drawn = self.draw_day_forms(horses, rng)  # always drawn, so the random stream is the same either way
        forms = drawn if day_forms is None else day_forms
        distance = self.distance
        expected_ticks = distance / EXPECTED_SPEED / TICK_SECONDS
        runners = [RunnerState(h, forms[h.id], self.track, PACING[h.style], distance) for h in horses]
        field_size = len(runners)
        events = []
        trajectory = []

        for runner in runners:
            event = self.events.roll_start(runner, rng)
            if event:
                events.append(event)
                event.apply(runner)

        for tick in range(1, MAX_TICKS + 1):
            standing = sorted((r for r in runners if r.running), key=lambda r: -r.position)
            if not standing:
                break
            leader = standing[0].position
            ranks = {id(r): i + 1 for i, r in enumerate(standing)}

            for runner in runners:
                if not runner.running:
                    continue
                horse = runner.horse
                view = RaceView(runner.position / distance, ranks[id(runner)], field_size, leader - runner.position)
                effort = min(1.0, max(0.6, runner.strategy.decide(runner, view)))

                event = self.events.roll(runner, tick, expected_ticks, rng)
                if event:
                    events.append(event)
                    event.apply(runner)
                    if runner.dnf:
                        continue

                runner.wobble = WOBBLE_MEMORY * runner.wobble + rng.gauss(0.0, WOBBLE_SIGMA * horse.steadiness)
                speed = runner.speed_at(effort)
                runner.energy = max(0.0, runner.energy - runner.tick_energy_cost * effort**3)
                step = speed * TICK_SECONDS
                before = runner.position
                if before + step >= distance:
                    runner.finished = True
                    runner.position = float(distance)
                    runner.finish_time = ((tick - 1) + (distance - before) / step) * TICK_SECONDS
                else:
                    runner.position = before + step

                if runner.penalty_ticks > 0:
                    runner.penalty_ticks -= 1
                    if runner.penalty_ticks == 0:
                        runner.speed_penalty = 0.0
                if runner.boost_ticks > 0:
                    runner.boost_ticks -= 1
                    if runner.boost_ticks == 0:
                        runner.boost = 0.0

            if record:
                trajectory.append({'tick': tick, 'positions': {r.horse.id: round(r.position, 1) for r in runners}})

        finished = sorted((r for r in runners if r.finished), key=lambda r: r.finish_time)
        return RaceResult(
            finishing_order=[r.horse.id for r in finished],
            dnf=[r.horse.id for r in runners if not r.finished],
            finish_times={r.horse.id: round(r.finish_time, 3) for r in finished},
            events=events,
            day_forms={r.horse.id: round(r.day_form, 3) for r in runners},
            trajectory=trajectory,
        )


class OddsTable:
    """Odds from a set of simulated races. Keeps the top three of every simulated race."""

    def __init__(self, horse_ids, sampled_top3, margin, min_odds, max_odds):
        self.horse_ids = list(horse_ids)
        self.sampled_top3 = sampled_top3
        self.margin = margin
        self.min_odds = min_odds
        self.max_odds = max_odds

    @property
    def simulations(self):
        return len(self.sampled_top3)

    def probability(self, bet_type, selection):
        selection = self._check(bet_type, selection)
        hits = sum(1 for top3 in self.sampled_top3 if BetEvaluator.top3_wins(bet_type, selection, top3))
        return hits / self.simulations

    def odds_for(self, bet_type, selection):
        probability = self.probability(bet_type, selection)
        if probability == 0:
            return self.max_odds
        odds = (1.0 - self.margin) / probability
        return round(min(self.max_odds, max(self.min_odds, odds)), 2)

    def win_odds(self):
        return {h: self.odds_for(BetType.WIN, [h]) for h in self.horse_ids}

    def place_odds(self):
        return {h: self.odds_for(BetType.PLACE, [h]) for h in self.horse_ids}

    def _check(self, bet_type, selection):
        bet_type = BetType(bet_type)
        selection = list(selection)
        if len(selection) != BET_SELECTION_SIZE[bet_type]:
            raise ValueError(f'{bet_type.value} needs {BET_SELECTION_SIZE[bet_type]} horse(s)')
        if len(set(selection)) != len(selection):
            raise ValueError('a horse can be chosen only once')
        unknown = [h for h in selection if h not in self.horse_ids]
        if unknown:
            raise ValueError(f'unknown horse: {unknown[0]}')
        return selection


class OddsCalculator:
    """Runs many simulations with seeds derived from the race seed and turns frequencies into odds.
    odds = (1 - margin) / probability, kept between min_odds and max_odds; a result that never
    happened in the simulations gets max_odds."""

    def __init__(self, simulations=1000, margin=0.10, min_odds=1.01, max_odds=100.0):
        if simulations < 1:
            raise ValueError('simulations must be at least 1')
        self.simulations = simulations
        self.margin = margin
        self.min_odds = min_odds
        self.max_odds = max_odds

    def compute(self, horses, track, seed, distance, day_forms=None):
        """Odds for the field. When `day_forms` is given (horse id -> form) every simulation uses
        it, so the odds match the forms the players are shown; otherwise each simulation draws its own."""
        horses = list(horses)
        master = random.Random(seed)
        sampled = []
        for _ in range(self.simulations):
            sim = RaceSimulator(master.getrandbits(63), distance, track)
            result = sim.run(horses, day_forms=day_forms, record=False)
            sampled.append(tuple(result.finishing_order[:PLACE_SLOTS]))
        return OddsTable([h.id for h in horses], sampled, self.margin, self.min_odds, self.max_odds)


class BetEvaluator:
    """Decides whether a bet won. Horses that did not finish are not in finishing_order,
    so a bet that includes one of them loses."""

    @staticmethod
    def is_winning(bet_type, selection, result):
        return BetEvaluator.top3_wins(bet_type, list(selection), tuple(result.finishing_order[:PLACE_SLOTS]))

    @staticmethod
    def top3_wins(bet_type, selection, top3):
        bet_type = BetType(bet_type)
        if bet_type == BetType.WIN:
            return len(top3) >= 1 and top3[0] == selection[0]
        if bet_type == BetType.PLACE:
            return selection[0] in top3
        if bet_type == BetType.QUINELLA:
            return len(top3) >= 2 and set(top3[:2]) == set(selection)
        if bet_type == BetType.EXACTA:
            return len(top3) >= 2 and list(top3[:2]) == list(selection)
        if bet_type == BetType.TRIFECTA:
            return len(top3) == 3 and list(top3) == list(selection)
        raise ValueError(f'unknown bet type: {bet_type}')
