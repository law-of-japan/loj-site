(() => {
  const KEY = "loj-theme";
  const root = document.documentElement;
  const mq = window.matchMedia("(prefers-color-scheme: dark)");
  let memory = null;

  function stored() {
    try {
      const value = localStorage.getItem(KEY);
      return value === "dark" || value === "light" ? value : memory;
    } catch (e) {
      return memory;
    }
  }

  function save(mode) {
    try {
      localStorage.setItem(KEY, mode);
      memory = null;
    } catch (e) {
      memory = mode;
    }
  }

  function apply(mode) {
    if (mode) {
      root.setAttribute("data-theme", mode);
    } else {
      root.removeAttribute("data-theme");
    }
  }

  function isDark() {
    const mode = stored();
    return mode ? mode === "dark" : mq.matches;
  }

  function state(button) {
    const dark = isDark();
    button.setAttribute("aria-pressed", String(dark));
  }

  function connect(button) {
    if (!button || "themeConnected" in button.dataset) return;  // the mark is "", which is falsy
    button.dataset.themeConnected = "";
    state(button);
    button.addEventListener("click", () => {
      save(isDark() ? "light" : "dark");
      apply(stored());
      state(button);
    });
  }

  function connectAll() {
    document.querySelectorAll(".theme").forEach(connect);
  }

  root.setAttribute("data-js", "");
  apply(stored());
  window.lojTheme = { connect, connectAll };

  if (!window.lojThemeWatchedSystem) {
    window.lojThemeWatchedSystem = true;
    mq.addEventListener("change", () => {
      if (!stored()) {
        connectAll();
        document.querySelectorAll(".theme").forEach(state);
      }
    });
  }

  if (!window.lojThemeWatchedStorage) {
    window.lojThemeWatchedStorage = true;
    window.addEventListener("storage", (event) => {
      if (event.key !== KEY) return;
      apply(stored());
      connectAll();
      document.querySelectorAll(".theme").forEach(state);
    });
  }

  connectAll();
})();
