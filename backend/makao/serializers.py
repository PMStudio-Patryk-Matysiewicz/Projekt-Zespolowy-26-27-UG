"""Request and response shapes of the makao endpoints, as in docs/api/makao.yaml."""

from rest_framework import serializers

from .services import BOT_DIFFICULTIES, MAX_BOTS, MAX_FEE, MIN_BOTS, MIN_FEE


class StartGameSerializer(serializers.Serializer):
    fee = serializers.IntegerField(min_value=MIN_FEE, max_value=MAX_FEE)
    bot_count = serializers.IntegerField(min_value=MIN_BOTS, max_value=MAX_BOTS, default=1)
    difficulty = serializers.ChoiceField(choices=BOT_DIFFICULTIES, default='easy')


class PlaySerializer(serializers.Serializer):
    cards = serializers.ListField(child=serializers.CharField(max_length=3), min_length=1, max_length=4)
    demand = serializers.CharField(
        max_length=2, required=False, allow_null=True,
        help_text='Jack: the demanded rank (5-10). Ace: the demanded suit (C, D, H or S).',
    )
    makao = serializers.BooleanField(
        default=False, help_text='Say Makao when one card is left; forgetting it costs 5 cards.',
    )


class MakaoPlayerSerializer(serializers.Serializer):
    id = serializers.CharField(help_text='`player` for the logged-in player, `bot-1`, `bot-2`... for bots.')
    cards = serializers.IntegerField(help_text='Number of cards in hand.')


class DemandSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=['rank', 'suit'])
    value = serializers.CharField()
    turns_left = serializers.IntegerField(required=False)


class ActionsSerializer(serializers.Serializer):
    play = serializers.ListField(child=serializers.CharField(), help_text='Cards that may start a play now.')
    draw = serializers.BooleanField()
    wait = serializers.BooleanField(help_text='True when a 4 was played on the player and only a 4 or waiting is left.')


class ResultSerializer(serializers.Serializer):
    won = serializers.BooleanField()
    payout = serializers.IntegerField(help_text='Chips credited: the whole pool for the winner, otherwise 0.')
    net = serializers.IntegerField(help_text='payout - fee.')


class MakaoGameSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    bot_difficulty = serializers.ChoiceField(choices=BOT_DIFFICULTIES)
    fee = serializers.IntegerField()
    pool = serializers.IntegerField(help_text='fee * (bots + 1): what the winner takes.')
    balance = serializers.IntegerField()
    phase = serializers.ChoiceField(choices=['playing', 'finished'])
    players = MakaoPlayerSerializer(many=True)
    hand = serializers.ListField(child=serializers.CharField())
    top = serializers.CharField(help_text='The top card of the discard pile.')
    pile = serializers.IntegerField(help_text='Cards left in the draw pile.')
    turn = serializers.CharField(allow_null=True)
    penalty = serializers.IntegerField(help_text='Cards the next draw takes; 0 when nothing is pending.')
    skip = serializers.IntegerField(help_text='Turns the player has to wait because of 4s.')
    demand = DemandSerializer(allow_null=True)
    actions = ActionsSerializer()
    winner = serializers.CharField(allow_null=True)
    log = serializers.ListField(
        child=serializers.DictField(), help_text='The last moves, oldest first: player, action and its details.',
    )
    result = ResultSerializer(allow_null=True)
