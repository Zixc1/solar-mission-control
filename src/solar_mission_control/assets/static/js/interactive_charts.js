/* Self-contained HiDPI Canvas 2D Interactive Chart Engine (hover real values, zoom, legend toggles, CSV export). */
(function () {
  "use strict";
  if (typeof document === "undefined" || typeof window === "undefined") return;

  const dataNode = document.getElementById("smc-chart-data");
  let CHART_DATA = {};
  if (dataNode) {
    try {
      CHART_DATA = JSON.parse(dataNode.textContent || "{}");
    } catch (_) {
      CHART_DATA = {};
    }
  }

  function validNum(v) {
    return typeof v === "number" && Number.isFinite(v);
  }

  function parseMs(ts) {
    if (!ts) return NaN;
    const ms = Date.parse(String(ts));
    return Number.isFinite(ms) ? ms : NaN;
  }

  function fmtUtc(ms, shortOnly) {
    if (!Number.isFinite(ms)) return "N/A";
    const d = new Date(ms);
    if (shortOnly) {
      return d.toISOString().slice(11, 16) + "Z";
    }
    return d.toISOString().slice(5, 16).replace("T", " ") + " UTC";
  }

  function fmtSci(v) {
    if (!validNum(v)) return "N/A";
    if (v === 0) return "0";
    const av = Math.abs(v);
    if (av < 1e-2 || av >= 1e5) return v.toExponential(2);
    if (av < 10) return v.toFixed(2);
    if (av < 100) return v.toFixed(1);
    return Math.round(v).toString();
  }

  function xrayClassLabel(flux) {
    if (!validNum(flux) || flux <= 0) return "N/A";
    if (flux >= 1e-4) return "X" + (flux / 1e-4).toFixed(1);
    if (flux >= 1e-5) return "M" + (flux / 1e-5).toFixed(1);
    if (flux >= 1e-6) return "C" + (flux / 1e-6).toFixed(1);
    if (flux >= 1e-7) return "B" + (flux / 1e-7).toFixed(1);
    return "A" + (flux / 1e-8).toFixed(1);
  }

  function protonScaleLabel(pfu) {
    if (!validNum(pfu)) return "";
    if (pfu >= 100000) return " (S5)";
    if (pfu >= 10000) return " (S4)";
    if (pfu >= 1000) return " (S3)";
    if (pfu >= 100) return " (S2)";
    if (pfu >= 10) return " (S1)";
    return " (S0)";
  }

  function kpScaleColor(kp) {
    if (kp >= 9) return "#ef4444";
    if (kp >= 8) return "#f97316";
    if (kp >= 7) return "#fb923c";
    if (kp >= 6) return "#f59e0b";
    if (kp >= 5) return "#eab308";
    return "#10b981";
  }

  function themeColors() {
    const light = document.body.classList.contains("theme-light");
    return light
      ? {
          bg: "#ffffff",
          plotBg: "#f8fafc",
          grid: "#cbd5e1",
          ink: "#0f172a",
          muted: "#475569",
          accent: "#0284c7",
          crosshair: "rgba(2, 132, 199, 0.72)",
          selectBg: "rgba(2, 132, 199, 0.14)",
        }
      : {
          bg: "#0c0f16",
          plotBg: "#080a0f",
          grid: "#1b2230",
          ink: "#e2e8f0",
          muted: "#94a3b8",
          accent: "#38bdf8",
          crosshair: "rgba(56, 189, 248, 0.78)",
          selectBg: "rgba(56, 189, 248, 0.14)",
        };
  }

  function escapeHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function drawNiceTimeTicks(c, plotBox, tMin, tMax, T, shortLabels) {
    const nTicks = Math.max(3, Math.min(7, Math.floor(plotBox.w / 105)));
    c.fillStyle = T.muted;
    c.font = "11px ui-monospace, SFMono-Regular, Menlo, monospace";
    c.textAlign = "center";
    for (let i = 0; i <= nTicks; i++) {
      const frac = i / nTicks;
      const ms = tMin + frac * (tMax - tMin);
      const x = plotBox.x + frac * plotBox.w;
      c.strokeStyle = T.grid;
      c.lineWidth = 1;
      c.beginPath();
      c.moveTo(x, plotBox.y);
      c.lineTo(x, plotBox.y + plotBox.h);
      c.stroke();
      const align = i === 0 ? "left" : i === nTicks ? "right" : "center";
      c.textAlign = align;
      const lbl = shortLabels ? fmtUtc(ms, true) : new Date(ms).toISOString().slice(5, 16).replace("T", " ");
      c.fillText(lbl, x, plotBox.y + plotBox.h + 15);
    }
  }

  function drawLineSeries(c, pts, xFn, yFn, color, lw, dashed, fillZeroY, areaAlpha, maxGapMs) {
    if (!pts.length) return;
    c.save();
    c.strokeStyle = color;
    c.lineWidth = lw || 1.8;
    c.lineJoin = "round";
    if (dashed) c.setLineDash([5, 4]);
    c.beginPath();
    let segStarted = false;
    let segFirstX = 0;
    let segLastX = 0;
    let prevValidX = null;
    const fillPts = [];
    function flushSegment() {
      if (!segStarted) return;
      if (fillPts.length > 1) {
        c.stroke();
        if (validNum(fillZeroY)) {
          c.save();
          c.fillStyle = color;
          c.globalAlpha = areaAlpha || 0.14;
          c.lineTo(segLastX, fillZeroY);
          c.lineTo(segFirstX, fillZeroY);
          c.closePath();
          c.fill();
          c.restore();
        }
      } else if (fillPts.length === 1) {
        c.save();
        c.fillStyle = color;
        c.beginPath();
        c.arc(fillPts[0][0], fillPts[0][1], 1.5, 0, Math.PI * 2);
        c.fill();
        c.restore();
      }
      c.beginPath();
      segStarted = false;
      fillPts.length = 0;
    }
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i];
      if (!p || !validNum(p.x) || !validNum(p.y)) {
        if (!validNum(maxGapMs)) {
          flushSegment();
        }
        continue;
      }
      if (validNum(maxGapMs) && prevValidX !== null && p.x - prevValidX > maxGapMs) {
        flushSegment();
      }
      prevValidX = p.x;
      const px = xFn(p.x);
      const py = yFn(p.y);
      if (!segStarted) {
        c.moveTo(px, py);
        segStarted = true;
        segFirstX = px;
      } else {
        c.lineTo(px, py);
      }
      segLastX = px;
      fillPts.push([px, py]);
    }
    flushSegment();
    c.restore();
  }

  function nearestTimePoint(arr, tMs) {
    if (!arr || !arr.length || !Number.isFinite(tMs)) return null;
    let lo = 0;
    let hi = arr.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (arr[mid].x < tMs) lo = mid + 1;
      else hi = mid;
    }
    if (lo > 0 && Math.abs(arr[lo - 1].x - tMs) <= Math.abs(arr[lo].x - tMs)) {
      return arr[lo - 1];
    }
    return arr[lo];
  }

  function chartHasData(key, d) {
    if (!d) return false;
    switch (key) {
      case "risk_timeline":
        return (d.historical && d.historical.length > 0) || (d.forecast && d.forecast.length > 0);
      case "risk_trend":
      case "live_risk_sparkline":
        return d.points ? d.points.length >= 2 : (d.historical && d.historical.length >= 2);
      case "geomagnetic":
        return (d.kp_obs && d.kp_obs.length > 0) || (d.kp_fc && d.kp_fc.length > 0) || (d.dst && d.dst.length > 0);
      case "auroral_boundary":
        return (d.obs && d.obs.length > 0) || (d.fc && d.fc.length > 0);
      case "solar_wind":
        return d.t && d.t.length >= 2;
      case "xray":
        return d.t && d.t.length >= 2;
      case "protons":
        return d.t && d.t.length >= 2;
      case "active_regions":
        return d.items && d.items.length > 0;
      case "cmes":
        return d.items && d.items.length > 0;
      case "cme_arrival_windows":
        return d.items && d.items.length > 0;
      case "cme_speed_transit":
        return d.points && d.points.length > 0;
      case "f107":
        return d.items && d.items.length >= 2;
      case "overview":
        return Boolean(d.components && d.components.length);
      default:
        return false;
    }
  }

  function exportCsvForChart(key, d, title) {
    const rows = [];
    if (key === "solar_wind" && d.t) {
      rows.push("timestamp_utc,speed_kms,density_cm3,temp_k,bt_nt,bz_nt,newell");
      for (let i = 0; i < d.t.length; i++) {
        rows.push([d.t[i], d.speed[i], d.density[i], d.temperature[i], d.bt[i], d.bz[i], d.newell[i]].join(","));
      }
    } else if (key === "xray" && d.t) {
      rows.push("timestamp_utc,flux_long_wm2,flux_short_wm2");
      for (let i = 0; i < d.t.length; i++) rows.push([d.t[i], d.long[i], d.short[i]].join(","));
    } else if (key === "protons" && d.t) {
      rows.push("timestamp_utc,ge10mev_pfu,ge50mev_pfu,ge100mev_pfu");
      for (let i = 0; i < d.t.length; i++) rows.push([d.t[i], d.p10[i], d.p50[i], d.p100[i]].join(","));
    } else if ((key === "risk_timeline" || key === "risk_trend") && (d.points || d.historical)) {
      rows.push("kind,timestamp_utc,composite,xray,protons,geomagnetic,solar_wind");
      (d.points || d.historical || []).forEach(function (r) {
        rows.push(["historical", r.t, r.composite, r.xray, r.protons, r.geomagnetic, r.solar_wind].join(","));
      });
      (d.forecast || []).forEach(function (r) {
        rows.push(["forecast", r.t, r.composite, r.xray, r.protons, r.geomagnetic, r.solar_wind].join(","));
      });
    } else if (key === "geomagnetic") {
      rows.push("series,timestamp_utc,value");
      (d.kp_obs || []).forEach(function (p) { rows.push(["kp_obs", p.t, p.v].join(",")); });
      (d.kp_fc || []).forEach(function (p) { rows.push(["kp_fc", p.t, p.v].join(",")); });
      (d.dst || []).forEach(function (p) { rows.push(["dst_nt", p.t, p.v].join(",")); });
    } else if (key === "f107" && d.items) {
      rows.push("timestamp_utc,f107_sfu,smoothed_13m_sfu");
      d.items.forEach(function (p) { rows.push([p.t, p.flux, p.smoothed_13m].join(",")); });
    } else if (key === "active_regions" && d.items) {
      rows.push("region,location,area_msh,mag_class,c_prob,m_prob,x_prob");
      d.items.forEach(function (p) { rows.push([p.region, p.location, p.area, p.mag_class, p.c, p.m, p.x].join(",")); });
    } else if (key === "cme_arrival_windows" && d.items) {
      rows.push("cme_index,start_time_utc,pos_speed_kms,geometry_speed_estimate_kms,eta_utc,lower_utc,upper_utc,uncertainty_hours,method");
      d.items.forEach(function (p) {
        const geomSpeed = p.geometry_speed_estimate_kms != null ? p.geometry_speed_estimate_kms : (p.v3d_kms != null ? p.v3d_kms : "");
        rows.push([p.idx, p.start_time, p.speed_kms, geomSpeed, p.eta_utc, p.lower_utc, p.upper_utc, p.uncertainty_hours, p.method].join(","));
      });
    } else {
      rows.push(JSON.stringify(d, null, 2));
    }
    const blob = new Blob([rows.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = (key || "chart") + "_series.csv";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 0);
  }

  function mountInteractiveChart(container, key, rawData, compactMode) {
    if (!container || !chartHasData(key, rawData)) return false;

    container.innerHTML = "";
    const state = {
      hidden: Object.create(null),
      zoomRange: null, // [tMin, tMax] in ms
      dragStartX: null,
      dragCurrX: null,
      hoverX: null,
      hoverY: null,
      hitTargets: [], // for scatter/bar charts
      plotAreas: [],
      xDomain: null,
    };

    let legendBar = null;
    if (!compactMode) {
      legendBar = document.createElement("div");
      legendBar.className = "chart-legend-bar";
      container.appendChild(legendBar);
    }

    const wrap = document.createElement("div");
    wrap.className = compactMode ? "interactive-canvas-wrap compact" : "interactive-canvas-wrap";
    const canvas = document.createElement("canvas");
    canvas.className = "interactive-canvas";
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", "Interactive curve for " + key.replace(/_/g, " "));
    wrap.appendChild(canvas);

    const tooltip = document.createElement("div");
    tooltip.className = "chart-tooltip";
    tooltip.hidden = true;
    wrap.appendChild(tooltip);
    container.appendChild(wrap);

    function setLegendItems(items) {
      if (!legendBar) return;
      if (!items || !items.length) {
        legendBar.innerHTML = "";
        return;
      }
      if (legendBar.dataset.rendered === "1") {
        Array.from(legendBar.querySelectorAll(".legend-pill")).forEach(function (btn) {
          btn.classList.toggle("off", !!state.hidden[btn.dataset.series]);
        });
        return;
      }
      legendBar.dataset.rendered = "1";
      items.forEach(function (it) {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "legend-pill";
        btn.dataset.series = it.id;
        btn.innerHTML = '<span class="legend-swatch" style="background:' + escapeHtml(it.color) + '"></span>' + escapeHtml(it.label);
        btn.addEventListener("click", function () {
          state.hidden[it.id] = !state.hidden[it.id];
          draw();
        });
        legendBar.appendChild(btn);
      });
      const hint = document.createElement("span");
      hint.className = "chart-hover-hint";
      hint.textContent = "Hover curve for exact value | Drag to zoom";
      legendBar.appendChild(hint);
    }

    function positionTooltip(px, py, W, H, htmlStr) {
      if (!htmlStr) {
        tooltip.hidden = true;
        return;
      }
      tooltip.innerHTML = htmlStr;
      tooltip.hidden = false;
      const tw = tooltip.offsetWidth || 200;
      const th = tooltip.offsetHeight || 80;
      let left = px + 14;
      let top = py - th / 2;
      if (left + tw > W - 6) left = Math.max(6, px - tw - 14);
      if (top < 6) top = 6;
      if (top + th > H - 6) top = Math.max(6, H - th - 6);
      tooltip.style.left = left + "px";
      tooltip.style.top = top + "px";
    }

    function computeAutoY(vals, minPad, floorZero) {
      const finite = vals.filter(validNum);
      if (!finite.length) return [0, 1];
      let lo = Math.min.apply(null, finite);
      let hi = Math.max.apply(null, finite);
      if (lo === hi) {
        lo -= Math.max(1, Math.abs(lo) * 0.1);
        hi += Math.max(1, Math.abs(hi) * 0.1);
      } else {
        const pad = (hi - lo) * (minPad || 0.12);
        lo -= pad;
        hi += pad;
      }
      if (floorZero && lo < 0 && Math.min.apply(null, finite) >= 0) lo = 0;
      return [lo, hi];
    }

    function drawYAxis(c, box, yMin, yMax, T, fmtFn, rightSide, fixedTicks) {
      const ticks = fixedTicks || 4;
      c.font = "11px ui-monospace, SFMono-Regular, Menlo, monospace";
      c.fillStyle = T.muted;
      c.textAlign = rightSide ? "left" : "right";
      const valList = Array.isArray(fixedTicks) ? fixedTicks : null;
      const count = valList ? valList.length : ticks + 1;
      for (let i = 0; i < count; i++) {
        const v = valList ? valList[i] : yMax - ((yMax - yMin) * i) / ticks;
        const py = box.y + ((yMax - v) / (yMax - yMin)) * box.h;
        if (!valList || (py >= box.y - 2 && py <= box.y + box.h + 2)) {
          if (!rightSide) {
            c.strokeStyle = T.grid;
            c.lineWidth = 1;
            c.beginPath();
            c.moveTo(box.x, py);
            c.lineTo(box.x + box.w, py);
            c.stroke();
          }
          const lblY = i === 0 ? py + 9 : (i === count - 1 ? py - 2 : py + 4);
          c.fillText(fmtFn ? fmtFn(v) : String(Math.round(v)), rightSide ? box.x + box.w + 6 : box.x - 7, lblY);
        }
      }
    }

    function draw() {
      const rect = wrap.getBoundingClientRect();
      const dpr = Math.max(1, window.devicePixelRatio || 1);
      const W = Math.max(240, Math.floor(rect.width || 620));
      let defaultH = compactMode ? 96 : 290;
      if (key === "solar_wind") defaultH = 440;
      else if (key === "geomagnetic" || key === "cme_arrival_windows") defaultH = 340;
      else if (key === "overview" || key === "active_regions") defaultH = 290;
      const H = defaultH;
      wrap.style.height = H + "px";
      canvas.width = W * dpr;
      canvas.height = H * dpr;
      const c = canvas.getContext("2d");
      if (!c) return;
      c.setTransform(dpr, 0, 0, dpr, 0, 0);
      c.clearRect(0, 0, W, H);

      const T = themeColors();
      c.fillStyle = T.bg;
      c.fillRect(0, 0, W, H);

      state.hitTargets = [];
      state.plotAreas = [];
      state.xDomain = null;

      if (key === "risk_timeline" || key === "risk_trend" || key === "live_risk_sparkline") {
        renderRiskChart(c, W, H, T);
      } else if (key === "solar_wind") {
        renderSolarWindStack(c, W, H, T);
      } else if (key === "xray") {
        renderXrayChart(c, W, H, T);
      } else if (key === "protons") {
        renderProtonChart(c, W, H, T);
      } else if (key === "geomagnetic") {
        renderGeomagneticChart(c, W, H, T);
      } else if (key === "auroral_boundary") {
        renderAuroralChart(c, W, H, T);
      } else if (key === "f107") {
        renderF107Chart(c, W, H, T);
      } else if (key === "active_regions") {
        renderActiveRegionsChart(c, W, H, T);
      } else if (key === "cmes") {
        renderCmesScatter(c, W, H, T);
      } else if (key === "cme_arrival_windows") {
        renderCmeArrivalWindows(c, W, H, T);
      } else if (key === "cme_speed_transit") {
        renderCmeTransitScatter(c, W, H, T);
      } else if (key === "overview") {
        renderOverviewChart(c, W, H, T);
      }

      // Draw active drag-zoom box
      if (state.dragStartX !== null && state.dragCurrX !== null && state.plotAreas.length) {
        const box = state.plotAreas[0];
        const x0 = Math.max(box.x, Math.min(state.dragStartX, state.dragCurrX));
        const x1 = Math.min(box.x + box.w, Math.max(state.dragStartX, state.dragCurrX));
        if (x1 - x0 > 4) {
          c.fillStyle = T.selectBg;
          c.fillRect(x0, box.y, x1 - x0, box.h);
          c.strokeStyle = T.accent;
          c.lineWidth = 1;
          c.strokeRect(x0, box.y, x1 - x0, box.h);
        }
      }
    }

    function renderRiskChart(c, W, H, T) {
      const specs = [
        { id: "composite", label: "Composite Risk", color: "#f8fafc", lw: 2.5 },
        { id: "xray", label: "X-Ray", color: "#f59e0b", lw: 1.4 },
        { id: "protons", label: "Protons", color: "#a78bfa", lw: 1.4 },
        { id: "geomagnetic", label: "Geomagnetic", color: "#10b981", lw: 1.4 },
        { id: "solar_wind", label: "Solar Wind", color: "#38bdf8", lw: 1.4 },
      ];
      if (!compactMode) setLegendItems(specs.map(function (s) {
        return { id: s.id, label: s.label, color: s.id === "composite" && document.body.classList.contains("theme-light") ? "#0f172a" : s.color };
      }));

      const histRows = (key === "risk_trend" || key === "live_risk_sparkline")
        ? (rawData.points || rawData.historical || [])
        : (rawData.historical || []);
      const fcRows = key === "risk_timeline" ? (rawData.forecast || []) : [];

      const allTimes = [];
      histRows.concat(fcRows).forEach(function (r) {
        const ms = parseMs(r.t);
        if (Number.isFinite(ms)) allTimes.push(ms);
      });
      if (!allTimes.length) return;
      let tMin = Math.min.apply(null, allTimes);
      let tMax = Math.max.apply(null, allTimes);
      if (state.zoomRange) { tMin = state.zoomRange[0]; tMax = state.zoomRange[1]; }
      if (tMax <= tMin) tMax = tMin + 3600000;
      state.xDomain = [tMin, tMax];

      const P = compactMode ? { l: 28, r: 10, t: 8, b: 18 } : { l: 48, r: 18, t: 18, b: 28 };
      const box = { x: P.l, y: P.t, w: W - P.l - P.r, h: H - P.t - P.b };
      state.plotAreas = [box];

      c.fillStyle = T.plotBg;
      c.fillRect(box.x, box.y, box.w, box.h);

      // Risk threshold tint bands
      const bands = [
        [20, 40, "rgba(245, 158, 11, 0.06)"],
        [40, 60, "rgba(249, 115, 22, 0.08)"],
        [60, 80, "rgba(239, 68, 68, 0.09)"],
        [80, 100, "rgba(185, 28, 28, 0.12)"],
      ];
      const yFn = function (v) { return box.y + ((100 - v) / 100) * box.h; };
      const xFn = function (ms) { return box.x + ((ms - tMin) / (tMax - tMin)) * box.w; };
      bands.forEach(function (b) {
        const yTop = yFn(b[1]);
        const yBot = yFn(b[0]);
        c.fillStyle = b[2];
        c.fillRect(box.x, yTop, box.w, yBot - yTop);
      });

      drawYAxis(c, box, 0, 100, T, function (v) { return String(Math.round(v)); }, false, compactMode ? [0, 50, 100] : [0, 20, 40, 60, 80, 100]);
      if (!compactMode) drawNiceTimeTicks(c, box, tMin, tMax, T, false);

      function toPts(rows, field) {
        return rows.map(function (r) {
          const ms = parseMs(r.t);
          if (!Number.isFinite(ms) || ms < tMin || ms > tMax) return null;
          return { x: ms, y: r[field], raw: r };
        }).filter(Boolean);
      }

      const activeSpecs = compactMode ? [specs[0]] : specs;
      activeSpecs.forEach(function (s) {
        if (state.hidden[s.id]) return;
        const col = (s.id === "composite" && document.body.classList.contains("theme-light")) ? "#0f172a" : s.color;
        const hPts = toPts(histRows, s.id);
        drawLineSeries(c, hPts, xFn, yFn, col, s.lw, false, s.id === "composite" ? yFn(0) : null, compactMode ? 0.18 : 0.08);
        if (fcRows.length) {
          const fPts = toPts(fcRows, s.id);
          drawLineSeries(c, fPts, xFn, yFn, col, s.lw, true, null, 0);
        }
      });

      // Forecast divider line
      if (histRows.length && fcRows.length) {
        const divMs = parseMs(fcRows[0].t);
        if (Number.isFinite(divMs) && divMs >= tMin && divMs <= tMax) {
          const dx = xFn(divMs);
          c.save();
          c.strokeStyle = T.muted;
          c.setLineDash([4, 4]);
          c.beginPath();
          c.moveTo(dx, box.y);
          c.lineTo(dx, box.y + box.h);
          c.stroke();
          c.restore();
        }
      }

      // Hover readout
      if (state.hoverX !== null && state.hoverX >= box.x && state.hoverX <= box.x + box.w) {
        const hoverMs = tMin + ((state.hoverX - box.x) / box.w) * (tMax - tMin);
        const merged = histRows.concat(fcRows).map(function (r, idx) {
          return { x: parseMs(r.t), kind: idx < histRows.length ? "Observed" : "Forecast", raw: r };
        }).filter(function (p) { return Number.isFinite(p.x) && p.x >= tMin && p.x <= tMax; });
        merged.sort(function (a, b) { return a.x - b.x; });
        const snap = nearestTimePoint(merged, hoverMs);
        if (snap) {
          const sx = xFn(snap.x);
          c.save();
          c.strokeStyle = T.crosshair;
          c.lineWidth = 1;
          c.beginPath();
          c.moveTo(sx, box.y);
          c.lineTo(sx, box.y + box.h);
          c.stroke();
          c.restore();

          const lines = ['<div class="tt-time">' + escapeHtml(fmtUtc(snap.x, false)) + " (" + snap.kind + ")</div>"];
          activeSpecs.forEach(function (s) {
            if (state.hidden[s.id]) return;
            const v = snap.raw[s.id];
            const col = (s.id === "composite" && document.body.classList.contains("theme-light")) ? "#0f172a" : s.color;
            if (validNum(v)) {
              const py = yFn(v);
              c.fillStyle = col;
              c.beginPath();
              c.arc(sx, py, 4, 0, Math.PI * 2);
              c.fill();
              lines.push('<div class="tt-row"><span class="tt-dot" style="background:' + col + '"></span>' + s.label + ': <strong>' + v.toFixed(1) + "/100</strong></div>");
            } else {
              lines.push('<div class="tt-row"><span class="tt-dot" style="background:' + col + '"></span>' + s.label + ': <strong>N/A</strong></div>');
            }
          });
          positionTooltip(sx, state.hoverY || box.y + 30, W, H, lines.join(""));
        }
      } else {
        tooltip.hidden = true;
      }
    }

    function renderSolarWindStack(c, W, H, T) {
      const specs = [
        { id: "speed", label: "Speed (km/s)", color: "#22d3ee" },
        { id: "density", label: "Density (cm^-3)", color: "#10b981" },
        { id: "temperature", label: "Log Tp (K)", color: "#a78bfa" },
        { id: "mag", label: "|B| & Bz (nT)", color: "#ef4444" },
        { id: "newell", label: "Newell Coupling", color: "#f59e0b" },
      ];
      setLegendItems(specs);

      const times = (rawData.t || []).map(parseMs);
      if (times.length < 2) return;
      let tMin = Math.min.apply(null, times.filter(Number.isFinite));
      let tMax = Math.max.apply(null, times.filter(Number.isFinite));
      if (state.zoomRange) { tMin = state.zoomRange[0]; tMax = state.zoomRange[1]; }
      if (tMax <= tMin) tMax = tMin + 3600000;
      state.xDomain = [tMin, tMax];

      const visiblePanels = [
        { id: "speed", title: "Speed [km/s]", arr: rawData.speed, col: "#22d3ee", unit: "km/s" },
        { id: "density", title: "Density [cm^-3]", arr: rawData.density, col: "#10b981", unit: "cm^-3" },
        { id: "temperature", title: "Log Tp [K]", arr: rawData.temperature, col: "#a78bfa", unit: "K", log: true },
        { id: "mag", title: "IMF |B| & Bz [nT]", arr: rawData.bz, arr2: rawData.bt, col: "#38bdf8", col2: "#94a3b8", unit: "nT", bipolar: true },
        { id: "newell", title: "Newell dPhi/dt", arr: rawData.newell, col: "#f59e0b", unit: "" },
      ].filter(function (p) { return !state.hidden[p.id]; });

      if (!visiblePanels.length) { tooltip.hidden = true; return; }
      const P = { l: 58, r: 16, t: 12, b: 26 };
      const gap = 8;
      const availH = H - P.t - P.b - gap * (visiblePanels.length - 1);
      const panH = Math.max(46, availH / visiblePanels.length);
      const xFn = function (ms) { return P.l + ((ms - tMin) / (tMax - tMin)) * (W - P.l - P.r); };

      const indexed = [];
      for (let i = 0; i < times.length; i++) {
        if (Number.isFinite(times[i]) && times[i] >= tMin && times[i] <= tMax) {
          indexed.push({ x: times[i], i: i });
        }
      }

      visiblePanels.forEach(function (pan, pIdx) {
        const box = { x: P.l, y: P.t + pIdx * (panH + gap), w: W - P.l - P.r, h: panH };
        state.plotAreas.push(box);
        c.fillStyle = T.plotBg;
        c.fillRect(box.x, box.y, box.w, box.h);

        const pts1 = indexed.map(function (it) {
          const val = pan.arr ? pan.arr[it.i] : null;
          return { x: it.x, y: pan.log ? (validNum(val) && val > 0 ? Math.log10(val) : null) : val };
        });
        const pts2 = pan.arr2 ? indexed.map(function (it) { return { x: it.x, y: pan.arr2[it.i] }; }) : [];

        const allVals = pts1.concat(pts2).map(function (p) { return p.y; }).filter(validNum);
        const magLim = allVals.length ? Math.max(5, Math.ceil(Math.max.apply(null, allVals.map(Math.abs)) * 1.25)) : 10;
        let dom = pan.bipolar
          ? [-magLim, magLim]
          : computeAutoY(allVals, 0.14, !pan.log);
        const yFn = function (v) { return box.y + ((dom[1] - v) / (dom[1] - dom[0])) * box.h; };

        drawYAxis(c, box, dom[0], dom[1], T, function (v) {
          return pan.log ? "1e" + v.toFixed(1) : fmtSci(v);
        }, false, 2);

        if (pan.id === "speed") {
          [500, 600].forEach(function (lvl) {
            if (lvl >= dom[0] && lvl <= dom[1]) {
              c.save();
              c.strokeStyle = "rgba(245, 158, 11, 0.55)";
              c.setLineDash([4, 4]);
              c.beginPath();
              c.moveTo(box.x, yFn(lvl));
              c.lineTo(box.x + box.w, yFn(lvl));
              c.stroke();
              c.restore();
            }
          });
        }
        const gapMs = 20 * 60000;
        if (pan.bipolar) {
          const y0 = yFn(0);
          c.strokeStyle = T.muted;
          c.lineWidth = 0.9;
          c.beginPath();
          c.moveTo(box.x, y0);
          c.lineTo(box.x + box.w, y0);
          c.stroke();
          drawLineSeries(c, pts2, xFn, yFn, pan.col2, 1.1, false, null, 0, gapMs);
          // Fill northward Bz > 0 in emerald and southward Bz < 0 in crimson
          const northPts = pts1.map(function (p) {
            return { x: p.x, y: validNum(p.y) && p.y > 0 ? p.y : null };
          });
          const southPts = pts1.map(function (p) {
            return { x: p.x, y: validNum(p.y) && p.y < 0 ? p.y : null };
          });
          drawLineSeries(c, northPts, xFn, yFn, "#10b981", 0.1, false, y0, 0.18, null);
          drawLineSeries(c, southPts, xFn, yFn, "#ef4444", 0.1, false, y0, 0.28, null);
          drawLineSeries(c, pts1, xFn, yFn, pan.col, 1.6, false, null, 0, gapMs);
        } else {
          drawLineSeries(c, pts1, xFn, yFn, pan.col, 1.6, false, null, 0, gapMs);
          if (pan.id === "newell" && 4421 >= dom[0] && 4421 <= dom[1]) {
            const yAvg = yFn(4421);
            c.save();
            c.strokeStyle = "#94a3b8";
            c.lineWidth = 1;
            c.setLineDash([4, 4]);
            c.beginPath();
            c.moveTo(box.x, yAvg);
            c.lineTo(box.x + box.w, yAvg);
            c.stroke();
            c.restore();
          }
        }

        c.save();
        c.font = "600 10.5px system-ui, sans-serif";
        c.textAlign = "left";
        const lblW = Math.ceil(c.measureText(pan.title).width);
        c.fillStyle = document.body.classList.contains("theme-light")
          ? "rgba(248, 250, 252, 0.88)"
          : "rgba(8, 10, 15, 0.82)";
        c.fillRect(box.x + 5, box.y + 3, lblW + 8, 13);
        c.fillStyle = T.ink;
        c.fillText(pan.title, box.x + 9, box.y + 13);
        c.restore();

        pan._dom = dom;
        pan._box = box;

        if (pIdx === visiblePanels.length - 1) {
          drawNiceTimeTicks(c, box, tMin, tMax, T, true);
        }
      });

      const firstBox = state.plotAreas[0];
      const lastBox = state.plotAreas[state.plotAreas.length - 1];
      // Vertical ballistic "Earth" arrival marker across all visible L1 panels
      const staticEl = document.getElementById("smc-static-telemetry");
      if (staticEl && firstBox && lastBox) {
        try {
          const stMeta = JSON.parse(staticEl.textContent || "{}");
          const leadMin = Number(stMeta.lead_time_minutes);
          if (Number.isFinite(leadMin) && leadMin > 0 && indexed.length) {
            const tEarth = indexed[indexed.length - 1].x - leadMin * 60000;
            if (tEarth >= tMin && tEarth <= tMax) {
              const ex = xFn(tEarth);
              c.save();
              c.strokeStyle = "#f59e0b";
              c.lineWidth = 1.3;
              c.setLineDash([5, 4]);
              c.beginPath();
              c.moveTo(ex, firstBox.y);
              c.lineTo(ex, lastBox.y + lastBox.h);
              c.stroke();
              const eLbl = "Earth (~" + Math.round(leadMin) + "m)";
              const isRight = ex > firstBox.x + firstBox.w * 0.78;
              c.font = "700 10px ui-monospace, monospace";
              const tw = Math.ceil(c.measureText(eLbl).width);
              const tx = ex + (isRight ? -4 : 4);
              c.fillStyle = T.plotBg === "#f8fafc" ? "rgba(255, 255, 255, 0.88)" : "rgba(8, 10, 15, 0.86)";
              c.fillRect(isRight ? tx - tw - 4 : tx - 4, firstBox.y + 3, tw + 8, 14);
              c.fillStyle = "#f59e0b";
              c.textAlign = isRight ? "right" : "left";
              c.fillText(eLbl, tx, firstBox.y + 13);
              c.restore();
            }
          }
        } catch (_) {}
      }
      if (state.hoverX !== null && state.hoverX >= firstBox.x && state.hoverX <= firstBox.x + firstBox.w) {
        const hoverMs = tMin + ((state.hoverX - firstBox.x) / firstBox.w) * (tMax - tMin);
        const snap = nearestTimePoint(indexed, hoverMs);
        if (snap) {
          const sx = xFn(snap.x);
          c.save();
          c.strokeStyle = T.crosshair;
          c.lineWidth = 1;
          c.beginPath();
          c.moveTo(sx, firstBox.y);
          c.lineTo(sx, lastBox.y + lastBox.h);
          c.stroke();
          c.restore();

          const idx = snap.i;
          visiblePanels.forEach(function (pan) {
            const pBox = pan._box;
            const dom = pan._dom;
            const rawV = pan.arr ? pan.arr[idx] : null;
            const vPlot = pan.log ? (validNum(rawV) && rawV > 0 ? Math.log10(rawV) : null) : rawV;
            if (validNum(vPlot) && pBox && dom) {
              const py = pBox.y + ((dom[1] - vPlot) / (dom[1] - dom[0])) * pBox.h;
              c.fillStyle = pan.bipolar && rawV < 0 ? "#ef4444" : pan.col;
              c.beginPath();
              c.arc(sx, py, 4, 0, Math.PI * 2);
              c.fill();
            }
          });
          const rowsHtml = ['<div class="tt-time">' + escapeHtml(fmtUtc(snap.x, false)) + " (" + escapeHtml(rawData.source || "L1") + ")</div>"];
          rowsHtml.push('<div class="tt-row"><span class="tt-dot" style="background:#22d3ee"></span>Speed: <strong>' + (validNum(rawData.speed[idx]) ? rawData.speed[idx].toFixed(1) + " km/s" : "N/A") + "</strong></div>");
          rowsHtml.push('<div class="tt-row"><span class="tt-dot" style="background:#10b981"></span>Density: <strong>' + (validNum(rawData.density[idx]) ? rawData.density[idx].toFixed(2) + " cm^-3" : "N/A") + "</strong></div>");
          rowsHtml.push('<div class="tt-row"><span class="tt-dot" style="background:#a78bfa"></span>Temp: <strong>' + (validNum(rawData.temperature[idx]) ? fmtSci(rawData.temperature[idx]) + " K" : "N/A") + "</strong></div>");
          rowsHtml.push('<div class="tt-row"><span class="tt-dot" style="background:#38bdf8"></span>IMF Bz / |B|: <strong>' + (validNum(rawData.bz[idx]) ? rawData.bz[idx].toFixed(2) : "N/A") + " / " + (validNum(rawData.bt[idx]) ? rawData.bt[idx].toFixed(2) : "N/A") + " nT</strong></div>");
          rowsHtml.push('<div class="tt-row"><span class="tt-dot" style="background:#f59e0b"></span>Newell: <strong>' + (validNum(rawData.newell[idx]) ? fmtSci(rawData.newell[idx]) : "N/A") + "</strong></div>");
          positionTooltip(sx, state.hoverY || H / 2, W, H, rowsHtml.join(""));
        }
      } else {
        tooltip.hidden = true;
      }
    }

    function renderXrayChart(c, W, H, T) {
      const specs = [
        { id: "long", label: "0.1-0.8 nm (Long)", color: "#f59e0b" },
        { id: "short", label: "0.05-0.4 nm (Short)", color: "#38bdf8" },
      ];
      setLegendItems(specs);

      const times = (rawData.t || []).map(parseMs);
      let tMin = Math.min.apply(null, times.filter(Number.isFinite));
      let tMax = Math.max.apply(null, times.filter(Number.isFinite));
      if (state.zoomRange) { tMin = state.zoomRange[0]; tMax = state.zoomRange[1]; }
      if (tMax <= tMin) tMax = tMin + 3600000;
      state.xDomain = [tMin, tMax];

      const box = { x: 64, y: 16, w: W - 96, h: H - 46 };
      state.plotAreas = [box];
      c.fillStyle = T.plotBg;
      c.fillRect(box.x, box.y, box.w, box.h);

      const logMin = -9;
      const logMax = -3;
      const xFn = function (ms) { return box.x + ((ms - tMin) / (tMax - tMin)) * box.w; };
      const yFn = function (logV) { return box.y + ((logMax - logV) / (logMax - logMin)) * box.h; };

      // Flare bands A..X
      const bands = [
        [-8, -7, "rgba(16, 185, 129, 0.06)", "A"],
        [-7, -6, "rgba(16, 185, 129, 0.08)", "B"],
        [-6, -5, "rgba(245, 158, 11, 0.10)", "C"],
        [-5, -4, "rgba(249, 115, 22, 0.14)", "M"],
        [-4, -3, "rgba(239, 68, 68, 0.18)", "X"],
      ];
      bands.forEach(function (b) {
        const yTop = yFn(b[1]);
        const yBot = yFn(b[0]);
        c.fillStyle = b[2];
        c.fillRect(box.x, yTop, box.w, yBot - yTop);
        c.fillStyle = T.ink;
        c.font = "700 11px ui-monospace, monospace";
        c.textAlign = "left";
        c.fillText(b[3], box.x + box.w + 8, (yTop + yBot) / 2 + 4);
      });

      drawYAxis(c, box, logMin, logMax, T, function (e) { return "1e" + Math.round(e); }, false, [-9, -8, -7, -6, -5, -4, -3]);
      drawNiceTimeTicks(c, box, tMin, tMax, T, true);

      const indexed = [];
      for (let i = 0; i < times.length; i++) {
        if (Number.isFinite(times[i]) && times[i] >= tMin && times[i] <= tMax) indexed.push({ x: times[i], i: i });
      }
      if (!state.hidden.long) {
        drawLineSeries(c, indexed.map(function (it) {
          const v = rawData.long[it.i];
          return { x: it.x, y: validNum(v) && v > 0 ? Math.log10(v) : null };
        }), xFn, yFn, "#f59e0b", 2.0, false, null, 0);
      }
      if (!state.hidden.short) {
        drawLineSeries(c, indexed.map(function (it) {
          const v = rawData.short[it.i];
          return { x: it.x, y: validNum(v) && v > 0 ? Math.log10(v) : null };
        }), xFn, yFn, "#38bdf8", 1.3, false, null, 0);
      }

      if (state.hoverX !== null && state.hoverX >= box.x && state.hoverX <= box.x + box.w) {
        const hoverMs = tMin + ((state.hoverX - box.x) / box.w) * (tMax - tMin);
        const snap = nearestTimePoint(indexed, hoverMs);
        if (snap) {
          const sx = xFn(snap.x);
          c.strokeStyle = T.crosshair;
          c.beginPath();
          c.moveTo(sx, box.y);
          c.lineTo(sx, box.y + box.h);
          c.stroke();

          const fl = rawData.long[snap.i];
          const fs = rawData.short[snap.i];
          if (!state.hidden.long && validNum(fl) && fl > 0) {
            c.fillStyle = "#f59e0b";
            c.beginPath();
            c.arc(sx, yFn(Math.log10(fl)), 4.5, 0, Math.PI * 2);
            c.fill();
          }
          if (!state.hidden.short && validNum(fs) && fs > 0) {
            c.fillStyle = "#38bdf8";
            c.beginPath();
            c.arc(sx, yFn(Math.log10(fs)), 4, 0, Math.PI * 2);
            c.fill();
          }
          const tt =
            '<div class="tt-time">' + escapeHtml(fmtUtc(snap.x, false)) + "</div>" +
            '<div class="tt-row"><span class="tt-dot" style="background:#f59e0b"></span>Long (0.1-0.8nm): <strong>' + (validNum(fl) ? fl.toExponential(2) + " W/m^2 (" + xrayClassLabel(fl) + ")" : "N/A") + "</strong></div>" +
            '<div class="tt-row"><span class="tt-dot" style="background:#38bdf8"></span>Short (0.05-0.4nm): <strong>' + (validNum(fs) ? fs.toExponential(2) + " W/m^2" : "N/A") + "</strong></div>";
          positionTooltip(sx, state.hoverY || box.y + 30, W, H, tt);
        }
      } else {
        tooltip.hidden = true;
      }
    }

    function renderProtonChart(c, W, H, T) {
      const specs = [
        { id: "p10", label: ">=10 MeV", color: "#38bdf8" },
        { id: "p50", label: ">=50 MeV", color: "#f59e0b" },
        { id: "p100", label: ">=100 MeV", color: "#a78bfa" },
      ];
      setLegendItems(specs);
      const times = (rawData.t || []).map(parseMs);
      let tMin = Math.min.apply(null, times.filter(Number.isFinite));
      let tMax = Math.max.apply(null, times.filter(Number.isFinite));
      if (state.zoomRange) { tMin = state.zoomRange[0]; tMax = state.zoomRange[1]; }
      if (tMax <= tMin) tMax = tMin + 3600000;
      state.xDomain = [tMin, tMax];

      const box = { x: 58, y: 16, w: W - 76, h: H - 46 };
      state.plotAreas = [box];
      c.fillStyle = T.plotBg;
      c.fillRect(box.x, box.y, box.w, box.h);

      const logMin = -2;
      const logMax = 6;
      const xFn = function (ms) { return box.x + ((ms - tMin) / (tMax - tMin)) * box.w; };
      const yFn = function (lv) { return box.y + ((logMax - lv) / (logMax - logMin)) * box.h; };

      drawYAxis(c, box, logMin, logMax, T, function (e) { return "1e" + Math.round(e); }, false, [-2, 0, 1, 2, 3, 4, 5, 6]);
      drawNiceTimeTicks(c, box, tMin, tMax, T, true);

      [[1, "S1", "#eab308"], [2, "S2", "#f59e0b"], [3, "S3", "#f97316"], [4, "S4", "#ef4444"]].forEach(function (th) {
        const py = yFn(th[0]);
        c.save();
        c.strokeStyle = th[2];
        c.setLineDash([4, 4]);
        c.beginPath();
        c.moveTo(box.x, py);
        c.lineTo(box.x + box.w, py);
        c.stroke();
        c.fillStyle = th[2];
        c.font = "700 10px ui-monospace, monospace";
        c.textAlign = "right";
        c.fillText(th[1], box.x + box.w - 4, py - 3);
        c.restore();
      });

      const indexed = [];
      for (let i = 0; i < times.length; i++) {
        if (Number.isFinite(times[i]) && times[i] >= tMin && times[i] <= tMax) indexed.push({ x: times[i], i: i });
      }
      specs.forEach(function (s) {
        if (state.hidden[s.id]) return;
        const arr = rawData[s.id] || [];
        drawLineSeries(c, indexed.map(function (it) {
          const v = arr[it.i];
          return { x: it.x, y: validNum(v) && v > 0 ? Math.log10(v) : null };
        }), xFn, yFn, s.color, s.id === "p10" ? 2.0 : 1.4, false, null, 0);
      });

      if (state.hoverX !== null && state.hoverX >= box.x && state.hoverX <= box.x + box.w) {
        const hoverMs = tMin + ((state.hoverX - box.x) / box.w) * (tMax - tMin);
        const snap = nearestTimePoint(indexed, hoverMs);
        if (snap) {
          const sx = xFn(snap.x);
          c.strokeStyle = T.crosshair;
          c.beginPath();
          c.moveTo(sx, box.y);
          c.lineTo(sx, box.y + box.h);
          c.stroke();
          const lines = ['<div class="tt-time">' + escapeHtml(fmtUtc(snap.x, false)) + "</div>"];
          specs.forEach(function (s) {
            if (state.hidden[s.id]) return;
            const v = (rawData[s.id] || [])[snap.i];
            if (validNum(v) && v > 0) {
              c.fillStyle = s.color;
              c.beginPath();
              c.arc(sx, yFn(Math.log10(v)), 4, 0, Math.PI * 2);
              c.fill();
            }
            const extra = s.id === "p10" ? protonScaleLabel(v) : "";
            lines.push('<div class="tt-row"><span class="tt-dot" style="background:' + s.color + '"></span>' + s.label + ": <strong>" + (validNum(v) ? fmtSci(v) + " pfu" + extra : "N/A") + "</strong></div>");
          });
          positionTooltip(sx, state.hoverY || box.y + 30, W, H, lines.join(""));
        }
      } else {
        tooltip.hidden = true;
      }
    }

    function renderGeomagneticChart(c, W, H, T) {
      setLegendItems([
        { id: "kp_obs", label: "Observed Kp", color: "#10b981" },
        { id: "kp_fc", label: "Forecast Kp", color: "#f59e0b" },
        { id: "dst", label: "Kyoto Dst (nT)", color: "#38bdf8" },
      ]);
      const allT = [];
      (rawData.kp_obs || []).concat(rawData.kp_fc || [], rawData.dst || []).forEach(function (p) {
        const ms = parseMs(p.t);
        if (Number.isFinite(ms)) allT.push(ms);
      });
      if (!allT.length) return;
      let tMin = Math.min.apply(null, allT);
      let tMax = Math.max.apply(null, allT) + 3 * 3600000;
      if (state.zoomRange) { tMin = state.zoomRange[0]; tMax = state.zoomRange[1]; }
      if (tMax <= tMin) tMax = tMin + 3600000;
      state.xDomain = [tMin, tMax];

      const P = { l: 54, r: 16, t: 14, b: 28 };
      const gap = 12;
      const panH = (H - P.t - P.b - gap) / 2;
      const box1 = { x: P.l, y: P.t, w: W - P.l - P.r, h: panH };
      const box2 = { x: P.l, y: P.t + panH + gap, w: W - P.l - P.r, h: panH };
      state.plotAreas = [box1, box2];
      const xFn = function (ms) { return box1.x + ((ms - tMin) / (tMax - tMin)) * box1.w; };

      // Top Panel: Kp Bars
      c.fillStyle = T.plotBg;
      c.fillRect(box1.x, box1.y, box1.w, box1.h);
      const yKp = function (v) { return box1.y + ((9.2 - v) / 9.2) * box1.h; };
      drawYAxis(c, box1, 0, 9.2, T, function (v) { return String(Math.round(v)); }, false, [0, 3, 5, 7, 9]);
      const barW = Math.max(3, Math.min(24, ((3 * 3600000) / (tMax - tMin)) * box1.w * 0.85));
      if (!state.hidden.kp_obs) {
        (rawData.kp_obs || []).forEach(function (p) {
          const ms = parseMs(p.t);
          if (ms < tMin || ms > tMax) return;
          const bx = xFn(ms);
          const by = yKp(p.v);
          c.fillStyle = kpScaleColor(p.v);
          c.fillRect(bx, by, barW, yKp(0) - by);
        });
      }
      if (!state.hidden.kp_fc) {
        (rawData.kp_fc || []).forEach(function (p) {
          const ms = parseMs(p.t);
          if (ms < tMin || ms > tMax) return;
          const bx = xFn(ms);
          const by = yKp(p.v);
          c.save();
          c.globalAlpha = 0.45;
          c.fillStyle = kpScaleColor(p.v);
          c.fillRect(bx, by, barW, yKp(0) - by);
          c.strokeStyle = T.ink;
          c.strokeRect(bx, by, barW, yKp(0) - by);
          c.restore();
        });
      }
      c.save();
      c.strokeStyle = "#f59e0b";
      c.setLineDash([4, 4]);
      c.beginPath();
      c.moveTo(box1.x, yKp(5));
      c.lineTo(box1.x + box1.w, yKp(5));
      c.stroke();
      c.restore();
      c.fillStyle = T.ink;
      c.font = "600 10.5px system-ui, sans-serif";
      c.textAlign = "left";
      c.fillText("Observed & Forecast Kp [0-9]", box1.x + 8, box1.y + 13);

      // Bottom Panel: Dst Line
      c.fillStyle = T.plotBg;
      c.fillRect(box2.x, box2.y, box2.w, box2.h);
      const dstPts = (rawData.dst || []).map(function (p) { return { x: parseMs(p.t), y: p.v }; }).filter(function (p) { return Number.isFinite(p.x) && p.x >= tMin && p.x <= tMax; });
      const dstVals = dstPts.map(function (p) { return p.y; }).concat([10, -40]);
      const dDom = computeAutoY(dstVals, 0.1, false);
      const yDst = function (v) { return box2.y + ((dDom[1] - v) / (dDom[1] - dDom[0])) * box2.h; };
      drawYAxis(c, box2, dDom[0], dDom[1], T, function (v) { return Math.round(v) + ""; }, false, 3);
      drawNiceTimeTicks(c, box2, tMin, tMax, T, false);
      // Shaded Moderate (-50..-100 nT) and Intense (<-100 nT) Dst storm bands
      if (dDom[0] < -50) {
        const yModTop = yDst(Math.min(dDom[1], -50));
        const yModBot = yDst(Math.max(dDom[0], -100));
        if (yModBot > yModTop) {
          c.fillStyle = "rgba(249, 115, 22, 0.13)";
          c.fillRect(box2.x, yModTop, box2.w, yModBot - yModTop);
        }
      }
      if (dDom[0] < -100) {
        const yIntTop = yDst(Math.min(dDom[1], -100));
        const yIntBot = box2.y + box2.h;
        if (yIntBot > yIntTop) {
          c.fillStyle = "rgba(239, 68, 68, 0.16)";
          c.fillRect(box2.x, yIntTop, box2.w, yIntBot - yIntTop);
        }
      }
      [[-30, "#eab308", "weak"], [-50, "#f97316", "moderate"], [-100, "#ef4444", "intense"], [-250, "#b91c1c", "super"]].forEach(function (st) {
        if (st[0] >= dDom[0] && st[0] <= dDom[1]) {
          const py = yDst(st[0]);
          c.save();
          c.strokeStyle = st[1];
          c.setLineDash([4, 4]);
          c.globalAlpha = 0.7;
          c.beginPath();
          c.moveTo(box2.x, py);
          c.lineTo(box2.x + box2.w, py);
          c.stroke();
          c.fillStyle = st[1];
          c.font = "600 9.5px ui-monospace, monospace";
          c.textAlign = "right";
          c.fillText(st[2] + " (" + st[0] + ")", box2.x + box2.w - 6, py - 3);
          c.restore();
        }
      });
      if (!state.hidden.dst) {
        drawLineSeries(c, dstPts, xFn, yDst, "#38bdf8", 1.9, false, yDst(0), 0.15);
      }
      // Vertical "NOW" marker spanning Kp & Dst
      const nowMs = parseMs(document.body && document.body.dataset ? document.body.dataset.generated : "");
      if (Number.isFinite(nowMs) && nowMs >= tMin && nowMs <= tMax) {
        const nx = xFn(nowMs);
        c.save();
        c.strokeStyle = "#38bdf8";
        c.lineWidth = 1.2;
        c.setLineDash([4, 3]);
        c.beginPath();
        c.moveTo(nx, box1.y);
        c.lineTo(nx, box2.y + box2.h);
        c.stroke();
        c.fillStyle = "#38bdf8";
        c.font = "700 9.5px ui-monospace, monospace";
        c.textAlign = "left";
        c.fillText("NOW", nx + 4, box1.y + 12);
        c.restore();
      }
      c.fillStyle = T.ink;
      c.font = "600 10.5px system-ui, sans-serif";
      c.textAlign = "left";
      c.fillText("Kyoto Dst [nT]", box2.x + 8, box2.y + 13);

      if (state.hoverX !== null && state.hoverX >= box1.x && state.hoverX <= box1.x + box1.w) {
        const hoverMs = tMin + ((state.hoverX - box1.x) / box1.w) * (tMax - tMin);
        c.strokeStyle = T.crosshair;
        c.beginPath();
        c.moveTo(state.hoverX, box1.y);
        c.lineTo(state.hoverX, box2.y + box2.h);
        c.stroke();

        const kpAll = (rawData.kp_obs || []).map(function (p) { return { x: parseMs(p.t), y: p.v, k: "Observed Kp" }; })
          .concat((rawData.kp_fc || []).map(function (p) { return { x: parseMs(p.t), y: p.v, k: "Forecast Kp" }; }))
          .sort(function (a, b) { return a.x - b.x; });
        const kpHit = nearestTimePoint(kpAll, hoverMs);
        const dstHit = nearestTimePoint(dstPts, hoverMs);
        const lines = ['<div class="tt-time">' + escapeHtml(fmtUtc(hoverMs, false)) + "</div>"];
        if (kpHit && Math.abs(kpHit.x - hoverMs) < 6 * 3600000) {
          c.strokeStyle = "#f8fafc";
          c.lineWidth = 1.5;
          c.strokeRect(xFn(kpHit.x), yKp(kpHit.y), barW, yKp(0) - yKp(kpHit.y));
          lines.push('<div class="tt-row">' + kpHit.k + ': <strong>' + kpHit.y.toFixed(2) + "</strong></div>");
        }
        if (dstHit && Math.abs(dstHit.x - hoverMs) < 6 * 3600000) {
          c.fillStyle = "#38bdf8";
          c.beginPath();
          c.arc(xFn(dstHit.x), yDst(dstHit.y), 4.5, 0, Math.PI * 2);
          c.fill();
          lines.push('<div class="tt-row">Kyoto Dst: <strong>' + dstHit.y.toFixed(1) + " nT</strong></div>");
        }
        positionTooltip(state.hoverX, state.hoverY || H / 2, W, H, lines.join(""));
      } else {
        tooltip.hidden = true;
      }
    }

    function renderAuroralChart(c, W, H, T) {
      setLegendItems([
        { id: "obs", label: "Observed Boundary", color: "#10b981" },
        { id: "fc", label: "Forecast Boundary", color: "#38bdf8" },
      ]);
      const all = (rawData.obs || []).concat(rawData.fc || []);
      const allT = all.map(function (p) { return parseMs(p.t); }).filter(Number.isFinite);
      if (!allT.length) return;
      let tMin = Math.min.apply(null, allT);
      let tMax = Math.max.apply(null, allT);
      if (state.zoomRange) { tMin = state.zoomRange[0]; tMax = state.zoomRange[1]; }
      if (tMax <= tMin) tMax = tMin + 3600000;
      state.xDomain = [tMin, tMax];

      const box = { x: 54, y: 16, w: W - 70, h: H - 46 };
      state.plotAreas = [box];
      const xFn = function (ms) { return box.x + ((ms - tMin) / (tMax - tMin)) * box.w; };
      // Inverted axis: 70 deg top -> 40 deg bottom
      const yFn = function (lat) { return box.y + ((70 - lat) / 30) * box.h; };
      c.fillStyle = T.plotBg;
      c.fillRect(box.x, box.y, box.w, box.h);
      c.font = "11px ui-monospace, SFMono-Regular, Menlo, monospace";
      [70, 62, 55, 48, 40].forEach(function (lat) {
        const py = yFn(lat);
        c.strokeStyle = T.grid;
        c.beginPath();
        c.moveTo(box.x, py);
        c.lineTo(box.x + box.w, py);
        c.stroke();
        c.fillStyle = T.muted;
        c.textAlign = "right";
        c.fillText(lat + "°N", box.x - 6, py + 4);
      });
      drawNiceTimeTicks(c, box, tMin, tMax, T, false);

      const obsPts = (rawData.obs || []).map(function (p) { return { x: parseMs(p.t), y: p.lat, kp: p.kp, kind: "Observed" }; }).filter(function (p) { return p.x >= tMin && p.x <= tMax; });
      const fcPts = (rawData.fc || []).map(function (p) { return { x: parseMs(p.t), y: p.lat, kp: p.kp, kind: "Forecast" }; }).filter(function (p) { return p.x >= tMin && p.x <= tMax; });
      if (!state.hidden.obs) drawLineSeries(c, obsPts, xFn, yFn, "#10b981", 2.0, false, null, 0);
      if (!state.hidden.fc) drawLineSeries(c, fcPts, xFn, yFn, "#38bdf8", 1.8, true, null, 0);

      if (state.hoverX !== null && state.hoverX >= box.x && state.hoverX <= box.x + box.w) {
        const hoverMs = tMin + ((state.hoverX - box.x) / box.w) * (tMax - tMin);
        const combined = obsPts.concat(fcPts).sort(function (a, b) { return a.x - b.x; });
        const snap = nearestTimePoint(combined, hoverMs);
        if (snap) {
          const sx = xFn(snap.x);
          const sy = yFn(snap.y);
          c.strokeStyle = T.crosshair;
          c.beginPath();
          c.moveTo(sx, box.y);
          c.lineTo(sx, box.y + box.h);
          c.stroke();
          c.fillStyle = snap.kind === "Forecast" ? "#38bdf8" : "#10b981";
          c.beginPath();
          c.arc(sx, sy, 4.5, 0, Math.PI * 2);
          c.fill();
          positionTooltip(sx, sy, W, H,
            '<div class="tt-time">' + escapeHtml(fmtUtc(snap.x, false)) + " (" + snap.kind + ")</div>" +
            '<div class="tt-row">Equatorward Boundary: <strong>' + snap.y.toFixed(1) + "° geomag</strong></div>" +
            '<div class="tt-row">Kp: <strong>' + snap.kp.toFixed(1) + "</strong></div>"
          );
        }
      } else {
        tooltip.hidden = true;
      }
    }

    function renderF107Chart(c, W, H, T) {
      setLegendItems([
        { id: "flux", label: "F10.7 Flux (sfu)", color: "#10b981" },
        { id: "smooth", label: "13-Month Smooth", color: "#38bdf8" },
      ]);
      const items = rawData.items || [];
      const pts = items.map(function (it) { return { x: parseMs(it.t), y: it.flux, sm: it.smoothed_13m }; }).filter(function (p) { return Number.isFinite(p.x); });
      if (!pts.length) return;
      let tMin = Math.min.apply(null, pts.map(function (p) { return p.x; }));
      let tMax = Math.max.apply(null, pts.map(function (p) { return p.x; }));
      if (state.zoomRange) { tMin = state.zoomRange[0]; tMax = state.zoomRange[1]; }
      if (tMax <= tMin) tMax = tMin + 86400000;
      state.xDomain = [tMin, tMax];

      const vis = pts.filter(function (p) { return p.x >= tMin && p.x <= tMax; });
      const vals = vis.map(function (p) { return p.y; }).concat(vis.map(function (p) { return p.sm; }).filter(validNum));
      const dom = computeAutoY(vals, 0.12, true);
      const box = { x: 54, y: 16, w: W - 70, h: H - 46 };
      state.plotAreas = [box];
      c.fillStyle = T.plotBg;
      c.fillRect(box.x, box.y, box.w, box.h);
      const xFn = function (ms) { return box.x + ((ms - tMin) / (tMax - tMin)) * box.w; };
      const yFn = function (v) { return box.y + ((dom[1] - v) / (dom[1] - dom[0])) * box.h; };
      drawYAxis(c, box, dom[0], dom[1], T, function (v) { return Math.round(v) + ""; }, false, 4);
      drawNiceTimeTicks(c, box, tMin, tMax, T, false);

      if (!state.hidden.flux) drawLineSeries(c, vis, xFn, yFn, "#10b981", 1.5, false, yFn(dom[0]), 0.1);
      if (!state.hidden.smooth) {
        drawLineSeries(c, vis.filter(function (p) { return validNum(p.sm); }).map(function (p) { return { x: p.x, y: p.sm }; }), xFn, yFn, "#38bdf8", 2.2, false, null, 0);
      }
      if (state.hoverX !== null && state.hoverX >= box.x && state.hoverX <= box.x + box.w) {
        const hoverMs = tMin + ((state.hoverX - box.x) / box.w) * (tMax - tMin);
        const snap = nearestTimePoint(vis, hoverMs);
        if (snap) {
          const sx = xFn(snap.x);
          const sy = yFn(snap.y);
          c.strokeStyle = T.crosshair;
          c.beginPath();
          c.moveTo(sx, box.y);
          c.lineTo(sx, box.y + box.h);
          c.stroke();
          c.fillStyle = "#10b981";
          c.beginPath();
          c.arc(sx, sy, 4.5, 0, Math.PI * 2);
          c.fill();
          let htmlStr = '<div class="tt-time">' + escapeHtml(new Date(snap.x).toISOString().slice(0, 10)) + "</div>";
          htmlStr += '<div class="tt-row">F10.7 Flux: <strong>' + snap.y.toFixed(1) + " sfu</strong></div>";
          if (validNum(snap.sm)) htmlStr += '<div class="tt-row">13m Smooth: <strong>' + snap.sm.toFixed(1) + " sfu</strong></div>";
          positionTooltip(sx, sy, W, H, htmlStr);
        }
      } else {
        tooltip.hidden = true;
      }
    }

    function renderActiveRegionsChart(c, W, H, T) {
      const items = rawData.items || [];
      if (!items.length) return;
      const box = { x: 52, y: 16, w: W - 68, h: H - 56 };
      state.plotAreas = [box];
      c.fillStyle = T.plotBg;
      c.fillRect(box.x, box.y, box.w, box.h);

      if (rawData.has_probs) {
        setLegendItems([
          { id: "c", label: "C-class 24h %", color: "#eab308" },
          { id: "m", label: "M-class 24h %", color: "#f97316" },
          { id: "x", label: "X-class 24h %", color: "#ef4444" },
        ]);
        drawYAxis(c, box, 0, 105, T, function (v) { return Math.round(v) + "%"; }, false, [0, 25, 50, 75, 100]);
        const slotW = box.w / items.length;
        const barW = Math.max(4, Math.min(18, slotW * 0.24));
        const yFn = function (v) { return box.y + ((105 - v) / 105) * box.h; };
        items.forEach(function (it, idx) {
          const cx = box.x + (idx + 0.5) * slotW;
          const bars = [
            { k: "c", val: it.c || 0, col: "#eab308", dx: -barW },
            { k: "m", val: it.m || 0, col: "#f97316", dx: 0 },
            { k: "x", val: it.x || 0, col: "#ef4444", dx: barW },
          ].filter(function (b) { return !state.hidden[b.k]; });
          bars.forEach(function (b) {
            const by = yFn(b.val);
            c.fillStyle = b.col;
            c.fillRect(cx + b.dx - barW / 2, by, barW - 1, yFn(0) - by);
          });
          c.fillStyle = T.muted;
          c.font = "10.5px ui-monospace, monospace";
          c.textAlign = "center";
          c.fillText("AR " + it.region, cx, box.y + box.h + 15);
          state.hitTargets.push({ x0: box.x + idx * slotW, x1: box.x + (idx + 1) * slotW, y0: box.y, y1: box.y + box.h, item: it, cx: cx });
        });
      } else {
        setLegendItems([{ id: "area", label: "Sunspot Area (msh)", color: "#22d3ee" }]);
        const maxA = Math.max.apply(null, items.map(function (i) { return i.area || 0; }).concat([100])) * 1.15;
        drawYAxis(c, box, 0, maxA, T, function (v) { return Math.round(v) + ""; }, false, 4);
        const slotW = box.w / items.length;
        const barW = Math.max(8, Math.min(34, slotW * 0.6));
        const yFn = function (v) { return box.y + ((maxA - v) / maxA) * box.h; };
        items.forEach(function (it, idx) {
          const cx = box.x + (idx + 0.5) * slotW;
          const by = yFn(it.area || 0);
          c.fillStyle = "#22d3ee";
          c.fillRect(cx - barW / 2, by, barW, yFn(0) - by);
          c.fillStyle = T.muted;
          c.font = "10.5px ui-monospace, monospace";
          c.textAlign = "center";
          c.fillText("AR " + it.region, cx, box.y + box.h + 15);
          state.hitTargets.push({ x0: box.x + idx * slotW, x1: box.x + (idx + 1) * slotW, y0: box.y, y1: box.y + box.h, item: it, cx: cx });
        });
      }

      if (state.hoverX !== null && state.hoverY !== null) {
        const hit = state.hitTargets.find(function (t) { return state.hoverX >= t.x0 && state.hoverX <= t.x1 && state.hoverY >= t.y0 && state.hoverY <= t.y1; });
        if (hit) {
          c.strokeStyle = T.crosshair;
          c.strokeRect(hit.x0 + 2, hit.y0 + 2, hit.x1 - hit.x0 - 4, hit.y1 - hit.y0 - 4);
          const it = hit.item;
          positionTooltip(hit.cx, state.hoverY, W, H,
            '<div class="tt-time">NOAA AR ' + escapeHtml(it.region) + " (" + escapeHtml(it.location || "N/A") + ")</div>" +
            '<div class="tt-row">Class: <strong>' + escapeHtml(it.mag_class || "N/A") + '</strong> | Area: <strong>' + (it.area != null ? it.area + " msh" : "N/A") + "</strong></div>" +
            '<div class="tt-row">24h C / M / X: <strong>' + (it.c ?? "N/A") + "% / " + (it.m ?? "N/A") + "% / " + (it.x ?? "N/A") + "%</strong></div>"
          );
          return;
        }
      }
      tooltip.hidden = true;
    }

    function renderCmesScatter(c, W, H, T) {
      setLegendItems([
        { id: "earth", label: "Earth-Directed CME", color: "#f97316" },
        { id: "other", label: "Off-Axis CME", color: "#94a3b8" },
      ]);
      const items = rawData.items || [];
      const pts = items.map(function (it) { return { x: parseMs(it.t), y: it.speed, it: it }; }).filter(function (p) { return Number.isFinite(p.x); });
      if (!pts.length) return;
      let tMin = Math.min.apply(null, pts.map(function (p) { return p.x; })) - 3600000;
      let tMax = Math.max.apply(null, pts.map(function (p) { return p.x; })) + 3600000;
      if (state.zoomRange) { tMin = state.zoomRange[0]; tMax = state.zoomRange[1]; }
      state.xDomain = [tMin, tMax];
      const vis = pts.filter(function (p) { return p.x >= tMin && p.x <= tMax; });
      const dom = computeAutoY(vis.map(function (p) { return p.y; }).concat([850]), 0.15, true);

      const box = { x: 58, y: 16, w: W - 74, h: H - 46 };
      state.plotAreas = [box];
      c.fillStyle = T.plotBg;
      c.fillRect(box.x, box.y, box.w, box.h);
      const xFn = function (ms) { return box.x + ((ms - tMin) / (tMax - tMin)) * box.w; };
      const yFn = function (v) { return box.y + ((dom[1] - v) / (dom[1] - dom[0])) * box.h; };
      drawYAxis(c, box, dom[0], dom[1], T, function (v) { return Math.round(v) + ""; }, false, 4);
      drawNiceTimeTicks(c, box, tMin, tMax, T, false);

      if (750 >= dom[0] && 750 <= dom[1]) {
        c.save();
        c.strokeStyle = "#f59e0b";
        c.setLineDash([4, 4]);
        c.beginPath();
        c.moveTo(box.x, yFn(750));
        c.lineTo(box.x + box.w, yFn(750));
        c.stroke();
        c.restore();
      }

      vis.forEach(function (p) {
        const isEarth = p.it.earth_directed;
        if ((isEarth && state.hidden.earth) || (!isEarth && state.hidden.other)) return;
        const px = xFn(p.x);
        const py = yFn(p.y);
        const r = Math.max(5, Math.min(13, (p.it.half_angle || 22) * 0.22));
        c.beginPath();
        c.arc(px, py, r, 0, Math.PI * 2);
        if (isEarth) {
          c.fillStyle = "rgba(249, 115, 22, 0.72)";
          c.fill();
          c.strokeStyle = "#fdba74";
          c.lineWidth = 1.5;
          c.stroke();
        } else {
          c.strokeStyle = "#94a3b8";
          c.lineWidth = 1.5;
          c.stroke();
        }
        state.hitTargets.push({ px: px, py: py, r: r + 6, p: p });
      });

      if (state.hoverX !== null && state.hoverY !== null) {
        let best = null;
        let bestD = 9999;
        state.hitTargets.forEach(function (t) {
          const d = Math.hypot(t.px - state.hoverX, t.py - state.hoverY);
          if (d <= t.r + 12 && d < bestD) { best = t; bestD = d; }
        });
        if (best) {
          c.strokeStyle = T.accent;
          c.lineWidth = 2;
          c.beginPath();
          c.arc(best.px, best.py, best.r, 0, Math.PI * 2);
          c.stroke();
          const it = best.p.it;
          positionTooltip(best.px, best.py, W, H,
            '<div class="tt-time">' + escapeHtml(fmtUtc(best.p.x, false)) + " (" + (it.earth_directed ? "Earth-Directed" : "Off-Axis") + ")</div>" +
            '<div class="tt-row">POS Speed: <strong>' + it.speed + ' km/s</strong> | Half-angle: <strong>' + it.half_angle + "°</strong></div>" +
            (it.eta ? '<div class="tt-row">Est. Arrival: <strong>' + escapeHtml(it.eta.slice(0, 16)) + " UTC</strong></div>" : "")
          );
          return;
        }
      }
      tooltip.hidden = true;
    }

    function renderCmeArrivalWindows(c, W, H, T) {
      const items = rawData.items || [];
      if (!items.length) return;
      const box = { x: 112, y: 18, w: W - 128, h: H - 48 };
      state.plotAreas = [box];
      const allT = [];
      items.forEach(function (it) {
        [it.lower_utc, it.upper_utc, it.eta_utc].forEach(function (ts) {
          const ms = parseMs(ts);
          if (Number.isFinite(ms)) allT.push(ms);
        });
      });
      let tMin = Math.min.apply(null, allT) - 3600000;
      let tMax = Math.max.apply(null, allT) + 3600000;
      if (state.zoomRange) { tMin = state.zoomRange[0]; tMax = state.zoomRange[1]; }
      state.xDomain = [tMin, tMax];
      c.fillStyle = T.plotBg;
      c.fillRect(box.x, box.y, box.w, box.h);
      drawNiceTimeTicks(c, box, tMin, tMax, T, false);

      const xFn = function (ms) { return box.x + ((ms - tMin) / (tMax - tMin)) * box.w; };
      const rowH = box.h / items.length;
      items.forEach(function (it, idx) {
        const cy = box.y + (idx + 0.5) * rowH;
        const x0 = xFn(parseMs(it.lower_utc));
        const x1 = xFn(parseMs(it.upper_utc));
        const xe = xFn(parseMs(it.eta_utc));
        c.fillStyle = "rgba(249, 115, 22, 0.35)";
        c.strokeStyle = "#f97316";
        c.fillRect(Math.max(box.x, x0), cy - 9, Math.max(4, Math.min(box.x + box.w, x1) - Math.max(box.x, x0)), 18);
        c.strokeRect(Math.max(box.x, x0), cy - 9, Math.max(4, Math.min(box.x + box.w, x1) - Math.max(box.x, x0)), 18);
        c.fillStyle = "#f59e0b";
        c.beginPath();
        c.arc(xe, cy, 5, 0, Math.PI * 2);
        c.fill();
        c.fillStyle = T.muted;
        c.font = "10.5px ui-monospace, monospace";
        c.textAlign = "right";
        c.fillText("CME " + it.idx + " (" + Math.round(it.speed_kms) + " km/s)", box.x - 8, cy + 4);
        state.hitTargets.push({ y0: box.y + idx * rowH, y1: box.y + (idx + 1) * rowH, cy: cy, xe: xe, it: it });
      });

      if (state.hoverY !== null && state.hoverX !== null && state.hoverX >= box.x) {
        const hit = state.hitTargets.find(function (t) { return state.hoverY >= t.y0 && state.hoverY <= t.y1; });
        if (hit) {
          const it = hit.it;
          const geomSpeed = it.geometry_speed_estimate_kms != null ? it.geometry_speed_estimate_kms : it.v3d_kms;
          positionTooltip(hit.xe, hit.cy, W, H,
            '<div class="tt-time">Earth-Directed CME #' + it.idx + "</div>" +
            '<div class="tt-row">POS Speed: <strong>' + it.speed_kms + " km/s</strong>" + (geomSpeed ? " (Geometry-based speed estimate: " + geomSpeed + " km/s)" : "") + "</div>" +
            '<div class="tt-row">Peak ETA: <strong>' + escapeHtml(String(it.eta_utc || "").slice(0, 16)) + " UTC</strong> (±" + it.uncertainty_hours + "h)</div>"
          );
          return;
        }
      }
      tooltip.hidden = true;
    }

    function renderCmeTransitScatter(c, W, H, T) {
      const pts = rawData.points || [];
      if (!pts.length) return;
      const legItems = [{ id: "cmes", label: "Modeled Earth CMEs", color: "#38bdf8" }];
      if (rawData.fit && validNum(rawData.fit.r2)) {
        legItems.push({ id: "fit", label: "Linear fit (R2=" + rawData.fit.r2 + ")", color: "#f59e0b" });
      }
      setLegendItems(legItems);
      const box = { x: 54, y: 16, w: W - 70, h: H - 52 };
      state.plotAreas = [box];
      c.fillStyle = T.plotBg;
      c.fillRect(box.x, box.y, box.w, box.h);
      const xDom = computeAutoY(pts.map(function (p) { return p.speed_kms; }), 0.15, true);
      const yDom = computeAutoY(pts.map(function (p) { return p.transit_hours; }), 0.15, true);
      const xFn = function (v) { return box.x + ((v - xDom[0]) / (xDom[1] - xDom[0])) * box.w; };
      const yFn = function (v) { return box.y + ((yDom[1] - v) / (yDom[1] - yDom[0])) * box.h; };
      drawYAxis(c, box, yDom[0], yDom[1], T, function (v) { return Math.round(v) + "h"; }, false, 4);

      // X-axis speed ticks (km/s)
      c.fillStyle = T.muted;
      c.font = "11px ui-monospace, SFMono-Regular, Menlo, monospace";
      for (let i = 0; i <= 4; i++) {
        const sv = xDom[0] + ((xDom[1] - xDom[0]) * i) / 4;
        const px = xFn(sv);
        c.strokeStyle = T.grid;
        c.beginPath();
        c.moveTo(px, box.y);
        c.lineTo(px, box.y + box.h);
        c.stroke();
        c.textAlign = i === 0 ? "left" : i === 4 ? "right" : "center";
        c.fillText(Math.round(sv) + " km/s", px, box.y + box.h + 15);
      }

      if (rawData.fit && !state.hidden.fit) {
        const f = rawData.fit;
        c.save();
        c.strokeStyle = "#f59e0b";
        c.setLineDash([5, 4]);
        c.lineWidth = 1.6;
        c.beginPath();
        c.moveTo(xFn(f.x0), yFn(f.slope * f.x0 + f.intercept));
        c.lineTo(xFn(f.x1), yFn(f.slope * f.x1 + f.intercept));
        c.stroke();
        c.restore();
      }

      if (!state.hidden.cmes) {
        pts.forEach(function (p) {
          const px = xFn(p.speed_kms);
          const py = yFn(p.transit_hours);
          c.fillStyle = "#38bdf8";
          c.beginPath();
          c.arc(px, py, 6, 0, Math.PI * 2);
          c.fill();
          state.hitTargets.push({ px: px, py: py, r: 14, p: p });
        });
      }

      if (state.hoverX !== null && state.hoverY !== null) {
        let best = null;
        let bestD = 9999;
        state.hitTargets.forEach(function (t) {
          const d = Math.hypot(t.px - state.hoverX, t.py - state.hoverY);
          if (d <= t.r + 10 && d < bestD) { best = t; bestD = d; }
        });
        if (best) {
          positionTooltip(best.px, best.py, W, H,
            '<div class="tt-time">CME #' + best.p.idx + "</div>" +
            '<div class="tt-row">Speed: <strong>' + best.p.speed_kms + " km/s</strong></div>" +
            '<div class="tt-row">Modeled Transit: <strong>' + best.p.transit_hours + " hours</strong></div>"
          );
          return;
        }
      }
      tooltip.hidden = true;
    }

    function renderOverviewChart(c, W, H, T) {
      const boxL = { x: 42, y: 26, w: Math.max(120, (W - 110) * 0.42), h: H - 56 };
      const boxR = { x: boxL.x + boxL.w + 90, y: 26, w: Math.max(140, W - (boxL.x + boxL.w + 116)), h: H - 56 };
      state.plotAreas = [boxL, boxR];

      // Left: 72h flare counts A..X
      c.fillStyle = T.plotBg;
      c.fillRect(boxL.x, boxL.y, boxL.w, boxL.h);
      c.fillStyle = T.ink;
      c.font = "600 11px system-ui, sans-serif";
      c.textAlign = "left";
      c.fillText("72h Flare Tally by Class", boxL.x, boxL.y - 8);
      const classes = [
        { k: "A", col: "#10b981" },
        { k: "B", col: "#22d3ee" },
        { k: "C", col: "#eab308" },
        { k: "M", col: "#f97316" },
        { k: "X", col: "#ef4444" },
      ];
      const counts = rawData.flare_counts || {};
      const maxC = Math.max.apply(null, classes.map(function (cl) { return counts[cl.k] || 0; }).concat([1])) * 1.25;
      const yL = function (v) { return boxL.y + ((maxC - v) / maxC) * boxL.h; };
      drawYAxis(c, boxL, 0, maxC, T, function (v) { return String(Math.round(v)); }, false, 3);
      const swL = boxL.w / classes.length;
      classes.forEach(function (cl, i) {
        const val = counts[cl.k] || 0;
        const bx = boxL.x + i * swL + swL * 0.2;
        const bw = swL * 0.6;
        const by = yL(val);
        c.fillStyle = cl.col;
        c.fillRect(bx, by, bw, yL(0) - by);
        c.fillStyle = T.ink;
        c.textAlign = "center";
        c.fillText(String(val), bx + bw / 2, by - 4);
        c.fillStyle = T.muted;
        c.fillText(cl.k, bx + bw / 2, boxL.y + boxL.h + 15);
        state.hitTargets.push({ x0: bx, x1: bx + bw, y0: boxL.y, y1: boxL.y + boxL.h, kind: "flare", k: cl.k, v: val, cx: bx + bw / 2, cy: by });
      });

      // Right: Weighted risk component bars
      c.fillStyle = T.plotBg;
      c.fillRect(boxR.x, boxR.y, boxR.w, boxR.h);
      c.fillStyle = T.ink;
      c.textAlign = "left";
      c.fillText("Component Risk Breakdown [0-100]", boxR.x, boxR.y - 8);
      const comps = rawData.components || [];
      const rowH = boxR.h / Math.max(1, comps.length);
      comps.forEach(function (comp, i) {
        const cy = boxR.y + (i + 0.5) * rowH;
        const bh = Math.min(24, rowH * 0.56);
        const val = validNum(comp.score) ? comp.score : 0;
        const bw = (val / 100) * boxR.w;
        c.fillStyle = val >= 60 ? "#ef4444" : val >= 40 ? "#f97316" : val >= 20 ? "#f59e0b" : "#10b981";
        c.fillRect(boxR.x, cy - bh / 2, bw, bh);
        c.fillStyle = T.muted;
        c.font = "10.5px ui-monospace, monospace";
        c.textAlign = "right";
        c.fillText(comp.name + " x" + comp.weight, boxR.x - 6, cy + 4);
        c.fillStyle = T.ink;
        c.textAlign = "left";
        c.fillText(validNum(comp.score) ? comp.score.toFixed(1) : "N/A", boxR.x + bw + 5, cy + 4);
        state.hitTargets.push({ x0: boxR.x, x1: boxR.x + boxR.w, y0: boxR.y + i * rowH, y1: boxR.y + (i + 1) * rowH, kind: "comp", comp: comp, cx: boxR.x + bw, cy: cy });
      });

      if (state.hoverX !== null && state.hoverY !== null) {
        const hit = state.hitTargets.find(function (t) { return state.hoverX >= t.x0 && state.hoverX <= t.x1 && state.hoverY >= t.y0 && state.hoverY <= t.y1; });
        if (hit) {
          const htmlStr = hit.kind === "flare"
            ? '<div class="tt-time">72h ' + hit.k + '-Class Flares</div><div class="tt-row">Count: <strong>' + hit.v + "</strong></div>"
            : '<div class="tt-time">' + escapeHtml(hit.comp.name) + " Component</div>" +
              '<div class="tt-row">Score: <strong>' + (validNum(hit.comp.score) ? hit.comp.score.toFixed(1) + " / 100" : "UNAVAILABLE") + "</strong> (weight " + hit.comp.weight + ")</div>";
          positionTooltip(state.hoverX, hit.cy, W, H, htmlStr);
          return;
        }
      }
      tooltip.hidden = true;
    }

    // Pointer interactivity (hover + drag zoom + double click reset)
    canvas.addEventListener("mousemove", function (ev) {
      const rect = canvas.getBoundingClientRect();
      state.hoverX = ev.clientX - rect.left;
      state.hoverY = ev.clientY - rect.top;
      if (state.dragStartX !== null) state.dragCurrX = state.hoverX;
      draw();
    });
    canvas.addEventListener("touchmove", function (ev) {
      if (!ev.touches || !ev.touches.length) return;
      const rect = canvas.getBoundingClientRect();
      state.hoverX = ev.touches[0].clientX - rect.left;
      state.hoverY = ev.touches[0].clientY - rect.top;
      draw();
    }, { passive: true });
    canvas.addEventListener("mouseleave", function () {
      state.hoverX = null;
      state.hoverY = null;
      state.dragStartX = null;
      state.dragCurrX = null;
      tooltip.hidden = true;
      draw();
    });
    canvas.addEventListener("mousedown", function (ev) {
      if (!state.xDomain || !state.plotAreas.length) return;
      const rect = canvas.getBoundingClientRect();
      state.dragStartX = ev.clientX - rect.left;
      state.dragCurrX = state.dragStartX;
    });
    window.addEventListener("mouseup", function () {
      if (state.dragStartX === null || state.dragCurrX === null || !state.xDomain || !state.plotAreas.length) {
        state.dragStartX = null;
        state.dragCurrX = null;
        return;
      }
      const box = state.plotAreas[0];
      const dx = Math.abs(state.dragCurrX - state.dragStartX);
      if (dx > 18) {
        const lo = Math.max(box.x, Math.min(state.dragStartX, state.dragCurrX));
        const hi = Math.min(box.x + box.w, Math.max(state.dragStartX, state.dragCurrX));
        const [dMin, dMax] = state.xDomain;
        const z0 = dMin + ((lo - box.x) / box.w) * (dMax - dMin);
        const z1 = dMin + ((hi - box.x) / box.w) * (dMax - dMin);
        if (z1 > z0) state.zoomRange = [z0, z1];
      }
      state.dragStartX = null;
      state.dragCurrX = null;
      draw();
    });
    canvas.addEventListener("dblclick", function () {
      state.zoomRange = null;
      draw();
    });

    container.__smcResetZoom = function () {
      state.zoomRange = null;
      draw();
    };
    container.__smcRedraw = draw;

    if (typeof ResizeObserver !== "undefined") {
      new ResizeObserver(function () { draw(); }).observe(container);
    }
    window.addEventListener("resize", draw);
    window.addEventListener("smc-theme-changed", draw);
    window.addEventListener("smc-layout-changed", draw);

    draw();
    return true;
  }

  // Mount every figure card's interactive chart + view switcher + CSV export
  document.querySelectorAll(".interactive-chart-stage[data-interactive-chart]").forEach(function (stage) {
    const key = stage.dataset.interactiveChart || "";
    const card = stage.closest(".plate-card");
    const pngWrap = card ? card.querySelector(".static-png-wrap") : null;
    const ok = mountInteractiveChart(stage, key, CHART_DATA[key], false);
    if (!ok) {
      stage.hidden = true;
      if (pngWrap) pngWrap.hidden = false;
      if (card) {
        card.querySelectorAll(".chart-view-btn[data-view='interactive'], .chart-reset-zoom").forEach(function (b) {
          b.hidden = true;
        });
      }
      return;
    }

    if (card) {
      card.querySelectorAll(".chart-view-btn").forEach(function (btn) {
        btn.addEventListener("click", function () {
          const view = btn.dataset.view || "interactive";
          card.querySelectorAll(".chart-view-btn").forEach(function (b) {
            b.classList.toggle("active", b === btn);
          });
          const modeBadge = card.querySelector(".plate-badge, .mode-badge");
          if (view === "static") {
            stage.hidden = true;
            if (pngWrap) pngWrap.hidden = false;
            if (modeBadge && /interactive/i.test(modeBadge.textContent || "")) modeBadge.textContent = "STATIC PNG";
          } else {
            if (pngWrap) pngWrap.hidden = true;
            stage.hidden = false;
            if (modeBadge && /static/i.test(modeBadge.textContent || "")) modeBadge.textContent = "INTERACTIVE";
            if (typeof stage.__smcRedraw === "function") stage.__smcRedraw();
          }
        });
      });
      const resetBtn = card.querySelector(".chart-reset-zoom");
      if (resetBtn) {
        resetBtn.addEventListener("click", function () {
          if (typeof stage.__smcResetZoom === "function") stage.__smcResetZoom();
        });
      }
      const csvBtn = card.querySelector(".chart-export-csv");
      if (csvBtn) {
        csvBtn.addEventListener("click", function () {
          exportCsvForChart(key, CHART_DATA[key], card.dataset.title || key);
        });
      }
    }
  });

  // Mount compact Live Risk Sparkline inside Live Risk Monitor
  const sparkHost = document.getElementById("live-risk-sparkline");
  if (sparkHost) {
    const trendData = CHART_DATA.risk_trend && chartHasData("risk_trend", CHART_DATA.risk_trend)
      ? CHART_DATA.risk_trend
      : CHART_DATA.risk_timeline;
    mountInteractiveChart(sparkHost, "live_risk_sparkline", trendData, true);
  }
})();
