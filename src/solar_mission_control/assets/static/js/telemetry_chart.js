/* Client 24h L1 Solar Wind Speed & IMF Bz Canvas Chart + Live API/SSE updates. */
window.SMCCharts = {
  render: function (containerId, series) {
    const el = typeof document !== "undefined" ? document.getElementById(containerId) : null;
    if (!el || !Array.isArray(series)) return;
    el.dataset.points = String(series.length);
  }
};

(function () {
  if (typeof document === "undefined" || typeof window === "undefined") return;
  const canvas = document.getElementById("live-telemetry-chart");
  const dataEl = document.getElementById("smc-static-telemetry");
  const badge = document.getElementById("chart-stream-badge");
  if (!canvas) return;

  let labels = [];
  let speed = [];
  let bz = [];
  if (dataEl) {
    try {
      const parsed = JSON.parse(dataEl.textContent || "{}");
      labels = Array.isArray(parsed.labels) ? parsed.labels : [];
      speed = Array.isArray(parsed.speed) ? parsed.speed : [];
      bz = Array.isArray(parsed.bz) ? parsed.bz : [];
    } catch (_) {}
  }

  function validNum(v) { return typeof v === "number" && Number.isFinite(v); }
  function nums(arr) { return arr.filter(validNum); }

  function draw() {
    if (!canvas || typeof canvas.getContext !== "function") return;
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.max(1, window.devicePixelRatio || 1);
    const W = Math.max(320, Math.floor(rect.width || 680));
    const H = Math.max(240, Math.floor(rect.height || 280));
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    const c = canvas.getContext("2d");
    if (!c) return;
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, W, H);

    const dark = !document.body.classList.contains("theme-light");
    const ink = dark ? "#dbeafe" : "#17304d";
    const grid = dark ? "#29415d" : "#cbd5e1";
    const P = { l: 56, r: 56, t: 28, b: 36 };
    const w = W - P.l - P.r;
    const h = H - P.t - P.b;
    const sv = nums(speed);
    const bv = nums(bz);

    c.fillStyle = ink;
    c.font = "12px system-ui, sans-serif";
    if (labels.length < 2 || (!sv.length && !bv.length)) {
      c.font = "600 14px system-ui, sans-serif";
      c.textAlign = "center";
      c.fillText("No L1 telemetry stream samples embedded in this snapshot.", W / 2, H / 2);
      return;
    }

    let s0 = sv.length ? Math.floor((Math.min.apply(null, sv) - 25) / 50) * 50 : 250;
    let s1 = sv.length ? Math.ceil((Math.max.apply(null, sv) + 25) / 50) * 50 : 800;
    if (s0 >= s1) s1 = s0 + 100;
    const ba = bv.length ? Math.max(5, Math.min(150, Math.ceil(Math.max.apply(null, bv.map(Math.abs))))) : 5;

    c.strokeStyle = grid;
    c.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const y = P.t + (h * i) / 4;
      c.beginPath();
      c.moveTo(P.l, y);
      c.lineTo(W - P.r, y);
      c.stroke();
      c.fillStyle = ink;
      c.textAlign = "right";
      c.fillText(String(Math.round(s1 - ((s1 - s0) * i) / 4)), P.l - 8, y + 4);
      c.textAlign = "left";
      c.fillText((ba - (ba * 2 * i) / 4).toFixed(1), W - P.r + 8, y + 4);
    }

    function drawLine(arr, color, minV, maxV) {
      c.strokeStyle = color;
      c.lineWidth = 2;
      c.beginPath();
      let started = false;
      for (let i = 0; i < arr.length; i++) {
        const v = arr[i];
        if (!validNum(v)) { started = false; continue; }
        const x = P.l + (i / Math.max(1, arr.length - 1)) * w;
        const y = P.t + ((maxV - v) / (maxV - minV)) * h;
        if (started) c.lineTo(x, y);
        else { c.moveTo(x, y); started = true; }
      }
      c.stroke();
    }

    drawLine(speed, "#22d3ee", s0, s1);
    drawLine(bz, "#ef4444", -ba, ba);

    c.fillStyle = ink;
    c.textAlign = "center";
    c.fillText(labels[0] || "", P.l, H - 10);
    c.fillText(labels[labels.length - 1] || "", W - P.r, H - 10);
    c.fillStyle = "#22d3ee";
    c.fillRect(P.l, 8, 18, 3);
    c.fillStyle = ink;
    c.textAlign = "left";
    c.fillText("Solar wind speed (km/s)", P.l + 24, 13);
    c.fillStyle = "#ef4444";
    c.fillRect(P.l + 185, 8, 18, 3);
    c.fillStyle = ink;
    c.fillText("IMF Bz (nT)", P.l + 209, 13);
    if (badge) badge.textContent = document.body.dataset.staticMode === "true" ? "STATIC SNAPSHOT" : "LIVE";
  }

  draw();
  window.addEventListener("resize", draw);
  window.addEventListener("smc-theme-changed", draw);
})();
