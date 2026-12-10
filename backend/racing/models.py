"""Horse racing: horses, races with their starting field, and the events of a run.

The shape follows the ER diagram in docs/architecture.md. The odds and the result of a run are
stored here so a finished race can be replayed from its seed, trajectory and events; a Bet keeps
the odds it was placed at and the chips it paid out.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

MIN_STAT = 1
MAX_STAT = 100


def stat_field():
    return models.PositiveSmallIntegerField(validators=[MinValueValidator(MIN_STAT), MaxValueValidator(MAX_STAT)])


class TrackCondition(models.TextChoices):
    DRY = 'dry', 'Dry'
    WET = 'wet', 'Wet'
    MUDDY = 'muddy', 'Muddy'


class Horse(models.Model):
    """A horse the simulator can send to the start; the stats (1-100) decide how it runs."""

    class RunningStyle(models.TextChoices):
        FRONT_RUNNER = 'front_runner', 'Front runner'
        CLOSER = 'closer', 'Closer'
        STALKER = 'stalker', 'Stalker'

    name = models.CharField(max_length=50, unique=True)
    speed = stat_field()
    stamina = stat_field()
    consistency = stat_field()
    running_style = models.CharField(max_length=20, choices=RunningStyle.choices)
    preferred_track = models.CharField(max_length=10, choices=TrackCondition.choices)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']
        constraints = [
            models.CheckConstraint(
                condition=Q(speed__gte=MIN_STAT, speed__lte=MAX_STAT)
                & Q(stamina__gte=MIN_STAT, stamina__lte=MAX_STAT)
                & Q(consistency__gte=MIN_STAT, consistency__lte=MAX_STAT),
                name='horse_stats_in_range',
            ),
        ]

    def __str__(self):
        return self.name


class Race(models.Model):
    """One race created by a player. `seed`, the track and the field are enough to run it again."""

    class Status(models.TextChoices):
        OPEN = 'open', 'Open'
        FINISHED = 'finished', 'Finished'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='races')
    seed = models.BigIntegerField()
    distance = models.PositiveIntegerField(help_text='Metres.')
    track_condition = models.CharField(max_length=10, choices=TrackCondition.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN)
    trajectory = models.JSONField(null=True, blank=True, help_text='Horse positions per simulation step; for the animation only.')
    odds_snapshot = models.JSONField(null=True, blank=True, help_text='WIN and PLACE odds from the Monte Carlo run.')
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.CheckConstraint(condition=Q(distance__gt=0), name='race_distance_positive'),
            models.CheckConstraint(
                condition=Q(status='open', finished_at__isnull=True) | Q(status='finished', finished_at__isnull=False),
                name='race_finished_at_matches_status',
            ),
        ]

    def __str__(self):
        return f'Race #{self.pk} ({self.get_status_display()}, {self.distance} m)'


class RaceEntry(models.Model):
    """A horse in the starting field of a race, with its form on the day and its odds."""

    class Status(models.TextChoices):
        RUNNING = 'running', 'Running'
        FINISHED = 'finished', 'Finished'
        DNF = 'dnf', 'Did not finish'

    race = models.ForeignKey(Race, on_delete=models.CASCADE, related_name='entries')
    horse = models.ForeignKey(Horse, on_delete=models.PROTECT, related_name='entries')
    lane = models.PositiveSmallIntegerField()
    day_form = models.DecimalField(max_digits=4, decimal_places=3, default=1)
    win_odds = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    place_odds = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING)
    final_position = models.PositiveSmallIntegerField(null=True, blank=True)
    finish_time = models.DecimalField(max_digits=8, decimal_places=3, null=True, blank=True)

    class Meta:
        ordering = ['race', 'lane']
        verbose_name_plural = 'race entries'
        constraints = [
            models.UniqueConstraint(fields=['race', 'horse'], name='race_entry_unique_horse'),
            models.UniqueConstraint(fields=['race', 'lane'], name='race_entry_unique_lane'),
            models.CheckConstraint(condition=Q(lane__gte=1), name='race_entry_lane_positive'),
            models.CheckConstraint(
                condition=Q(day_form__gte='0.500', day_form__lte='1.500'), name='race_entry_day_form_in_range',
            ),
            models.CheckConstraint(
                condition=Q(win_odds__isnull=True) | Q(win_odds__gte=1), name='race_entry_win_odds_at_least_one',
            ),
            models.CheckConstraint(
                condition=Q(place_odds__isnull=True) | Q(place_odds__gte=1), name='race_entry_place_odds_at_least_one',
            ),
            models.CheckConstraint(
                condition=Q(status='finished', final_position__isnull=False, final_position__gte=1)
                | (~Q(status='finished') & Q(final_position__isnull=True)),
                name='race_entry_position_only_when_finished',
            ),
        ]

    def __str__(self):
        return f'{self.horse} in lane {self.lane} of race #{self.race_id}'


class RaceEvent(models.Model):
    """Something that happened to a horse during a run; the source of truth for the event statistics."""

    class Type(models.TextChoices):
        STUMBLE = 'stumble', 'Stumble'
        BURST = 'burst', 'Burst of speed'
        INJURY = 'injury', 'Injury'
        FALL = 'fall', 'Fall'
        BAD_START = 'bad_start', 'Bad start'

    race = models.ForeignKey(Race, on_delete=models.CASCADE, related_name='events')
    race_entry = models.ForeignKey(RaceEntry, on_delete=models.CASCADE, related_name='events')
    tick = models.PositiveIntegerField(help_text='Simulation step.')
    type = models.CharField(max_length=20, choices=Type.choices)
    effect = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['race', 'tick', 'id']

    def __str__(self):
        return f'{self.get_type_display()} at step {self.tick} (race #{self.race_id})'


class Bet(models.Model):
    """A bet on a horse of an open race. The stake is taken when it is placed; a win is paid when
    the race is run. `odds_at_bet` is the decimal odds of the entry at that moment."""

    class Type(models.TextChoices):
        WIN = 'win', 'Win'
        PLACE = 'place', 'Place'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        WON = 'won', 'Won'
        LOST = 'lost', 'Lost'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='bets')
    race = models.ForeignKey(Race, on_delete=models.CASCADE, related_name='bets')
    bet_type = models.CharField(max_length=10, choices=Type.choices)
    amount = models.BigIntegerField(help_text='Stake in chips.')
    odds_at_bet = models.DecimalField(max_digits=8, decimal_places=2)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    payout = models.BigIntegerField(null=True, blank=True, help_text='Chips paid back including the stake; 0 for a lost bet.')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']
        constraints = [
            models.CheckConstraint(condition=Q(amount__gt=0), name='bet_amount_positive'),
            models.CheckConstraint(condition=Q(odds_at_bet__gte=1), name='bet_odds_at_least_one'),
            models.CheckConstraint(
                condition=Q(status='pending', payout__isnull=True)
                | Q(status='won', payout__isnull=False, payout__gt=0)
                | Q(status='lost', payout=0),
                name='bet_payout_matches_status',
            ),
        ]

    def __str__(self):
        return f'{self.get_bet_type_display()} bet of {self.amount} on race #{self.race_id} ({self.get_status_display()})'


class BetSelection(models.Model):
    """The horse a bet is on. WIN and PLACE have exactly one; combination bets will have more."""

    bet = models.ForeignKey(Bet, on_delete=models.CASCADE, related_name='selections')
    race_entry = models.ForeignKey(RaceEntry, on_delete=models.CASCADE, related_name='selections')
    position = models.PositiveSmallIntegerField(null=True, blank=True, help_text='Only for bets where the order counts.')

    class Meta:
        ordering = ['bet', 'id']
        constraints = [
            models.UniqueConstraint(fields=['bet', 'race_entry'], name='bet_selection_unique_entry'),
        ]

    def __str__(self):
        return f'{self.race_entry} in bet #{self.bet_id}'
