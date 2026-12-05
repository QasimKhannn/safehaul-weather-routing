from django.urls import include, path, re_path

from trips.api.errors import not_found

urlpatterns = [
    path("api/", include("trips.api.urls")),
    # Last: any other path gets contract JSON, even with DEBUG on (handler404 is DEBUG-off only).
    re_path(r"", not_found),
]

handler500 = "trips.api.errors.server_error"
