"""Request and response shapes of the blackjack endpoints, as in docs/api/blackjack.yaml."""

from rest_framework import serializers

from games.models import MAX_BOTS

from .services import BOT_DIFFICULTIES, MAX_BET, MIN_BET


class OpenTableSerializer(serializers.Serializer):
    seat = serializers.IntegerField(min_value=1, max_value=5)
    bot_count = serializers.IntegerField(min_value=0, max_value=MAX_BOTS, default=0)
    difficulty = serializers.ChoiceField(choices=BOT_DIFFICULTIES, default='easy')


class BetSerializer(serializers.Serializer):
    amount = serializers.IntegerField(min_value=MIN_BET, max_value=MAX_BET)


class ActionSerializer(serializers.Serializer):
    hand = serializers.IntegerField(min_value=0)


class DetailSerializer(serializers.Serializer):
    detail = serializers.CharField()


class HandSerializer(serializers.Serializer):
    cards = serializers.ListField(child=serializers.CharField())
    total = serializers.IntegerField()
    soft = serializers.BooleanField()
    bet = serializers.IntegerField()
    doubled = serializers.BooleanField()
    result = serializers.ChoiceField(choices=['win', 'loss', 'push', 'blackjack'], allow_null=True)
    payout = serializers.IntegerField(allow_null=True)


class DealerSerializer(serializers.Serializer):
    # The hole card is null until the round is settled.
    cards = serializers.ListField(child=serializers.CharField(allow_null=True))
    total = serializers.IntegerField()


class TurnSerializer(serializers.Serializer):
    seat = serializers.CharField()
    hand = serializers.IntegerField()


class ShoeSerializer(serializers.Serializer):
    remaining = serializers.IntegerField()
    reshuffled = serializers.BooleanField()


class BotSerializer(serializers.Serializer):
    chips = serializers.IntegerField()


class BlackjackTableSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    seat = serializers.IntegerField()
    min_bet = serializers.IntegerField()
    max_bet = serializers.IntegerField()
    balance = serializers.IntegerField()
    bot_difficulty = serializers.ChoiceField(choices=BOT_DIFFICULTIES, allow_null=True)
    bots = serializers.DictField(child=BotSerializer())
    phase = serializers.ChoiceField(choices=['betting', 'player_turns', 'settled'])
    round_no = serializers.IntegerField()
    seats = serializers.ListField(child=serializers.CharField())
    turn = TurnSerializer(allow_null=True)
    actions = serializers.ListField(child=serializers.ChoiceField(choices=['hit', 'stand', 'double', 'split']))
    dealer = DealerSerializer()
    hands = serializers.DictField(child=serializers.ListField(child=HandSerializer()))
    shoe = ShoeSerializer()
