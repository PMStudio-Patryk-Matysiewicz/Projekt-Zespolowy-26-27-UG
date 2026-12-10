from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Race
from .serializers import RaceSerializer, RacingDetailSerializer
from .services import NotEnoughHorses, create_race


def race_queryset(user):
    return Race.objects.filter(user=user).prefetch_related('entries__horse', 'events')


@extend_schema(tags=['racing'])
class RaceCreateView(APIView):
    @extend_schema(
        operation_id='racing_races_create',
        summary='Open a new race with its odds',
        description=(
            'Picks 6 to 8 active horses, the distance and the track from a fresh seed, draws the day form '
            'of every horse and calculates WIN and PLACE odds with a Monte Carlo run (1,000 simulations). '
            'The request has no body. The seed is never sent to the client.'
        ),
        request=None,
        responses={201: RaceSerializer, 503: RacingDetailSerializer},
    )
    def post(self, request):
        try:
            race = create_race(request.user)
        except NotEnoughHorses:
            return Response(
                {'detail': 'Not enough active horses to start a race.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(RaceSerializer(race_queryset(request.user).get(pk=race.pk)).data, status=status.HTTP_201_CREATED)


@extend_schema(tags=['racing'])
class RaceDetailView(APIView):
    @extend_schema(
        operation_id='racing_races_retrieve',
        summary='Get one of the player\'s races',
        description=(
            'An open race shows the field, the day forms and the odds; `trajectory` is null and `events` is empty '
            'until the race has been run. A race of another player is a 404.'
        ),
        responses={200: RaceSerializer, 404: RacingDetailSerializer},
    )
    def get(self, request, pk):
        race = get_object_or_404(race_queryset(request.user), pk=pk)
        return Response(RaceSerializer(race).data)
