from django.urls import path

from .views import RaceCreateView, RaceDetailView

urlpatterns = [
    path('races', RaceCreateView.as_view(), name='racing-race-create'),
    path('races/<int:pk>', RaceDetailView.as_view(), name='racing-race-detail'),
]
