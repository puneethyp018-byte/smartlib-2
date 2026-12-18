from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("books/", include("catalogue.urls")),
    path("circulation/", include("circulation.urls")),
    path("finance/", include("finance.urls")),
    path("audit/", include("stockaudit.urls")),
    path("elibrary/", include("digital.urls")),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
