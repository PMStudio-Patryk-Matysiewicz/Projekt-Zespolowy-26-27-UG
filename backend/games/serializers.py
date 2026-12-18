from rest_framework import serializers

from .services import GAMES


class HistorySummarySerializer(serializers.Serializer):
    games = serializers.IntegerField()
    wins = serializers.IntegerField(help_text='Rounds won (blackjack included), makao games won and race bets won.')
    win_rate = serializers.FloatField(help_text='wins / games, from 0 to 1; 0 when there are no games.')
    staked = serializers.IntegerField()
    paid_out = serializers.IntegerField(help_text='Chips returned, stakes included.')
    net = serializers.IntegerField(help_text='paid_out - staked.')


class HistoryEntrySerializer(serializers.Serializer):
    game = serializers.ChoiceField(choices=GAMES)
    id = serializers.IntegerField(help_text='GameRound id for blackjack and makao, Bet id for racing.')
    played_at = serializers.DateTimeField(help_text='When the round was settled or the race was run.')
    stake = serializers.IntegerField(help_text='Chips staked, double and split included.')
    payout = serializers.IntegerField(help_text='Chips returned, stake included; 0 = lost.')
    result = serializers.ChoiceField(choices=['win', 'loss', 'push', 'blackjack'])
    details = serializers.DictField(
        help_text='Blackjack and makao: session_id, round_no. Racing: race_id, bet_type, horse, odds.',
    )


class HistoryPageSerializer(serializers.Serializer):
    summary = HistorySummarySerializer()
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = HistoryEntrySerializer(many=True)
