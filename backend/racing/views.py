from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from wallet.services import InsufficientFunds

from .models import Race
from .serializers import (
    RaceSerializer,
    RacingBetRequestSerializer,
    RacingDetailSerializer,
    RacingPlacedBetSerializer,
)
from .services import (
    InvalidBet,
    NotEnoughHorses,
    RaceNotOpen,
    create_race,
    place_bet,
    run_race,
)

RACE_NOT_OPEN = {'detail': 'This race has already been run.'}


def race_queryset(user):
    return Race.objects.filter(user=user).prefetch_related('entries__horse', 'events', 'bets__selections')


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


@extend_schema(tags=['racing'])
class BetCreateView(APIView):
    @extend_schema(
        operation_id='racing_races_bets_create',
        summary='Bet on a horse of an open race',
        description=(
            'WIN (the horse finishes first) or PLACE (the horse finishes in the first three) with a stake of '
            '10 to 1,000 chips, never above the balance. The stake is taken from the wallet as a `bet` '
            'transaction in the same step that stores the bet. The odds are the ones of the entry at this moment '
            'and stay with the bet. A race takes bets until it is run.'
        ),
        request=RacingBetRequestSerializer,
        responses={201: RacingPlacedBetSerializer, 404: RacingDetailSerializer, 409: RacingDetailSerializer},
    )
    def post(self, request, pk):
        serializer = RacingBetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            bet = place_bet(request.user, pk, data['bet_type'], data['entry'], data['amount'])
        except Race.DoesNotExist:
            return Response({'detail': 'No such race.'}, status=status.HTTP_404_NOT_FOUND)
        except RaceNotOpen:
            return Response(RACE_NOT_OPEN, status=status.HTTP_409_CONFLICT)
        except InsufficientFunds:
            raise serializers.ValidationError({'amount': ['Za mało żetonów.']}) from None
        except InvalidBet as error:
            raise serializers.ValidationError({error.field: [error.message]}) from error
        bet.balance = request.user.wallet.balance
        return Response(RacingPlacedBetSerializer(bet).data, status=status.HTTP_201_CREATED)


@extend_schema(tags=['racing'])
class RaceRunView(APIView):
    @extend_schema(
        operation_id='racing_races_run',
        summary='Run the race and pay the bets',
        description=(
            'Runs the race from its seed, stores the final positions, the events and the trajectory for the '
            'animation, and settles every bet in the same step: a winning bet is paid stake times odds (rounded '
            'down to whole chips, stake included) as a `win` transaction, a lost bet pays nothing, and a horse '
            'that does not finish loses. A race is run once; a second request is a 409 and pays nothing.'
        ),
        request=None,
        responses={200: RaceSerializer, 404: RacingDetailSerializer, 409: RacingDetailSerializer},
    )
    def post(self, request, pk):
        try:
            run_race(request.user, pk)
        except Race.DoesNotExist:
            return Response({'detail': 'No such race.'}, status=status.HTTP_404_NOT_FOUND)
        except RaceNotOpen:
            return Response(RACE_NOT_OPEN, status=status.HTTP_409_CONFLICT)
        return Response(RaceSerializer(race_queryset(request.user).get(pk=pk)).data)
