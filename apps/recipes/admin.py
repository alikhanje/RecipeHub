"""Admin back office for recipes (staff data entry, not the public site)."""

from django.contrib import admin

from .models import Category, Recipe, RecipeIngredient, RecipeStep


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "display_order")
    list_editable = ("display_order",)
    prepopulated_fields = {"slug": ("name",)}


class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 1
    autocomplete_fields = ("ingredient",)


class RecipeStepInline(admin.TabularInline):
    model = RecipeStep
    extra = 1


@admin.register(Recipe)
class RecipeAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "author", "difficulty", "total_time_minutes", "calories", "average_rating", "rating_count")
    list_filter = ("category", "difficulty")
    raw_id_fields = ("author",)
    search_fields = ("title", "description")
    prepopulated_fields = {"slug": ("title",)}
    # Rating statistics are maintained automatically from reviews.
    readonly_fields = ("average_rating", "rating_count", "created_at", "updated_at")
    inlines = (RecipeIngredientInline, RecipeStepInline)
