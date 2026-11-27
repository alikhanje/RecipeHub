"""Admin registration for users (staff tool only, not the public site)."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Favorite, User

admin.site.register(User, UserAdmin)


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ("user", "recipe", "created_at")
    search_fields = ("user__username", "recipe__title")
    raw_id_fields = ("user", "recipe")
