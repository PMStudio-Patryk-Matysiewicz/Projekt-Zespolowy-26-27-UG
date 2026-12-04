from rest_framework import serializers


class WalletSerializer(serializers.Serializer):
    """Built from wallet.services.wallet_summary()."""

    balance = serializers.IntegerField()
    bonus_available = serializers.BooleanField(help_text='True when the daily bonus can be claimed now.')
    next_bonus_at = serializers.DateTimeField(
        allow_null=True,
        help_text='When the daily bonus becomes available again (the next midnight in Europe/Warsaw); null if it is available now.',
    )


class DailyBonusSerializer(serializers.Serializer):
    """Built from wallet.services.bonus_status()."""

    amount = serializers.IntegerField(help_text='Chips paid per claim.')
    last_claimed_at = serializers.DateTimeField(allow_null=True, help_text='Null if the player never claimed the bonus.')
    next_available_at = serializers.DateTimeField(
        allow_null=True,
        help_text='When the bonus can be claimed again (next midnight in Europe/Warsaw); null if it is available now.',
    )


class BonusAlreadyClaimedSerializer(serializers.Serializer):
    detail = serializers.CharField()
    next_bonus_at = serializers.DateTimeField()
