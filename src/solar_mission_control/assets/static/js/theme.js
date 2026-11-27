/* Color theme persistence & label toggle helper. */
(function () {
  if (typeof document === "undefined") return;
  const btn = document.getElementById("theme-toggle");
  const root = document.documentElement;
  function getSaved() {
    try { return window.localStorage.getItem("smc-theme") || "dark"; } catch (_) { return "dark"; }
  }
  function setSaved(val) {
    try { window.localStorage.setItem("smc-theme", val); } catch (_) {}
  }
  function applyTheme(mode) {
    const isLight = mode === "light";
    document.body.classList.toggle("theme-light", isLight);
    document.body.classList.toggle("theme-dark", !isLight);
    root.dataset.theme = isLight ? "light" : "dark";
    if (btn) btn.textContent = isLight ? "Dark theme" : "Light theme";
    window.dispatchEvent(new CustomEvent("smc-theme-changed", { detail: { theme: root.dataset.theme } }));
  }
  applyTheme(getSaved());
  if (btn) {
    btn.addEventListener("click", function () {
      const next = document.body.classList.contains("theme-light") ? "dark" : "light";
      setSaved(next);
      applyTheme(next);
    });
  }
})();
