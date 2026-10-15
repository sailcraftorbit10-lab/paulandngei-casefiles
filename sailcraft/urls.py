from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from sailcraft.media_auth import media_auth
from sailcraft.billing import billing_control, billing_api

urlpatterns = [
    path("_auth", media_auth),
    path("_billing/", billing_control),
    path("_billing/api/", billing_api),
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("cases/", include("cases.urls")),
    path("clients/", include("clients.urls")),
    path("documents/", include("documents.urls")),
    path("notifications/", include("notifications.urls")),
    path("non-litigation/", include("cases.nonlit_urls")),
    path("demand-letters/", include("cases.demand_urls")),
    path("activity/", include("dashboard.activity_urls")),
    path("", include("dashboard.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
