from django.urls import path

from apps.hs_codes.views import HsDetailView, HsMetaView, HsSearchView, HsTariffView, HsTreeView

urlpatterns = [
    path("hs/search/", HsSearchView.as_view(), name="hs_search"),
    path("hs/tree/", HsTreeView.as_view(), name="hs_tree"),
    path("hs/meta/", HsMetaView.as_view(), name="hs_meta"),
    path("hs/codes/<str:hs_code>/", HsDetailView.as_view(), name="hs_detail"),
    path("hs/codes/<str:hs_code>/tariffs/", HsTariffView.as_view(), name="hs_tariffs"),
]
