"""URL configuration for the marketplace applications."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.conf.urls.i18n import i18n_patterns
from django.urls import include, path

urlpatterns = [
<<<<<<< HEAD
    path('admin/', admin.site.urls),
    path('i18n/', include('django.conf.urls.i18n')),
    path('api/', include('apps.auths.urls')),
=======
    path("admin/", admin.site.urls),
    path("api/", include("apps.auths.urls")),
    path("api/", include("apps.orders.urls")),
    path(
        "api/products/v1/",
        include("apps.products.urls"),
    ),
    path(
        "api/",
        include("apps.reviews.urls"),
    ),
>>>>>>> 2b3632fe52d1b247a0445210188237235550c42f
]

if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )