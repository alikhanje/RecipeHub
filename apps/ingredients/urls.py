"""URL routes of the ingredients app (mounted at /ingredients/)."""

from django.urls import path

from . import views

app_name = "ingredients"

urlpatterns = [
    path("suggest/", views.suggest, name="suggest"),
]
