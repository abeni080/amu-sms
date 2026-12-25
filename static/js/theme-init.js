/**
 * Apply saved light/dark theme before first paint (CSP-safe external script).
 */
(function () {
  try {
    var stored = localStorage.getItem("amu-theme");
    var prefersDark =
      window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches;
    var theme =
      stored === "dark" || stored === "light"
        ? stored
        : prefersDark
          ? "dark"
          : "light";
    document.documentElement.setAttribute("data-bs-theme", theme);
  } catch (e) {
    document.documentElement.setAttribute("data-bs-theme", "light");
  }
})();
