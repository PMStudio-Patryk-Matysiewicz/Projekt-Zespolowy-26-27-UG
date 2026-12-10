"""Response shapes of the racing endpoints, as in docs/api/racing.yaml."""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from game_engine.racing import TICK_SECONDS

from .models import Bet, Horse, Race, RaceEntry, RaceEvent


class RacingDetailSerializer(serializers.Serializer):
    detail = serializers.CharField()


class HorseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Horse
        fields = ['id', 'name', 'speed', 'stamina', 'consistency', 'running_style', 'preferred_track']
        read_only_fields = fields


class RaceEntrySerializer(serializers.ModelSerializer):
    horse = HorseSerializer(read_only=True)
    day_form = serializers.FloatField(read_only=True)
    win_odds = serializers.FloatField(read_only=True, allow_null=True)
    place_odds = serializers.FloatField(read_only=True, allow_null=True)
    finish_time = serializers.FloatField(read_only=True, allow_null=True)

    class Meta:
        model = RaceEntry
        fields = [
            'id', 'lane', 'horse', 'day_form', 'win_odds', 'place_odds', 'status', 'final_position', 'finish_time',
        ]
        read_only_fields = fields


class RaceEventSerializer(serializers.ModelSerializer):
    entry = serializers.IntegerField(source='race_entry_id', read_only=True)
    effect = serializers.DictField(read_only=True)

    class Meta:
        model = RaceEvent
        fields = ['tick', 'entry', 'type', 'effect']
        read_only_fields = fields


class RacingBetSerializer(serializers.ModelSerializer):
    entry = serializers.SerializerMethodField()
    odds = serializers.FloatField(source='odds_at_bet', read_only=True)

    class Meta:
        model = Bet
        fields = ['id', 'bet_type', 'entry', 'amount', 'odds', 'status', 'payout', 'created_at']
        read_only_fields = fields

    @extend_schema_field(serializers.IntegerField())
    def get_entry(self, bet):
        # WIN and PLACE bets have one selection; the horses are read from the prefetched rows.
        return bet.selections.all()[0].race_entry_id


class RacingPlacedBetSerializer(RacingBetSerializer):
    balance = serializers.IntegerField(read_only=True)

    class Meta(RacingBetSerializer.Meta):
        fields = [*RacingBetSerializer.Meta.fields, 'balance']
        read_only_fields = fields


class RacingBetRequestSerializer(serializers.Serializer):
    bet_type = serializers.ChoiceField(choices=Bet.Type.choices)
    entry = serializers.IntegerField(help_text='Id of the race entry (the horse in its lane) the bet is on.')
    amount = serializers.IntegerField()


class RaceSerializer(serializers.ModelSerializer):
    entries = RaceEntrySerializer(many=True, read_only=True)
    bets = RacingBetSerializer(many=True, read_only=True)
    events = RaceEventSerializer(many=True, read_only=True)
    trajectory = serializers.ListField(child=serializers.DictField(), read_only=True, allow_null=True)
    tick_seconds = serializers.SerializerMethodField()

    class Meta:
        model = Race
        fields = [
            'id', 'status', 'distance', 'track_condition', 'created_at', 'finished_at',
            'tick_seconds', 'entries', 'bets', 'trajectory', 'events',
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.FloatField())
    def get_tick_seconds(self, race):
        return TICK_SECONDS
