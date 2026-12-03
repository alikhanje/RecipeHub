/* RecipeHub - shared front-end behaviour (no business logic lives here). */
(function () {
  "use strict";

  // Image fallback: recipe photos are loaded from Unsplash. If one cannot be
  // loaded (offline, removed photo), show the local category placeholder
  // given in data-fallback instead of a broken-image icon.
  function useFallback(img) {
    const fallback = img.dataset.fallback;
    if (fallback && img.getAttribute("src") !== fallback) {
      img.src = fallback;
    }
  }
  // Errors that happen after this script runs (e.g. lazy-loaded images)...
  document.addEventListener("error", function (event) {
    if (event.target.tagName === "IMG") useFallback(event.target);
  }, true);
  // ...and images that already failed before it ran.
  document.querySelectorAll("img[data-fallback]").forEach(function (img) {
    if (img.complete && img.naturalWidth === 0) useFallback(img);
  });

  // Confirmation for destructive forms (e.g. deleting a recipe). Uses a data
  // attribute because the Content Security Policy forbids inline onclick="".
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  // Mobile navigation toggle.
  const toggle = document.querySelector(".nav-toggle");
  const nav = document.getElementById("site-nav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      const open = nav.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }

  // Favorite button: saves without reloading the page. Without JavaScript the
  // form posts normally and the server redirects back, so it works either way.
  document.querySelectorAll("[data-favorite-form]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      const button = form.querySelector("button");
      button.disabled = true;
      fetch(form.action, {
        method: "POST",
        body: new FormData(form), // includes the CSRF token field
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      })
        .then(function (response) {
          return response.json().then(function (data) { return { status: response.status, data: data }; });
        })
        .then(function (result) {
          if (result.status === 401 && result.data.login_url) {
            window.location.href = result.data.login_url;
            return;
          }
          const saved = Boolean(result.data.is_favorite);
          button.classList.toggle("is-saved", saved);
          button.setAttribute("aria-pressed", String(saved));
          button.querySelector(".favorite-icon").textContent = saved ? "♥" : "♡";
          // Labels come from data attributes so they are in the page's language.
          button.querySelector(".favorite-label").textContent = saved
            ? (button.dataset.labelSaved || "Saved to favorites")
            : (button.dataset.labelSave || "Save to favorites");
        })
        .catch(function () { form.submit(); }) // fall back to a normal form post
        .finally(function () { button.disabled = false; });
    });
  });
})();
