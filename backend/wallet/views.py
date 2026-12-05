from datetime import timedelta

from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Transaction, Wallet
from .pagination import TransactionPagination
from .serializers import (
    BonusAlreadyClaimedSerializer,
    DailyBonusSerializer,
    TransactionSerializer,
    WalletSerializer,
)
from .services import (
    BonusAlreadyClaimed,
    bonus_status,
    claim_daily_bonus,
    wallet_summary,
)


@extend_schema(tags=['wallet'], summary="Logged-in player's chip balance, 7-day result and daily bonus state")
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


MAX_DAYS = 90


@extend_schema(
    tags=['wallet'],
    summary="Logged-in player's transaction history, newest first",
    parameters=[
        OpenApiParameter(
            'type', str, enum=Transaction.Type.values, many=True,
            description='Only entries of this type; repeat the parameter to allow several.',
        ),
        OpenApiParameter(
            'days', int,
            description=(
                f'Only entries from the last N days (1-{MAX_DAYS}). With this parameter the response is '
                'a plain array with no pagination (what the wallet page reads); without it the list is paginated.'
            ),
        ),
    ],
)
class TransactionListView(generics.ListAPIView):
    serializer_class = TransactionSerializer
    pagination_class = TransactionPagination

    def get_queryset(self):
        queryset = Transaction.objects.filter(wallet__user=self.request.user).order_by('-created_at', '-id')
        types = self.request.query_params.getlist('type')
        invalid = [value for value in types if value not in Transaction.Type.values]
        if invalid:
            allowed = ', '.join(Transaction.Type.values)
            raise serializers.ValidationError({'type': [f'Unknown type: {", ".join(invalid)}. Allowed: {allowed}.']})
        if types:
            queryset = queryset.filter(type__in=types)
        days = self.requested_days()
        if days is not None:
            queryset = queryset.filter(created_at__gte=timezone.now() - timedelta(days=days))
        return queryset

    def requested_days(self):
        raw = self.request.query_params.get('days')
        if raw is None:
            return None
        if not raw.isdecimal() or not 1 <= int(raw) <= MAX_DAYS:
            raise serializers.ValidationError({'days': [f'Must be a whole number from 1 to {MAX_DAYS}.']})
        return int(raw)

    def paginate_queryset(self, queryset):
        # `days` asks for a time window, returned whole as a plain array (the window is bounded by MAX_DAYS).
        if self.requested_days() is not None:
            return None
        return super().paginate_queryset(queryset)
