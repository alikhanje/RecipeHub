/* RecipeHub - ingredient "chips" input with autocomplete.
 *
 * Progressive enhancement: the page works without JavaScript (users type a
 * comma-separated list into the textarea). With JavaScript, the textarea is
 * hidden and replaced by chips + a text input with suggestions from
 * /ingredients/suggest/. The chips are always written back into the hidden
 * textarea, so the form submits exactly the same data either way.
 */
(function () {
  "use strict";

  const container = document.querySelector(".chips-input");
  if (!container) return;

  const textarea = document.getElementById(container.dataset.target);
  const suggestUrl = container.dataset.suggestUrl;
  if (!textarea || !suggestUrl) return;

  // Interface texts come from data-* attributes, already translated by the
  // template into the page's language (English fallbacks below).
  const text = {
    placeholder: container.dataset.placeholder || "Type an ingredient and press Enter",
    add: container.dataset.addLabel || "Add an ingredient",
    remove: container.dataset.removeLabel || "Remove",
    list: container.dataset.listLabel || "Selected ingredients",
  };

  const chips = [];
  let suggestions = [];
  let activeIndex = -1;
  let debounceTimer = null;
  let requestId = 0;

  // --- Build the widget --------------------------------------------------
  textarea.hidden = true;
  container.classList.add("is-enhanced");

  const chipList = document.createElement("ul");
  chipList.className = "chip-list";
  chipList.setAttribute("aria-label", text.list);

  const input = document.createElement("input");
  input.type = "text";
  input.className = "chips-text";
  input.placeholder = text.placeholder;
  input.autocomplete = "off";
  input.maxLength = 50;
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "false");
  input.setAttribute("aria-controls", "ingredient-suggestions");
  input.setAttribute("aria-label", text.add);

  const list = document.createElement("ul");
  list.className = "suggestions";
  list.id = "ingredient-suggestions";
  list.setAttribute("role", "listbox");
  list.hidden = true;

  container.append(chipList, input, list);

  // Existing value (after a search) becomes chips.
  textarea.value.split(/[,;\n]+/).forEach(addChip);
  render();

  // --- Chips -----------------------------------------------------------------
  function normalize(name) {
    return name.trim().replace(/\s+/g, " ").toLowerCase();
  }

  function addChip(raw) {
    const name = normalize(raw || "");
    if (name && !chips.includes(name) && name.length <= 50) chips.push(name);
  }

  function removeChip(index) {
    chips.splice(index, 1);
    render();
    input.focus();
  }

  function render() {
    chipList.replaceChildren(
      ...chips.map(function (name, index) {
        const li = document.createElement("li");
        li.className = "chip";
        li.textContent = name; // textContent: user input is never parsed as HTML
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "chip-remove";
        remove.setAttribute("aria-label", text.remove + " " + name);
        remove.textContent = "×";
        remove.addEventListener("click", function () { removeChip(index); });
        li.append(remove);
        return li;
      })
    );
    textarea.value = chips.join(", ");
  }

  function commitInput(value) {
    value.split(/[,;]+/).forEach(addChip);
    input.value = "";
    hideSuggestions();
    render();
  }

  // --- Suggestions -----------------------------------------------------------
  function hideSuggestions() {
    list.hidden = true;
    activeIndex = -1;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }

  function showSuggestions(names) {
    suggestions = names.filter(function (n) { return !chips.includes(n); });
    activeIndex = -1;
    list.replaceChildren(
      ...suggestions.map(function (name, index) {
        const li = document.createElement("li");
        li.id = "suggestion-" + index;
        li.setAttribute("role", "option");
        li.textContent = name;
        li.addEventListener("mousedown", function (event) {
          event.preventDefault(); // keep focus in the input
          commitInput(name);
        });
        return li;
      })
    );
    list.hidden = suggestions.length === 0;
    input.setAttribute("aria-expanded", String(!list.hidden));
  }

  function highlight(index) {
    const items = list.querySelectorAll("li");
    items.forEach(function (li, i) { li.classList.toggle("is-active", i === index); });
    activeIndex = index;
    if (index >= 0) input.setAttribute("aria-activedescendant", "suggestion-" + index);
  }

  function fetchSuggestions(query) {
    const current = ++requestId;
    fetch(suggestUrl + "?q=" + encodeURIComponent(query), { headers: { Accept: "application/json" } })
      .then(function (response) { return response.ok ? response.json() : { results: [] }; })
      .then(function (data) {
        if (current === requestId && input.value.trim()) showSuggestions(data.results || []);
      })
      .catch(hideSuggestions);
  }

  // --- Events ------------------------------------------------------------------
  input.addEventListener("input", function () {
    if (/[,;]/.test(input.value)) {
      commitInput(input.value);
      return;
    }
    clearTimeout(debounceTimer);
    const query = input.value.trim();
    if (!query) { hideSuggestions(); return; }
    debounceTimer = setTimeout(function () { fetchSuggestions(query); }, 150);
  });

  input.addEventListener("keydown", function (event) {
    if (event.key === "ArrowDown" && !list.hidden) {
      event.preventDefault();
      highlight(Math.min(activeIndex + 1, suggestions.length - 1));
    } else if (event.key === "ArrowUp" && !list.hidden) {
      event.preventDefault();
      highlight(Math.max(activeIndex - 1, 0));
    } else if (event.key === "Enter") {
      if (activeIndex >= 0) {
        event.preventDefault();
        commitInput(suggestions[activeIndex]);
      } else if (input.value.trim()) {
        event.preventDefault();
        commitInput(input.value);
      } // empty input + Enter submits the form normally
    } else if (event.key === "Backspace" && !input.value && chips.length) {
      removeChip(chips.length - 1);
    } else if (event.key === "Escape") {
      hideSuggestions();
    }
  });

  input.addEventListener("blur", function () {
    if (input.value.trim()) commitInput(input.value);
    hideSuggestions();
  });

  container.addEventListener("click", function (event) {
    if (event.target === container || event.target === chipList) input.focus();
  });

  // Text still in the box when the form is submitted counts as a chip.
  container.closest("form").addEventListener("submit", function () {
    if (input.value.trim()) commitInput(input.value);
  });
})();
