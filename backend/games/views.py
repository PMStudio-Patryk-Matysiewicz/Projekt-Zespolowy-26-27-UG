from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import (
    HistoryEntrySerializer,
    HistoryPageSerializer,
    HistorySummarySerializer,
)
from .services import GAMES, entry_view, history, summary


class HistoryPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class HistoryView(APIView):
    @extend_schema(
        tags=['history'],
        summary="Logged-in player's game history, newest first, with summary stats",
        description=(
            'Settled Blackjack rounds, Makao games and settled race bets in one paginated list. The summary covers the '
            'whole history (or the chosen game), not only the current page.'
        ),
        parameters=[
            OpenApiParameter('game', str, enum=list(GAMES), description='Only one game.'),
            OpenApiParameter('page', int),
            OpenApiParameter('page_size', int, description='1-100, default 20.'),
        ],
        responses={200: HistoryPageSerializer},
    )
    def get(self, request):
        game = request.query_params.get('game')
        if game is not None and game not in GAMES:
            raise serializers.ValidationError({'game': [f'Unknown game: {game}. Allowed: {", ".join(GAMES)}.']})

        paginator = HistoryPagination()
        page = paginator.paginate_queryset(history(request.user, game), request, view=self)
        return Response({
            'summary': HistorySummarySerializer(summary(request.user, game)).data,
            'count': paginator.page.paginator.count,
            'next': paginator.get_next_link(),
            'previous': paginator.get_previous_link(),
            'results': HistoryEntrySerializer([entry_view(row) for row in page], many=True).data,
        })
