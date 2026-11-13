from django.urls import path

from apps.bots.views import (
    BotBindingAdminListView,
    BotBindingRotateTokenView,
    BotBindingSelfView,
    BotDailySummaryView,
)

urlpatterns = [
    path("bot/binding/", BotBindingSelfView.as_view(), name="bot-binding-self"),
    path(
        "bot/binding/rotate-token/",
        BotBindingRotateTokenView.as_view(),
        name="bot-binding-rotate-token",
    ),
    path("bot/daily-summary/", BotDailySummaryView.as_view(), name="bot-daily-summary"),
    path("bot/bindings/", BotBindingAdminListView.as_view(), name="bot-binding-admin-list"),
]
