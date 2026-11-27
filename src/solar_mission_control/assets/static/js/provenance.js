/* Keyboard and click support for expandable provenance details. */
(function () {
  if (typeof document === "undefined") return;
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Enter" && ev.target && ev.target.classList && ev.target.classList.contains("measurement-card")) {
      const det = ev.target.querySelector("details.provenance");
      if (det) det.open = !det.open;
    }
  });
})();
