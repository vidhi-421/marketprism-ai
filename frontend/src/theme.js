// Run before styles load so a saved theme is applied on the first paint.
(() => {
  const key = "cocktail-theme";
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  let saved;
  try {
    saved = localStorage.getItem(key);
  } catch {
    /* Private browsing may block storage. */
  }
  if (saved !== "light" && saved !== "dark") saved = null;
  function paint() {
    const theme = saved || (system.matches ? "dark" : "light");
    document.documentElement.dataset.theme = theme;
    const control = document.getElementById("theme");
    control?.setAttribute("aria-pressed", String(theme === "dark"));
    if (control)
      control.title =
        theme === "dark" ? "Switch to light theme" : "Switch to dark theme";
  }
  paint();
  system.addEventListener("change", paint);
  document.addEventListener("DOMContentLoaded", () => {
    paint();
    document.getElementById("theme").onclick = () => {
      saved =
        document.documentElement.dataset.theme === "dark" ? "light" : "dark";
      try {
        localStorage.setItem(key, saved);
      } catch {
        /* Keep the choice for this page. */
      }
      paint();
    };
  });
})();
