from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.pricing.views import ExchangeRateViewSet, PricingRuleViewSet, QuoteDraftViewSet

router = DefaultRouter()
router.register("pricing/rules", PricingRuleViewSet, basename="pricing-rules")
router.register("pricing/exchange-rates", ExchangeRateViewSet, basename="pricing-exchange-rates")
router.register("pricing/quote-drafts", QuoteDraftViewSet, basename="pricing-quote-drafts")

urlpatterns = [
    path("", include(router.urls)),
]
