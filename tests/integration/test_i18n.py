"""English / Russian interface: language switching, translated pages, forms and messages."""

from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import translation

from apps.recipes.models import Recipe

pytestmark = [pytest.mark.integration, pytest.mark.django_db]

SET_LANGUAGE = reverse("set_language")


def ru(name, *args):
    with translation.override("ru"):
        return reverse(name, args=args)


@pytest.fixture
def soup(make_recipe):
    return make_recipe(
        "Tomato Soup",
        ingredients=[("tomato", {"quantity": Decimal("200"), "unit": "g"}), "salt"],
        prep_time_minutes=30, cook_time_minutes=60,
    )


# --- URLs and switching ------------------------------------------------------------

def test_russian_pages_live_under_the_ru_prefix():
    assert ru("core:home") == "/ru/"
    assert ru("recipes:catalog") == "/ru/recipes/"
    with translation.override("en"):
        assert reverse("recipes:catalog") == "/recipes/"  # English keeps clean URLs


def test_switching_to_russian_redirects_to_the_same_page_in_russian(client):
    response = client.post(SET_LANGUAGE, {"language": "ru", "next": "/recipes/?sort=newest"})
    assert response.status_code == 302
    assert response.url == "/ru/recipes/?sort=newest"
    assert response.cookies["django_language"].value == "ru"


def test_switcher_posts_the_english_address_of_the_current_page(client, soup):
    html = client.get(ru("recipes:catalog") + "?sort=newest").content.decode()
    assert 'name="next" value="/recipes/?sort=newest"' in html
    html = client.get(ru("recipes:detail", soup.slug)).content.decode()
    assert f'name="next" value="/recipes/{soup.slug}/"' in html


def test_switching_back_to_english_drops_the_prefix(client):
    response = client.post(SET_LANGUAGE, {"language": "en", "next": "/recipes/?sort=newest"})
    assert response.url == "/recipes/?sort=newest"
    assert response.cookies["django_language"].value == "en"


def test_switcher_works_from_a_russian_404_page(client):
    html = client.get("/ru/no-such-page/").content.decode()
    assert 'name="next" value="/no-such-page/"' in html


def test_language_switch_ignores_external_redirects(client):
    response = client.post(SET_LANGUAGE, {"language": "ru", "next": "https://evil.example.com/"})
    assert response.status_code == 302
    assert "evil.example.com" not in response.url


def test_unknown_language_is_ignored(client):
    response = client.post(SET_LANGUAGE, {"language": "xx", "next": "/recipes/"})
    assert "django_language" not in response.cookies


def test_switcher_is_shown_and_marks_the_current_language(client, all_categories):
    english = client.get("/").content.decode()
    russian = client.get("/ru/").content.decode()
    assert 'class="language-switcher"' in english
    assert '<html lang="en">' in english and '<html lang="ru">' in russian
    assert 'value="en" lang="en" class="lang-btn is-active"' in english
    assert 'value="ru" lang="ru" class="lang-btn is-active"' in russian


def test_the_url_decides_the_language_not_the_browser_header(client, all_categories):
    html = client.get("/", HTTP_ACCEPT_LANGUAGE="ru").content.decode()
    assert '<html lang="en">' in html


# --- translated pages -------------------------------------------------------------

def test_home_page_in_russian(client, all_categories):
    html = client.get("/ru/").content.decode()
    assert "Что приготовить?" in html
    assert "Рецепты" in html
    assert "Супы" in html  # category names are interface text
    assert "What can I cook?" not in html


def test_home_page_in_english_is_unchanged(client, all_categories):
    html = client.get("/").content.decode()
    assert "What can I cook?" in html
    assert "Что приготовить?" not in html


def test_recipe_page_in_russian_translates_units_times_and_labels(client, soup):
    html = client.get(ru("recipes:detail", soup.slug)).content.decode()
    assert "200 г" in html
    assert "по вкусу" in html
    assert "30 мин" in html and "1 ч 30 мин" in html
    assert "Ингредиенты" in html and "Приготовление" in html
    assert 'data-label-saved="В избранном"' in html  # passed to JavaScript
    assert "Tomato Soup" in html  # recipe content itself stays in English


def test_catalog_and_search_counts_in_russian(client, soup):
    assert "Найдено рецептов: 1" in client.get(ru("recipes:catalog")).content.decode()
    html = client.get(ru("recipes:search"), {"q": "soup"}).content.decode()
    assert "Результаты по запросу «soup»: 1" in html


def test_ingredient_search_in_russian(client, soup):
    html = client.get(ru("recommendations:ingredient_search"), {"ingredients": "tomato, salt"}).content.decode()
    assert "совпадение 100%" in html


def test_404_page_in_russian(client):
    response = client.get("/ru/recipes/no-such-dish/")
    assert response.status_code == 404
    assert "Кажется, этот рецепт уже съели" in response.content.decode()


# --- forms and messages ---------------------------------------------------------------

def test_flash_messages_are_translated(client, user, soup):
    client.force_login(user)
    response = client.post(ru("users:favorite_toggle", soup.slug), follow=True)
    assert "«Tomato Soup» добавлен в избранное." in response.content.decode()


def test_form_errors_are_translated(client, user, all_categories):
    client.force_login(user)
    response = client.post(ru("recipes:submit"), {
        "title": "Борщ", "category": "soups", "description": "Свекольный суп.",
        "prep_time": "20", "cook_time": "60", "servings": "4", "difficulty": "medium",
        "ingredients": "500 г beet\n200 г", "steps": "Сварить.",
    })
    html = response.content.decode()
    assert "Пожалуйста, исправьте отмеченные поля ниже." in html
    assert "Не удалось разобрать строку 2" in html


def test_russian_units_are_understood_when_sharing_a_recipe(client, user, all_categories):
    client.force_login(user)
    response = client.post(ru("recipes:submit"), {
        "title": "Борщ", "category": "soups", "description": "Свекольный суп.",
        "prep_time": "20", "cook_time": "60", "servings": "4", "difficulty": "medium",
        "ingredients": "0,5 кг beet\n2 ст. л. sour cream (по желанию)\nsalt по вкусу",
        "steps": "Сварить свёклу.\nПодавать со сметаной.",
    })
    assert response.status_code == 302
    recipe = Recipe.objects.get(title="Борщ")
    lines = {line.ingredient.name: line for line in recipe.recipe_ingredients.all()}
    assert (lines["beet"].quantity, lines["beet"].unit) == (Decimal("0.50"), "kg")
    assert lines["sour cream"].unit == "tbsp" and lines["sour cream"].is_optional
    assert lines["salt"].quantity is None
