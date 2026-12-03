"""URL routes of the recipes app (mounted at /recipes/).

Fixed paths ("search", "new", "mine") come before the recipe slug pattern;
Recipe.RESERVED_SLUGS makes sure no recipe can take one of these names.
"""

from django.urls import path

from . import views

app_name = "recipes"

urlpatterns = [
    path("", views.catalog, name="catalog"),
    path("search/", views.search, name="search"),
    path("new/", views.submit_recipe, name="submit"),
    path("mine/", views.my_recipes, name="mine"),
    path("<slug:slug>/delete/", views.delete_recipe, name="delete"),
    path("<slug:slug>/", views.recipe_detail, name="detail"),
]
