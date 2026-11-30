"""
SaaS URL configuration (`APP_MODE=saas` / rapidopack.es).
Excludes all physical store `storefront/` routes so /tienda/, /como-comprar/,
and /go/whatsapp/ return 404 while GET / serves a 200 OK SaaS landing page.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path, re_path

from config.urls import _serve_testing_media
from inventory.admin import admin_site
from inventory.views_saas import saas_landing_view, saas_privacy_view, saas_terms_view

urlpatterns = [
    path("admin/", admin_site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    path("", saas_landing_view, name="saas_landing"),
    path("privacy/", saas_privacy_view, name="saas_privacy"),
    path("terms/", saas_terms_view, name="saas_terms"),
    path("", include("inventory.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
elif settings.IS_TESTING:
    media_prefix = settings.MEDIA_URL.lstrip("/")
    urlpatterns += [
        re_path(rf"^{media_prefix}(?P<path>.*)$", _serve_testing_media),
    ]
