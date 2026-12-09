from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import LeaderboardEntrySerializer
from .services import top_players


class LeaderboardView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        tags=['leaderboard'],
        summary='Top 20 players by chip balance (public, no login needed)',
        description='A plain array, best player first. The logged-in player\'s row has `is_current_player: true`.',
        responses={200: LeaderboardEntrySerializer(many=True)},
    )
    def get(self, request):
        return Response(LeaderboardEntrySerializer(top_players(current_user=request.user), many=True).data)
