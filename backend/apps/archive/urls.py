from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.archive.views import ArchiveFileViewSet, HistoricalOrderViewSet, HistoricalQuoteViewSet

router = DefaultRouter()
router.register("archive/historical-orders", HistoricalOrderViewSet, basename="archive-historical-orders")
router.register("archive/files", ArchiveFileViewSet, basename="archive-files")
router.register("archive/historical-quotes", HistoricalQuoteViewSet, basename="archive-historical-quotes")

urlpatterns = [
    path("", include(router.urls)),
]
