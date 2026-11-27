"""URL routes of the recipes app (mounted at /recipes/)."""

from django.urls import path

from . import views

app_name = "recipes"

urlpatterns = [
    path("", views.catalog, name="catalog"),
    path("search/", views.search, name="search"),
    path("<slug:slug>/", views.recipe_detail, name="detail"),
]
