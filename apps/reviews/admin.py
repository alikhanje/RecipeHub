"""Admin back office for reviews (moderation)."""

from django.contrib import admin

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("recipe", "user", "rating", "created_at")
    list_filter = ("rating",)
    search_fields = ("recipe__title", "user__username", "comment")
    raw_id_fields = ("user", "recipe")
