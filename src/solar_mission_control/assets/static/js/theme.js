/* Color theme persistence helper. */
(function () {
  if (typeof document === "undefined") return;
  const btn = document.getElementById("theme-toggle");
  if (!btn) return;
  btn.addEventListener("click", function () {
    document.body.classList.toggle("theme-light");
    document.body.classList.toggle("theme-dark");
  });
})();
