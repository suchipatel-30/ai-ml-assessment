from django.urls import path

from analyzer import views

urlpatterns = [
    path("", views.index, name="index"),
    path("api/analyze", views.api_analyze, name="api_analyze"),
    path("health", views.health, name="health"),
]
