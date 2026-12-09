from rest_framework import serializers


class LeaderboardEntrySerializer(serializers.Serializer):
    """Built from leaderboard.services.top_players()."""

    rank = serializers.IntegerField(help_text='Place on the list, starting at 1.')
    display_name = serializers.CharField(help_text="The player's display name, or the username if none is set.")
    balance = serializers.IntegerField(help_text='Chips on the wallet.')
    is_current_player = serializers.BooleanField(
        help_text='True only for the logged-in player; always false for a visitor who is not logged in.',
    )
