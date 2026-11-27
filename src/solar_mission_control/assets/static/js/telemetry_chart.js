/* Client telemetry sparkline helper (safe placeholder for standalone and service views). */
window.SMCCharts = {
  render: function (containerId, series) {
    const el = typeof document !== "undefined" ? document.getElementById(containerId) : null;
    if (!el || !Array.isArray(series)) return;
    el.dataset.points = String(series.length);
  }
};
