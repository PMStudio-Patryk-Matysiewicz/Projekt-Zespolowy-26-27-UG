from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from blackjack.serializers import DetailSerializer
from wallet.services import InsufficientFunds

from .serializers import (
    MakaoGameSerializer,
    PlaySerializer,
    StartGameSerializer,
)
from .services import (
    GameAlreadyOpen,
    GameFinished,
    InvalidBots,
    InvalidFee,
    InvalidMove,
    NoOpenGame,
    draw_cards,
    game_view,
    get_game,
    leave_game,
    play_cards,
    start_game,
    wait_turn,
)

NO_GAME = {'detail': 'No open makao game.'}
GAME_OVER = {'detail': 'The game is over. Leave it or start a new one.'}


def game_response(user, http_status=status.HTTP_200_OK):
    """The player's open game in the shape of MakaoGame (docs/api/makao.yaml)."""
    return Response(MakaoGameSerializer(game_view(get_game(user))).data, status=http_status)


def _move(request, move, field):
    try:
        move()
    except NoOpenGame:
        return Response(NO_GAME, status=status.HTTP_404_NOT_FOUND)
    except GameFinished:
        return Response(GAME_OVER, status=status.HTTP_409_CONFLICT)
    except InvalidMove as error:
        raise serializers.ValidationError({field: [str(error)]}) from error
    return game_response(request.user)


@extend_schema(tags=['makao'])
class MakaoGameView(APIView):
    @extend_schema(
        operation_id='makao_game_retrieve',
        summary="Get the player's open game",
        description='A finished game stays open until the player leaves it or starts a new one.',
        responses={200: MakaoGameSerializer, 404: DetailSerializer},
    )
    def get(self, request):
        try:
            return game_response(request.user)
        except NoOpenGame:
            return Response(NO_GAME, status=status.HTTP_404_NOT_FOUND)

    @extend_schema(
        operation_id='makao_game_start',
        summary='Pay the entry fee and start a game against 1-3 bots',
        description=(
            'The entry fee is taken from the wallet (a `bet` transaction). Every bot puts in the same fee, so '
            'the pool is fee * (bots + 1) and the winner gets all of it (a `win` transaction). A random player '
            'starts, and the bots that come first play at once. A finished game is closed by starting a new one.'
        ),
        request=StartGameSerializer,
        responses={201: MakaoGameSerializer, 409: DetailSerializer},
    )
    def post(self, request):
        serializer = StartGameSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            start_game(request.user, data['fee'], data['bot_count'], data['difficulty'])
        except GameAlreadyOpen:
            return Response({'detail': 'A makao game is already open.'}, status=status.HTTP_409_CONFLICT)
        except InsufficientFunds:
            raise serializers.ValidationError({'fee': ['Za mało żetonów.']}) from None
        except InvalidFee as error:
            raise serializers.ValidationError({'fee': [str(error)]}) from error
        except InvalidBots as error:
            raise serializers.ValidationError({'bot_count': [str(error)]}) from error
        return game_response(request.user, status.HTTP_201_CREATED)


@extend_schema(tags=['makao'])
class MakaoPlayView(APIView):
    @extend_schema(
        operation_id='makao_game_play',
        summary='Play one or more cards of the same rank',
        description=(
            'Only cards listed in `actions.play` can start a play. A jack needs `demand` with a rank from 5 to '
            '10, an ace needs `demand` with a suit. Send `makao: true` when the play leaves one card. After a '
            'legal play the bots move until it is the player\'s turn again or someone has won.'
        ),
        request=PlaySerializer,
        responses={200: MakaoGameSerializer, 404: DetailSerializer, 409: DetailSerializer},
    )
    def post(self, request):
        serializer = PlaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return _move(
            request, lambda: play_cards(request.user, data['cards'], data.get('demand'), data['makao']), 'cards',
        )


@extend_schema(tags=['makao'])
class MakaoDrawView(APIView):
    @extend_schema(
        operation_id='makao_game_draw',
        summary='Draw the pending penalty, or one card',
        request=None,
        responses={200: MakaoGameSerializer, 404: DetailSerializer, 409: DetailSerializer},
    )
    def post(self, request):
        return _move(request, lambda: draw_cards(request.user), 'detail')


@extend_schema(tags=['makao'])
class MakaoWaitView(APIView):
    @extend_schema(
        operation_id='makao_game_wait',
        summary='Wait out a 4 played on the player',
        request=None,
        responses={200: MakaoGameSerializer, 404: DetailSerializer, 409: DetailSerializer},
    )
    def post(self, request):
        return _move(request, lambda: wait_turn(request.user), 'detail')


@extend_schema(tags=['makao'])
class MakaoLeaveView(APIView):
    @extend_schema(
        operation_id='makao_game_leave',
        summary='Close the game',
        description='Leaving a game that is not over loses the entry fee. The round stays in the history.',
        request=None,
        responses={204: None, 404: DetailSerializer},
    )
    def post(self, request):
        try:
            leave_game(request.user)
        except NoOpenGame:
            return Response(NO_GAME, status=status.HTTP_404_NOT_FOUND)
        return Response(status=status.HTTP_204_NO_CONTENT)
