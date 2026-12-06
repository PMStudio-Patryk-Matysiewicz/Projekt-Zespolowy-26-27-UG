from django.conf import settings
from django.db import models
from django.db.models import Q


class BlackjackTable(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='blackjack_table')
    seat = models.PositiveSmallIntegerField()
    state = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(seat__gte=1, seat__lte=5), name='blackjack_seat_in_range'),
        ]
