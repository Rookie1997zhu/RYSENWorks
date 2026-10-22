from django.urls import path

from apps.hs_codes.views import HsDetailView, HsMetaView, HsSearchView, HsTariffView, HsTreeView
from apps.hs_vectors.views import HsAiSearchView, HsImportConfirmView, HsImportUploadView, HsRecommendationView

urlpatterns = [
    path("hs/search/", HsSearchView.as_view(), name="hs_search"),
    path("hs/ai-search/", HsAiSearchView.as_view(), name="hs_ai_search"),
    path("hs/recommendations/", HsRecommendationView.as_view(), name="hs_recommendations"),
    path("hs/imports/", HsImportUploadView.as_view(), name="hs_import_upload"),
    path("hs/imports/<str:import_id>/", HsImportConfirmView.as_view(), name="hs_import_confirm"),
    path("hs/tree/", HsTreeView.as_view(), name="hs_tree"),
    path("hs/meta/", HsMetaView.as_view(), name="hs_meta"),
    path("hs/codes/<str:hs_code>/", HsDetailView.as_view(), name="hs_detail"),
    path("hs/codes/<str:hs_code>/tariffs/", HsTariffView.as_view(), name="hs_tariffs"),
]
