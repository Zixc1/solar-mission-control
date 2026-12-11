/* Interactive 2D Heliographic Active Region Solar Disc (Stonyhurst orthographic projection). */
(function () {
  "use strict";
  if (typeof document === "undefined" || typeof window === "undefined") return;

  const canvas = document.getElementById("ar-disc-canvas");
  const dataEl = document.getElementById("smc-ar-disc");
  if (!canvas || !dataEl) return;

  let regions = [];
  try {
    const parsed = JSON.parse(dataEl.textContent || "[]");
    if (Array.isArray(parsed)) regions = parsed;
  } catch (_) {
    regions = [];
  }

  const gridBtn = document.getElementById("ar-disc-grid-toggle");
  const labelsBtn = document.getElementById("ar-disc-labels-toggle");
  const detailEl = document.getElementById("ar-disc-detail");

  let showGrid = true;
  let showLabels = true;
  let selectedIdx = regions.length ? 0 : -1;
  let hitNodes = [];

  function tierColor(tier) {
    if (tier === "HIGH") return "#ef4444";
    if (tier === "ELEVATED") return "#f97316";
    if (tier === "MODERATE") return "#eab308";
    return "#10b981";
  }

  function project(latDeg, lonDeg, cx, cy, R) {
    const lat = (latDeg * Math.PI) / 180;
    const lon = (lonDeg * Math.PI) / 180;
    // Stonyhurst: +lon = West (right on solar disc), +lat = North (up)
    const x = cx + R * Math.cos(lat) * Math.sin(lon);
    const y = cy - R * Math.sin(lat);
    return { x: x, y: y };
  }

  function updateDetail() {
    if (!detailEl) return;
    if (selectedIdx < 0 || selectedIdx >= regions.length) {
      detailEl.innerHTML = '<p class="muted">No numbered active regions mapped on the visible solar disc.</p>';
      return;
    }
    const r = regions[selectedIdx];
    const col = tierColor(r.risk_tier);
    const areaTxt = typeof r.area_msh === "number" ? Math.round(r.area_msh) + " msh" : "—";
    const probTxt =
      (typeof r.c_prob === "number" ? Math.round(r.c_prob) + "%" : "—") + " / " +
      (typeof r.m_prob === "number" ? Math.round(r.m_prob) + "%" : "—") + " / " +
      (typeof r.x_prob === "number" ? Math.round(r.x_prob) + "%" : "—");
    detailEl.innerHTML =
      '<div class="ar-detail-head"><strong style="color:' + col + '">AR ' + r.region + "</strong>" +
      '<span class="mono-pill">' + r.location + "</span>" +
      '<span class="mono-pill">' + r.risk_tier + "</span></div>" +
      '<p class="muted">' + r.limb_geometry + "</p>" +
      '<dl class="meta-grid">' +
      "<dt>Magnetic Class</dt><dd>" + r.mag_class + (r.complexity ? " (" + r.complexity + ")" : "") + "</dd>" +
      "<dt>Sunspot Area</dt><dd>" + areaTxt + "</dd>" +
      "<dt>24h C / M / X</dt><dd>" + probTxt + "</dd>" +
      "</dl>";
  }

  function draw() {
    const rect = canvas.getBoundingClientRect();
    const size = Math.max(220, Math.min(360, Math.round(rect.width || 280)));
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const light = document.body.classList.contains("theme-light");
    ctx.fillStyle = light ? "#f8fafc" : "#050b14";
    ctx.fillRect(0, 0, size, size);

    const cx = size * 0.5;
    const cy = size * 0.5;
    const R = size * 0.41;

    // Solar disc gradient
    const grad = ctx.createRadialGradient(cx - R * 0.12, cy - R * 0.12, R * 0.08, cx, cy, R);
    grad.addColorStop(0, "#fbbf24");
    grad.addColorStop(0.6, "#b45309");
    grad.addColorStop(1, "#451a03");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.arc(cx, cy, R, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = "rgba(251, 191, 36, 0.55)";
    ctx.lineWidth = 1.5;
    ctx.stroke();

    if (showGrid) {
      ctx.save();
      ctx.strokeStyle = "rgba(255, 255, 255, 0.18)";
      ctx.lineWidth = 0.8;
      // Parallels of latitude
      [-60, -30, 0, 30, 60].forEach(function (lat) {
        const y = cy - R * Math.sin((lat * Math.PI) / 180);
        const halfW = R * Math.cos((lat * Math.PI) / 180);
        ctx.beginPath();
        ctx.moveTo(cx - halfW, y);
        ctx.lineTo(cx + halfW, y);
        ctx.stroke();
      });
      // Meridians of longitude
      [-60, -30, 0, 30, 60].forEach(function (lon) {
        ctx.beginPath();
        for (let lat = -88; lat <= 88; lat += 4) {
          const p = project(lat, lon, cx, cy, R);
          if (lat === -88) ctx.moveTo(p.x, p.y);
          else ctx.lineTo(p.x, p.y);
        }
        ctx.stroke();
      });
      ctx.restore();
    }

    // N/S/E/W labels
    ctx.fillStyle = light ? "#334155" : "#94a3b8";
    ctx.font = "700 10px ui-monospace, monospace";
    ctx.textAlign = "center";
    ctx.fillText("N", cx, cy - R - 6);
    ctx.fillText("S", cx, cy + R + 13);
    ctx.textAlign = "right";
    ctx.fillText("E", cx - R - 6, cy + 4);
    ctx.textAlign = "left";
    ctx.fillText("W", cx + R + 6, cy + 4);

    // Plot AR markers
    hitNodes = [];
    regions.forEach(function (r, idx) {
      const p = project(Number(r.lat_deg) || 0, Number(r.lon_deg) || 0, cx, cy, R);
      const rad = Math.max(5.5, Math.min(13, 4.5 + Math.sqrt(Math.max(10, Number(r.area_msh) || 30)) * 0.36));
      const col = tierColor(r.risk_tier);
      const isSel = idx === selectedIdx;

      if (isSel) {
        ctx.beginPath();
        ctx.arc(p.x, p.y, rad + 4, 0, Math.PI * 2);
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
      ctx.fillStyle = col;
      ctx.beginPath();
      ctx.arc(p.x, p.y, rad, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "#0f172a";
      ctx.lineWidth = 1.2;
      ctx.stroke();

      if (showLabels) {
        ctx.fillStyle = "#f8fafc";
        ctx.font = "700 10px ui-monospace, monospace";
        ctx.textAlign = p.x > cx + R * 0.45 ? "right" : "left";
        const dx = p.x > cx + R * 0.45 ? -(rad + 4) : (rad + 4);
        ctx.fillText(String(r.region), p.x + dx, p.y + 3);
      }
      hitNodes.push({ x: p.x, y: p.y, r: rad + 6, idx: idx });
    });
  }

  canvas.addEventListener("click", function (ev) {
    const rect = canvas.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const my = ev.clientY - rect.top;
    for (let i = 0; i < hitNodes.length; i++) {
      const n = hitNodes[i];
      if (Math.hypot(mx - n.x, my - n.y) <= n.r) {
        selectedIdx = n.idx;
        updateDetail();
        draw();
        return;
      }
    }
  });

  if (gridBtn) {
    gridBtn.addEventListener("click", function () {
      showGrid = !showGrid;
      gridBtn.setAttribute("aria-pressed", showGrid ? "true" : "false");
      draw();
    });
  }
  if (labelsBtn) {
    labelsBtn.addEventListener("click", function () {
      showLabels = !showLabels;
      labelsBtn.setAttribute("aria-pressed", showLabels ? "true" : "false");
      draw();
    });
  }

  window.addEventListener("resize", draw);
  window.addEventListener("smc-theme-changed", draw);
  window.addEventListener("smc-layout-changed", function () { window.setTimeout(draw, 40); });

  updateDetail();
  draw();
})();
