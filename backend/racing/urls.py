from django.urls import path

from .views import BetCreateView, RaceCreateView, RaceDetailView, RaceRunView

urlpatterns = [
    path('races', RaceCreateView.as_view(), name='racing-race-create'),
    path('races/<int:pk>', RaceDetailView.as_view(), name='racing-race-detail'),
    path('races/<int:pk>/bets', BetCreateView.as_view(), name='racing-race-bets'),
    path('races/<int:pk>/run', RaceRunView.as_view(), name='racing-race-run'),
]
