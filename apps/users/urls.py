"""URL routes of the users app (mounted at /accounts/)."""

from django.urls import path

from . import views

app_name = "users"

urlpatterns = [
    path("signup/", views.signup, name="signup"),
    path("login/", views.RecipeHubLoginView.as_view(), name="login"),
    path("logout/", views.RecipeHubLogoutView.as_view(), name="logout"),
    path("favorites/", views.favorites, name="favorites"),
    path("favorites/<slug:slug>/toggle/", views.toggle_favorite, name="favorite_toggle"),
]
