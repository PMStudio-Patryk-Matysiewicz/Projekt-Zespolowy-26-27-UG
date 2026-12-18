from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from wallet.services import InsufficientFunds

from .serializers import (
    ActionSerializer,
    BetSerializer,
    BlackjackTableSerializer,
    DetailSerializer,
    OpenTableSerializer,
)
from .services import (
    InvalidBet,
    InvalidBots,
    InvalidMove,
    NoOpenTable,
    RoundInProgress,
    TableAlreadyOpen,
    get_table,
    leave_table,
    open_table,
    place_bet,
    play_action,
    table_view,
)

NO_TABLE = {'detail': 'No open blackjack table.'}
FINISH_ROUND = {'detail': 'Finish the current round first.'}


def table_response(user, http_status=status.HTTP_200_OK):
    """The player's open table in the shape of BlackjackTable (docs/api/blackjack.yaml)."""
    return Response(BlackjackTableSerializer(table_view(get_table(user))).data, status=http_status)


@extend_schema(tags=['blackjack'])
class BlackjackTableView(APIView):
    @extend_schema(
        operation_id='blackjack_table_retrieve',
        summary='Get the player\'s open table',
        responses={200: BlackjackTableSerializer, 404: DetailSerializer},
    )
    def get(self, request):
        try:
            return table_response(request.user)
        except NoOpenTable:
            return Response(NO_TABLE, status=status.HTTP_404_NOT_FOUND)

    @extend_schema(
        operation_id='blackjack_table_open',
        summary='Open a table at a seat from 1 to 5, with 0–4 bots',
        description=(
            'The bots take the lowest free seats and play automatically in seat order; EASY bots bet flat, '
            'MEDIUM and HARD bots size the bet from the Hi-Lo true count; HARD bots play from a Q-learning table.'
        ),
        request=OpenTableSerializer,
        responses={201: BlackjackTableSerializer, 409: DetailSerializer},
    )
    def post(self, request):
        serializer = OpenTableSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            open_table(request.user, data['seat'], data['bot_count'], data['difficulty'])
        except TableAlreadyOpen:
            return Response({'detail': 'A blackjack table is already open.'}, status=status.HTTP_409_CONFLICT)
        except InvalidBots as error:
            raise serializers.ValidationError({'bot_count': [str(error)]}) from error
        return table_response(request.user, status.HTTP_201_CREATED)


@extend_schema(tags=['blackjack'])
class BlackjackBetView(APIView):
    @extend_schema(
        operation_id='blackjack_table_bet',
        summary='Place a bet and deal a round',
        description=(
            'Takes the stake from the wallet (a `bet` transaction) and deals two cards to the player and the '
            'dealer. If someone has blackjack the round is settled at once and the payout is already credited.'
        ),
        request=BetSerializer,
        responses={200: BlackjackTableSerializer, 404: DetailSerializer, 409: DetailSerializer},
    )
    def post(self, request):
        serializer = BetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            place_bet(request.user, serializer.validated_data['amount'])
        except NoOpenTable:
            return Response(NO_TABLE, status=status.HTTP_404_NOT_FOUND)
        except RoundInProgress:
            return Response(FINISH_ROUND, status=status.HTTP_409_CONFLICT)
        except InsufficientFunds:
            raise serializers.ValidationError({'amount': ['Za mało żetonów.']}) from None
        except InvalidBet as error:
            raise serializers.ValidationError({'amount': [str(error)]}) from error
        return table_response(request.user)


@extend_schema(tags=['blackjack'])
class BlackjackActionView(APIView):
    @extend_schema(
        operation_id='blackjack_table_action',
        summary='Play hit, stand, double or split on the hand that has the turn',
        description=(
            'Only the actions listed in `actions` are legal. Double and split take another stake equal to the '
            'hand\'s bet from the wallet. When the last hand finishes the dealer plays and the round is settled: '
            'payouts are credited as `win` (more than the stake back) or `refund` (push) transactions.'
        ),
        parameters=[
            OpenApiParameter(
                'action', OpenApiTypes.STR, OpenApiParameter.PATH, enum=['hit', 'stand', 'double', 'split'],
            ),
        ],
        request=ActionSerializer,
        responses={200: BlackjackTableSerializer, 404: DetailSerializer},
    )
    def post(self, request, action):
        serializer = ActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            play_action(request.user, action, serializer.validated_data['hand'])
        except NoOpenTable:
            return Response(NO_TABLE, status=status.HTTP_404_NOT_FOUND)
        except InsufficientFunds:
            raise serializers.ValidationError({'hand': ['Za mało żetonów na ten ruch.']}) from None
        except InvalidMove as error:
            raise serializers.ValidationError({'hand': [str(error)]}) from error
        return table_response(request.user)


@extend_schema(tags=['blackjack'])
class BlackjackLeaveView(APIView):
    @extend_schema(
        operation_id='blackjack_table_leave',
        summary='Leave the table between rounds',
        description='Closes the session (`finished`); the rounds and moves stay in the history.',
        request=None,
        responses={204: None, 404: DetailSerializer, 409: DetailSerializer},
    )
    def post(self, request):
        try:
            leave_table(request.user)
        except NoOpenTable:
            return Response(NO_TABLE, status=status.HTTP_404_NOT_FOUND)
        except RoundInProgress:
            return Response(FINISH_ROUND, status=status.HTTP_409_CONFLICT)
        return Response(status=status.HTTP_204_NO_CONTENT)
