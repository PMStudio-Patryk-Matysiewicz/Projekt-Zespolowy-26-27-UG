from django.urls import path, re_path

from .views import (
    BlackjackActionView,
    BlackjackBetView,
    BlackjackLeaveView,
    BlackjackTableView,
)

urlpatterns = [
    path('table', BlackjackTableView.as_view(), name='blackjack-table'),
    path('table/bet', BlackjackBetView.as_view(), name='blackjack-bet'),
    re_path(
        r'^table/(?P<action>hit|stand|double|split)$',
        BlackjackActionView.as_view(),
        name='blackjack-action',
    ),
    path('table/leave', BlackjackLeaveView.as_view(), name='blackjack-leave'),
]
