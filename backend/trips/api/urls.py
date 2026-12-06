from django.urls import path

from trips.api import views

urlpatterns = [
    path("health", views.health, name="health"),
    path("trips/plan", views.plan, name="trip-plan"),
    path("trips/heatmap/<str:heatmap_id>", views.heatmap, name="trip-heatmap"),
    path("places/suggest", views.place_suggestions, name="place-suggestions"),
]
