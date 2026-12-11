/* Client 24h L1 Solar Wind Speed & IMF Bz Interactive Canvas Chart (hover crosshair + real values). */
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
  let timestamps = [];
  let speed = [];
  let bz = [];
  let bt = [];
  let density = [];
  let leadTimeMin = null;
  let l1Source = "L1";
  if (dataEl) {
    try {
      const parsed = JSON.parse(dataEl.textContent || "{}");
      labels = Array.isArray(parsed.labels) ? parsed.labels : [];
      timestamps = Array.isArray(parsed.timestamps) ? parsed.timestamps : [];
      speed = Array.isArray(parsed.speed) ? parsed.speed : [];
      bz = Array.isArray(parsed.bz) ? parsed.bz : [];
      bt = Array.isArray(parsed.bt) ? parsed.bt : [];
      density = Array.isArray(parsed.density) ? parsed.density : [];
      if (typeof parsed.lead_time_minutes === "number" && Number.isFinite(parsed.lead_time_minutes)) {
        leadTimeMin = parsed.lead_time_minutes;
      }
      if (parsed.l1_source) l1Source = String(parsed.l1_source);
    } catch (_) {}
  }

  const wrap = canvas.parentElement;
  let tipEl = wrap ? wrap.querySelector(".chart-tooltip") : null;
  if (!tipEl && wrap) {
    tipEl = document.createElement("div");
    tipEl.className = "chart-tooltip";
    tipEl.hidden = true;
    wrap.appendChild(tipEl);
  }

  let hoverIdx = null;
  function validNum(v) { return typeof v === "number" && Number.isFinite(v); }
  function nums(arr) { return arr.filter(validNum); }

  function draw() {
    if (!canvas || typeof canvas.getContext !== "function") return;
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.max(1, window.devicePixelRatio || 1);
    const W = Math.max(320, Math.floor(rect.width || 680));
    const H = Math.max(240, Math.floor(rect.height || 290));
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    const c = canvas.getContext("2d");
    if (!c) return;
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.clearRect(0, 0, W, H);

    const dark = !document.body.classList.contains("theme-light");
    const ink = dark ? "#dbeafe" : "#17304d";
    const grid = dark ? "#243b55" : "#cbd5e1";
    const P = { l: 56, r: 56, t: 28, b: 36 };
    const w = W - P.l - P.r;
    const h = H - P.t - P.b;
    const sv = nums(speed);
    const bv = nums(bz);

    c.fillStyle = ink;
    c.font = "12px ui-monospace, monospace";
    if (labels.length < 2 || (!sv.length && !bv.length)) {
      c.font = "600 14px system-ui, sans-serif";
      c.textAlign = "center";
      c.fillText("No L1 telemetry stream samples embedded in this snapshot.", W / 2, H / 2);
      if (tipEl) tipEl.hidden = true;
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

    function xAt(i) { return P.l + (i / Math.max(1, labels.length - 1)) * w; }
    function yAt(v, minV, maxV) { return P.t + ((maxV - v) / (maxV - minV)) * h; }

    function drawLine(arr, color, minV, maxV) {
      c.strokeStyle = color;
      c.lineWidth = 2;
      c.beginPath();
      let started = false;
      for (let i = 0; i < arr.length; i++) {
        const v = arr[i];
        if (!validNum(v)) { started = false; continue; }
        const x = xAt(i);
        const y = yAt(v, minV, maxV);
        if (started) c.lineTo(x, y);
        else { c.moveTo(x, y); started = true; }
      }
      c.stroke();
    }

    // Zero-line + green (Bz>0) / crimson (Bz<0) threshold shading
    const yZeroBz = yAt(0, -ba, ba);
    c.save();
    c.strokeStyle = dark ? "rgba(148, 163, 184, 0.45)" : "rgba(100, 116, 139, 0.45)";
    c.setLineDash([3, 3]);
    c.beginPath();
    c.moveTo(P.l, yZeroBz);
    c.lineTo(W - P.r, yZeroBz);
    c.stroke();
    c.restore();

    function fillBzSide(isSouth, fillStyle) {
      c.save();
      c.fillStyle = fillStyle;
      c.beginPath();
      let openSeg = false;
      let lastX = P.l;
      for (let i = 0; i < bz.length; i++) {
        const v = bz[i];
        const match = validNum(v) && (isSouth ? v < 0 : v > 0);
        if (!match) {
          if (openSeg) {
            c.lineTo(lastX, yZeroBz);
            c.closePath();
            c.fill();
            c.beginPath();
            openSeg = false;
          }
          continue;
        }
        const x = xAt(i);
        const y = yAt(v, -ba, ba);
        if (!openSeg) {
          c.moveTo(x, yZeroBz);
          c.lineTo(x, y);
          openSeg = true;
        } else {
          c.lineTo(x, y);
        }
        lastX = x;
      }
      if (openSeg) {
        c.lineTo(lastX, yZeroBz);
        c.closePath();
        c.fill();
      }
      c.restore();
    }
    fillBzSide(false, "rgba(16, 185, 129, 0.16)");
    fillBzSide(true, "rgba(239, 68, 68, 0.22)");

    drawLine(speed, "#22d3ee", s0, s1);
    drawLine(bz, "#ef4444", -ba, ba);

    // Ballistic Earth-arrival marker (~t_latest - leadTimeMin)
    if (leadTimeMin !== null && timestamps.length >= 2) {
      const tFirst = Date.parse(timestamps[0] || "");
      const tLast = Date.parse(timestamps[timestamps.length - 1] || "");
      const tEarth = tLast - leadTimeMin * 60000;
      if (Number.isFinite(tFirst) && Number.isFinite(tLast) && tLast > tFirst && tEarth >= tFirst && tEarth <= tLast) {
        const ex = P.l + ((tEarth - tFirst) / (tLast - tFirst)) * w;
        c.save();
        c.strokeStyle = "#f59e0b";
        c.lineWidth = 1.4;
        c.setLineDash([5, 4]);
        c.beginPath();
        c.moveTo(ex, P.t);
        c.lineTo(ex, H - P.b);
        c.stroke();
        const eLbl = "Earth (~" + Math.round(leadTimeMin) + "m " + l1Source + ")";
        const isRight = ex > P.l + w * 0.72;
        c.font = "700 10px ui-monospace, monospace";
        const tw = Math.ceil(c.measureText(eLbl).width);
        const tx = ex + (isRight ? -5 : 5);
        const pillX = isRight ? tx - tw - 4 : tx - 4;
        c.fillStyle = dark ? "rgba(8, 13, 22, 0.86)" : "rgba(255, 255, 255, 0.88)";
        c.fillRect(pillX, P.t + 14, tw + 8, 14);
        c.fillStyle = "#f59e0b";
        c.textAlign = isRight ? "right" : "left";
        c.fillText(eLbl, tx, P.t + 24);
        c.restore();
      }
    }

    c.fillStyle = ink;
    c.textAlign = "center";
    c.fillText(labels[0] || "", P.l, H - 10);
    c.fillText(labels[Math.floor(labels.length / 2)] || "", P.l + w / 2, H - 10);
    c.fillText(labels[labels.length - 1] || "", W - P.r, H - 10);
    c.fillStyle = "#22d3ee";
    c.fillRect(P.l, 8, 18, 3);
    c.fillStyle = ink;
    c.textAlign = "left";
    c.fillText("Solar wind speed (km/s)", P.l + 24, 13);
    c.fillStyle = "#ef4444";
    c.fillRect(P.l + 205, 8, 18, 3);
    c.fillStyle = ink;
    c.fillText("IMF Bz (nT)", P.l + 229, 13);

    if (hoverIdx !== null && hoverIdx >= 0 && hoverIdx < labels.length) {
      const hx = xAt(hoverIdx);
      c.save();
      c.strokeStyle = dark ? "rgba(34, 211, 238, 0.78)" : "rgba(2, 132, 199, 0.78)";
      c.lineWidth = 1;
      c.beginPath();
      c.moveTo(hx, P.t);
      c.lineTo(hx, H - P.b);
      c.stroke();
      c.restore();

      const svVal = speed[hoverIdx];
      const bzVal = bz[hoverIdx];
      const btVal = bt[hoverIdx];
      const dnVal = density[hoverIdx];
      if (validNum(svVal)) {
        c.fillStyle = "#22d3ee";
        c.beginPath();
        c.arc(hx, yAt(svVal, s0, s1), 4.5, 0, Math.PI * 2);
        c.fill();
      }
      if (validNum(bzVal)) {
        c.fillStyle = "#ef4444";
        c.beginPath();
        c.arc(hx, yAt(bzVal, -ba, ba), 4.5, 0, Math.PI * 2);
        c.fill();
      }
      if (tipEl) {
        const tsStr = (timestamps[hoverIdx] ? String(timestamps[hoverIdx]).slice(5, 16).replace("T", " ") : labels[hoverIdx]) + " UTC";
        tipEl.innerHTML =
          '<div class="tt-time">' + tsStr + "</div>" +
          '<div class="tt-row"><span class="tt-dot" style="background:#22d3ee"></span>Speed: <strong>' + (validNum(svVal) ? svVal.toFixed(1) + " km/s" : "N/A") + "</strong></div>" +
          '<div class="tt-row"><span class="tt-dot" style="background:#ef4444"></span>IMF Bz: <strong>' + (validNum(bzVal) ? bzVal.toFixed(2) + " nT" : "N/A") + "</strong></div>" +
          (validNum(btVal) ? '<div class="tt-row">IMF |B|: <strong>' + btVal.toFixed(2) + " nT</strong></div>" : "") +
          (validNum(dnVal) ? '<div class="tt-row">Density: <strong>' + dnVal.toFixed(2) + " cm^-3</strong></div>" : "");
        tipEl.hidden = false;
        const tw = tipEl.offsetWidth || 190;
        let left = hx + 14;
        if (left + tw > W - 8) left = Math.max(8, hx - tw - 14);
        tipEl.style.left = left + "px";
        tipEl.style.top = (P.t + 10) + "px";
      }
    } else if (tipEl) {
      tipEl.hidden = true;
    }

    if (badge) badge.textContent = document.body.dataset.staticMode === "true" ? "STATIC SNAPSHOT" : "LIVE STREAM";
  }

  canvas.addEventListener("mousemove", function (ev) {
    if (labels.length < 2) return;
    const rect = canvas.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const W = Math.max(320, Math.floor(rect.width || 680));
    const P = { l: 56, r: 56 };
    const frac = Math.max(0, Math.min(1, (mx - P.l) / Math.max(1, W - P.l - P.r)));
    hoverIdx = Math.round(frac * (labels.length - 1));
    draw();
  });
  canvas.addEventListener("mouseleave", function () {
    hoverIdx = null;
    draw();
  });

  draw();
  window.addEventListener("resize", draw);
  window.addEventListener("smc-theme-changed", draw);
  window.addEventListener("smc-layout-changed", draw);
})();
