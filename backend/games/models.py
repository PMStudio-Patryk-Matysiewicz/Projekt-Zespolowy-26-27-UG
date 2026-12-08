from django.conf import settings
from django.db import models
from django.db.models import Max, Q

FIRST_SEAT = 1
LAST_SEAT = 5
MAX_BOTS = 4


class GameSession(models.Model):
    """A blackjack table or a makao game. The game_engine state is kept in `state` (JSONB)."""

    class GameType(models.TextChoices):
        BLACKJACK = 'blackjack', 'Blackjack'
        MAKAO = 'makao', 'Makao'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        FINISHED = 'finished', 'Finished'
        ABANDONED = 'abandoned', 'Abandoned'

    class Difficulty(models.TextChoices):
        EASY = 'easy', 'Easy'
        MEDIUM = 'medium', 'Medium'
        HARD = 'hard', 'Hard'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='game_sessions')
    game_type = models.CharField(max_length=20, choices=GameType.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    bot_difficulty = models.CharField(max_length=10, choices=Difficulty.choices, null=True, blank=True)
    bot_count = models.PositiveSmallIntegerField(default=0)
    player_seat = models.PositiveSmallIntegerField(null=True, blank=True)
    state = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-id']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'game_type'],
                condition=Q(status='active'),
                name='game_session_one_active_per_game',
            ),
            models.CheckConstraint(
                condition=Q(player_seat__isnull=True) | Q(player_seat__gte=FIRST_SEAT, player_seat__lte=LAST_SEAT),
                name='game_session_seat_in_range',
            ),
            models.CheckConstraint(condition=Q(bot_count__lte=MAX_BOTS), name='game_session_bot_count_in_range'),
            models.CheckConstraint(
                condition=Q(status='active', finished_at__isnull=True) | (~Q(status='active') & Q(finished_at__isnull=False)),
                name='game_session_finished_at_matches_status',
            ),
        ]

    def __str__(self):
        return f'{self.get_game_type_display()} #{self.pk} ({self.status}) – {self.user}'


class GameRound(models.Model):
    """One round of a session; stake and payout are the player's chips, with double and split included."""

    class Result(models.TextChoices):
        WIN = 'win', 'Win'
        LOSS = 'loss', 'Loss'
        PUSH = 'push', 'Push'
        BLACKJACK = 'blackjack', 'Blackjack'

    game_session = models.ForeignKey(GameSession, on_delete=models.CASCADE, related_name='rounds')
    round_no = models.PositiveIntegerField()
    stake = models.BigIntegerField(default=0)
    payout = models.BigIntegerField(null=True, blank=True)
    result = models.CharField(max_length=10, choices=Result.choices, null=True, blank=True)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['game_session', 'round_no']
        constraints = [
            models.UniqueConstraint(fields=['game_session', 'round_no'], name='game_round_unique_round_no'),
            models.CheckConstraint(condition=Q(stake__gte=0), name='game_round_stake_non_negative'),
            models.CheckConstraint(condition=Q(payout__isnull=True) | Q(payout__gte=0), name='game_round_payout_non_negative'),
            models.CheckConstraint(
                condition=(
                    Q(payout__isnull=True, result__isnull=True, finished_at__isnull=True)
                    | Q(payout__isnull=False, result__isnull=False, finished_at__isnull=False)
                ),
                name='game_round_settled_together',
            ),
        ]

    def __str__(self):
        return f'Round {self.round_no} of session #{self.game_session_id}'

    @property
    def is_settled(self):
        return self.finished_at is not None

    def add_move(self, action, actor=None, hand_index=0, payload=None):
        """Record the next move of this round. The caller holds the session row lock, so `seq` cannot collide."""
        last = self.moves.aggregate(last=Max('seq'))['last'] or 0
        return self.moves.create(
            seq=last + 1,
            actor=actor or GameMove.PLAYER,
            hand_index=hand_index,
            action=action,
            payload=payload or {},
        )


class GameMove(models.Model):
    """A move in a round, by the player or a bot, in playing order."""

    PLAYER = 'player'

    class Action(models.TextChoices):
        BET = 'bet', 'Bet'
        HIT = 'hit', 'Hit'
        STAND = 'stand', 'Stand'
        DOUBLE = 'double', 'Double'
        SPLIT = 'split', 'Split'
        PLAY = 'play', 'Play'
        DRAW = 'draw', 'Draw'

    game_round = models.ForeignKey(GameRound, on_delete=models.CASCADE, related_name='moves')
    seq = models.PositiveIntegerField()
    actor = models.CharField(max_length=50, default=PLAYER)
    hand_index = models.PositiveSmallIntegerField(default=0)
    action = models.CharField(max_length=10, choices=Action.choices)
    payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['game_round', 'seq']
        constraints = [
            models.UniqueConstraint(fields=['game_round', 'seq'], name='game_move_unique_seq'),
        ]

    def __str__(self):
        return f'{self.seq}. {self.actor} {self.action}'
