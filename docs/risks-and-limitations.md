# RecipeHub — Risks and Limitations

This document lists the known risks and limitations of the current version,
their impact, and how they are (or could be) mitigated.

## 1. Risks

| ID | Risk | Likelihood | Impact | Mitigation in place | Possible further step |
|---|---|---|---|---|---|
| R-01 | **Recipe photos depend on an external service.** Images are linked from Unsplash; if Unsplash is unreachable, a photo is removed, or the user is offline, the photo cannot load. | Medium | Low | Every image has a local category placeholder that is shown automatically (`data-fallback`); the site remains fully usable. | Download the photos into `media/` and serve them locally (respecting the Unsplash License). |
| R-02 | **Login lockout behind a reverse proxy.** The client IP is read from `REMOTE_ADDR`. Behind a proxy or load balancer all users would share the proxy's address, so one attacker could lock out a username for everyone, or the limit could be shared. | Low (local/university use) | Medium | Lockout is per IP **and** username, limited to 15 minutes. | Configure the proxy to pass the real client IP and read it from a trusted header. |
| R-03 | **In-process cache.** The popular-recipes cache and login counters use Django's local-memory cache, which is separate per server process. With several processes, cache invalidation and lockout counters would not be shared. | Low (single process) | Medium | Single development process; the cache backend is configurable in one place. | Use Redis or Memcached in `CACHES` for multi-process deployments. |
| R-04 | **SQLite in production.** SQLite handles concurrent writes poorly. | Low (development database) | Medium | PostgreSQL is supported through environment variables only (no code changes). | Use PostgreSQL for any real deployment. |
| R-05 | **Third-party dependency vulnerabilities.** Security problems may be published for Django, Pillow or other packages. | Medium (over time) | Medium–High | Current versions installed; Bandit checks *our* code. | Run `pip-audit` regularly and update dependencies. |
| R-06 | **Rating manipulation.** Anyone can create several accounts to influence ratings. | Low | Low–Medium | One rating per account per recipe; e-mail must be unique. | E-mail verification, CAPTCHA on sign-up, moderation tools. |
| R-08 | **Inappropriate user content.** Users can publish recipes (text, photos, video links) without review. | Medium | Medium | Login required; uploads limited to valid images ≤ 5 MB; only YouTube links accepted and embedded through the privacy-enhanced player; output escaped; authors and staff can delete. | Moderation queue or "report" button; rate limit for submissions. |
| R-09 | **Embedded videos may disappear.** A YouTube video can be removed or have embedding disabled later. | Medium | Low | All sample videos were checked to allow embedding; a "Watch on YouTube" link is always shown. | Periodic link check (e.g. a management command using YouTube oEmbed). |
| R-10 | **Uploaded photos in production.** Uploaded files are stored in `media/` and served by Django only in debug mode. | High (if deployed as is) | Medium | Works out of the box for development and the university demo. | Serve `media/` from the web server or object storage (e.g. S3) in production. |
| R-07 | **Admin account compromise.** The Django admin gives full data access. | Low | High | Staff-only access, password validators, login lockout on the public login, CSRF/CSP. | Two-factor authentication for staff, limit admin access by network. |

## 2. Limitations

### Functional

* **Ingredient matching is name-based.** Ingredients match when their
  normalized names are equal, with simple singular/plural handling
  ("tomatoes" → "tomato"). Synonyms ("cilantro" vs "coriander"), broader
  terms ("cheese" vs "cheddar cheese") and quantities ("I have 2 eggs, the
  recipe needs 3") are **not** considered.
* **Pantry staples are fixed.** Salt, black pepper and water are always
  assumed to be available; users cannot change this list (it is a global
  setting, `assume_staples_available`).
* **Shared recipes cannot be edited** after publishing; the author can
  delete one and share it again. There is no moderation queue: recipes are
  published immediately (staff can delete them in the admin).
* **Nutrition values are estimates.** Sample values were estimated from the
  ingredient amounts; values entered by users are not checked against the
  ingredients, only for plausible ranges.
* **No password reset by e-mail** and no e-mail verification — the project has
  no e-mail sending configured.
* **Search is a simple "name contains" search**; no full-text search,
  spelling tolerance or search in descriptions/ingredients.
* **Only the interface is translated into Russian.** Menus, buttons, forms,
  messages, units and category names are in Russian; recipe titles,
  descriptions, steps and ingredient names stay in English. Search by name
  and ingredient search therefore need English words (the Russian hints say
  so). When sharing a recipe, Russian units (г, ст. л., шт., …) are understood,
  but ingredient names should be written in English to be found by the
  ingredient search.
* **The sample data is modest** (54 recipes, 121 ingredients), so ingredient
  searches often return partial matches.

### Technical

* **Server-rendered pages.** Filtering and paging reload the page (by design,
  for simplicity and no-JavaScript support).
* **Star ratings and match bars are drawn in 5 % steps** (needed for the
  strict Content Security Policy without inline styles), so a 4.8 rating is
  displayed as 95 % filled stars; the exact number is shown as text.
* **Denormalized rating fields** (`average_rating`, `rating_count`) are kept
  correct by the Observer chain and a delete signal. Changes made outside
  Django (raw SQL directly in the database) would bypass both.
* **Translations are compiled by a small own tool** (`compiletranslations`),
  because GNU gettext is usually not installed on Windows. It supports what
  the project uses (contexts, multi-line strings) but not plural forms, so
  counts are phrased without them ("Найдено рецептов: 5").
* **Not load-tested.** Query counts are bounded and tested, but no
  performance testing under many concurrent users was done.
* **Browser support:** current versions of Chrome, Edge, Firefox and Safari.
  The strategy option highlight uses the CSS `:has()` selector, which very old
  browsers ignore (the page still works).

## 3. Possible improvements

1. Ingredient synonyms and categories (e.g. "cheddar cheese" counts as "cheese").
2. Let users choose their own pantry staples and save their ingredient list.
3. Editing shared recipes and a moderation queue for new submissions.
4. Password reset and e-mail verification.
5. Full-text search (PostgreSQL `SearchVector`) across names, descriptions and ingredients.
6. Shopping list generated from the "Missing" ingredients.
7. Redis cache, PostgreSQL and HTTPS deployment configuration (Docker).
8. Translated recipe content (e.g. `django-modeltranslation`) and Russian ingredient synonyms for the ingredient search.
9. Automated dependency auditing (`pip-audit`) and CI pipeline running tests and Bandit on every change.
