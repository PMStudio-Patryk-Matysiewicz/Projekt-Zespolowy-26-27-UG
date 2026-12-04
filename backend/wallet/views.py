from django.http import Http404
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Wallet
from .serializers import (
    BonusAlreadyClaimedSerializer,
    DailyBonusSerializer,
    WalletSerializer,
)
from .services import (
    BonusAlreadyClaimed,
    bonus_status,
    claim_daily_bonus,
    wallet_summary,
)


@extend_schema(tags=['wallet'], summary="Logged-in player's chip balance and daily bonus state")
class WalletView(generics.RetrieveAPIView):
    serializer_class = WalletSerializer

    def get_object(self):
        return wallet_summary(get_object_or_404(Wallet, user=self.request.user))


class BonusClaimView(APIView):
    @extend_schema(
        tags=['wallet'],
        summary='Daily bonus state: amount, last claim and when it can be claimed again',
        responses={200: DailyBonusSerializer},
    )
    def get(self, request):
        wallet = get_object_or_404(Wallet, user=request.user)
        return Response(DailyBonusSerializer(bonus_status(wallet)).data)

    @extend_schema(
        tags=['wallet'],
        summary='Claim the daily bonus (500 chips, once per calendar day in Europe/Warsaw)',
        request=None,
        responses={200: WalletSerializer, 409: BonusAlreadyClaimedSerializer},
    )
    def post(self, request):
        try:
            claim_daily_bonus(request.user)
        except Wallet.DoesNotExist:
            raise Http404 from None
        except BonusAlreadyClaimed as exc:
            body = BonusAlreadyClaimedSerializer(
                {'detail': 'Daily bonus already claimed.', 'next_bonus_at': exc.next_bonus_at},
            )
            return Response(body.data, status=status.HTTP_409_CONFLICT)

        wallet = Wallet.objects.get(user=request.user)
        return Response(WalletSerializer(wallet_summary(wallet)).data)
