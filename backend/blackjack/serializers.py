from rest_framework import serializers

from .services import MAX_BET, MIN_BET


class OpenTableSerializer(serializers.Serializer):
    seat = serializers.IntegerField(min_value=1, max_value=5)


class BetSerializer(serializers.Serializer):
    amount = serializers.IntegerField(min_value=MIN_BET, max_value=MAX_BET)


class ActionSerializer(serializers.Serializer):
    hand = serializers.IntegerField(min_value=0)


class HandViewSerializer(serializers.Serializer):
    cards = serializers.ListField(child=serializers.CharField())
    total = serializers.IntegerField()
    soft = serializers.BooleanField()
    bet = serializers.IntegerField()
    doubled = serializers.BooleanField()
    result = serializers.ChoiceField(choices=('win', 'loss', 'push', 'blackjack'), allow_null=True)
    payout = serializers.IntegerField(allow_null=True)


class DealerViewSerializer(serializers.Serializer):
    cards = serializers.ListField(child=serializers.CharField(allow_null=True))
    total = serializers.IntegerField()


class TurnSerializer(serializers.Serializer):
    seat = serializers.CharField()
    hand = serializers.IntegerField()


class ShoeSerializer(serializers.Serializer):
    remaining = serializers.IntegerField()
    reshuffled = serializers.BooleanField()


class BlackjackTableSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    seat = serializers.IntegerField()
    min_bet = serializers.IntegerField()
    max_bet = serializers.IntegerField()
    balance = serializers.IntegerField()
    phase = serializers.ChoiceField(choices=('betting', 'player_turns', 'settled'))
    round_no = serializers.IntegerField()
    seats = serializers.ListField(child=serializers.CharField())
    turn = TurnSerializer(allow_null=True)
    actions = serializers.ListField(child=serializers.ChoiceField(choices=('hit', 'stand', 'double', 'split')))
    dealer = DealerViewSerializer()
    hands = serializers.DictField(child=serializers.ListField(child=HandViewSerializer()))
    shoe = ShoeSerializer()
