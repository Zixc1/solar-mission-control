/* Live SSE subscriber with Last-Event-ID reconnection and honest connection indicators. */
(function () {
  if (typeof window === "undefined" || typeof EventSource === "undefined") return;
  const badge = document.getElementById("sse-connection-badge");
  const lastEvEl = document.getElementById("meta-last-event");
  const genEl = document.getElementById("meta-generated-at");

  function setStatus(label, cls) {
    if (!badge) return;
    badge.textContent = label;
    badge.className = "badge " + cls;
  }

  if (document.body && document.body.dataset && document.body.dataset.staticMode === "true") {
    setStatus("Static Snapshot (15m auto)", "status-valid");
    return;
  }

  let es = null;
  function connect() {
    es = new EventSource("/events");
    es.onopen = function () { setStatus("Stream: Connected", "status-valid"); };
    es.onerror = function () { setStatus("Stream: Reconnecting", "status-stale"); };
    es.addEventListener("snapshot_published", function (ev) {
      if (lastEvEl) lastEvEl.textContent = new Date().toISOString();
      try {
        const data = JSON.parse(ev.data || "{}");
        if (genEl && data.published_at) genEl.textContent = data.published_at;
        window.dispatchEvent(new CustomEvent("smc-snapshot-published", { detail: data }));
      } catch (_) {}
    });
    es.addEventListener("heartbeat", function () {
      if (lastEvEl) lastEvEl.textContent = new Date().toISOString();
    });
  }
  connect();
})();
