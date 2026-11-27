"""URL routes of the recommendations app."""

from django.urls import path

from . import views

app_name = "recommendations"

urlpatterns = [
    path("what-can-i-cook/", views.ingredient_search, name="ingredient_search"),
]
