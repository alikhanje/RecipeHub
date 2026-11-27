"""URL routes of the reviews app (mounted at /reviews/)."""

from django.urls import path

from . import views

app_name = "reviews"

urlpatterns = [
    path("<slug:slug>/", views.submit_review, name="submit"),
    path("<slug:slug>/delete/", views.delete_review, name="delete"),
]
