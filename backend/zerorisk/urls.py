from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from core.views import HealthView
from games.views import HistoryView
from leaderboard.views import LeaderboardView
from wallet.views import BonusClaimView, TransactionListView, WalletView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include('accounts.urls')),
    path('api/blackjack/', include('blackjack.urls')),
    path('api/makao/', include('makao.urls')),
    path('api/racing/', include('racing.urls')),
    path('api/wallet', WalletView.as_view(), name='wallet'),
    path('api/wallet/bonus', BonusClaimView.as_view(), name='wallet-bonus'),
    path('api/wallet/transactions', TransactionListView.as_view(), name='wallet-transactions'),
    path('api/leaderboard', LeaderboardView.as_view(), name='leaderboard'),
    path('api/history', HistoryView.as_view(), name='history'),
    path('api/health', HealthView.as_view(), name='health'),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
]
