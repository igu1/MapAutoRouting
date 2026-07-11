from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("transport/", include("apps.transport.urls")),
    path("", include("apps.transport.urls")),
]
