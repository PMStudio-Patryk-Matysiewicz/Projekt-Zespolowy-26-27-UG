from django.urls import path

from .views import (
    MakaoDrawView,
    MakaoGameView,
    MakaoLeaveView,
    MakaoPlayView,
    MakaoWaitView,
)

urlpatterns = [
    path('game', MakaoGameView.as_view(), name='makao-game'),
    path('game/play', MakaoPlayView.as_view(), name='makao-play'),
    path('game/draw', MakaoDrawView.as_view(), name='makao-draw'),
    path('game/wait', MakaoWaitView.as_view(), name='makao-wait'),
    path('game/leave', MakaoLeaveView.as_view(), name='makao-leave'),
]
