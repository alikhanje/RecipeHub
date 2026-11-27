"""Admin back office for the ingredient dictionary."""

from django.contrib import admin

from .models import Ingredient


@admin.register(Ingredient)
class IngredientAdmin(admin.ModelAdmin):
    list_display = ("name", "is_staple")
    list_filter = ("is_staple",)
    search_fields = ("name",)  # also required by autocomplete in RecipeAdmin
