from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static

from apps.accounts.urls import auth_urlpatterns, user_urlpatterns
from apps.common.views import HealthView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/health/", HealthView.as_view()),
    path("api/auth/", include(auth_urlpatterns)),
    path("api/", include(user_urlpatterns)),
    path("api/", include("apps.catalog.urls")),
    path("api/", include("apps.orders.urls")),
    path("api/", include("apps.inventory.urls")),
    path("api/", include("apps.logistics.urls")),
    path("api/", include("apps.boms.urls")),
    path("api/", include("apps.proformas.urls")),
    path("api/", include("apps.ordersheets.urls")),
    path("api/", include("apps.notifications.urls")),
    path("api/", include("apps.calendar_events.urls")),
    path("api/", include("apps.analytics.urls")),
    path("api/console/", include("apps.console.urls")),
    path("api/", include("apps.approvals.urls")),
    path("api/", include("apps.material_arrivals.urls")),
    path("api/", include("apps.hs_codes.urls")),
    path("api/", include("apps.archive.urls")),
    path("api/", include("apps.pricing.urls")),
    path("api/", include("apps.bots.urls")),
    path("api/", include("apps.workspace.urls")),
    path("api/accounting/", include("apps.accounting.urls")),
    path("api/announcements/", include("apps.announcements.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
