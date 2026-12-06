from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from wallet.services import InsufficientFunds

from .serializers import (
    ActionSerializer,
    BetSerializer,
    BlackjackTableSerializer,
    OpenTableSerializer,
)
from .services import (
    InvalidMove,
    RoundInProgress,
    TableAlreadyOpen,
    get_table,
    leave_table,
    open_table,
    place_bet,
    play_action,
)


@extend_schema(tags=['blackjack'])
class BlackjackTableView(APIView):
    @extend_schema(summary='Get the logged-in player’s blackjack table', responses={200: BlackjackTableSerializer})
    def get(self, request):
        return Response(BlackjackTableSerializer(get_table(request.user)).data)

    @extend_schema(
        operation_id='blackjack_table_open',
        summary='Open a blackjack table at a seat from 1 to 5',
        request=OpenTableSerializer,
        responses={201: BlackjackTableSerializer, 409: None},
    )
    def post(self, request):
        serializer = OpenTableSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            table = open_table(request.user, serializer.validated_data['seat'])
        except TableAlreadyOpen:
            return Response({'detail': 'A blackjack table is already open.'}, status=status.HTTP_409_CONFLICT)
        return Response(BlackjackTableSerializer(table).data, status=status.HTTP_201_CREATED)


@extend_schema(tags=['blackjack'], summary='Place a bet and deal a blackjack round')
class BlackjackBetView(APIView):
    @extend_schema(
        request=BetSerializer,
        responses={200: BlackjackTableSerializer},
    )
    def post(self, request):
        serializer = BetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            table = place_bet(request.user, serializer.validated_data['amount'])
        except InsufficientFunds:
            raise serializers.ValidationError({'amount': ['Za mało żetonów.']}) from None
        except InvalidMove as exc:
            raise serializers.ValidationError({'amount': [str(exc)]}) from exc
        return Response(BlackjackTableSerializer(table).data)


@extend_schema(tags=['blackjack'], summary='Play a blackjack action on the current hand')
class BlackjackActionView(APIView):
    @extend_schema(
        operation_id='blackjack_play_action',
        request=ActionSerializer,
        responses={200: BlackjackTableSerializer},
    )
    def post(self, request, action):
        serializer = ActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            table = play_action(request.user, action, serializer.validated_data['hand'])
        except InsufficientFunds:
            raise serializers.ValidationError({'hand': ['Za mało żetonów na ten ruch.']}) from None
        except InvalidMove as exc:
            raise serializers.ValidationError({'hand': [str(exc)]}) from exc
        return Response(BlackjackTableSerializer(table).data)


@extend_schema(tags=['blackjack'], summary='Leave the blackjack table', request=None, responses={204: None, 409: None})
class BlackjackLeaveView(APIView):
    def post(self, request):
        try:
            leave_table(request.user)
        except RoundInProgress:
            return Response(
                {'detail': 'Finish the current round before leaving the table.'},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
