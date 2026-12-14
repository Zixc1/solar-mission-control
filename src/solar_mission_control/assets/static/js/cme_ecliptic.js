/* Top-View Heliocentric Ecliptic + Side-View Meridional + Shue Magnetosphere + Time-Distance CME Animator.
 * HUXt reduced-physics upwind solar wind & ConeCME formulation: Barnard & Owens (2022), Front. Phys. 10:1005621 (Univ. of Reading, MIT).
 * Solar-MACH Parker-spiral magnetic connectivity: Gieseler et al. (2023), Front. Astron. Space Sci. 9:1058810 (BSD-3-Clause) & PyHC.
 * Ensemble & rounded GCS/cone front visualization inspired by CME-Forge (Talwinder Singh, MIT) & NOAA PyCAT.
 * Multi-view Ecliptic / Magnetosphere / Time-Distance UX inspired by CME Tracker (cmetracker.ai). */
(function () {
  "use strict";
  if (typeof document === "undefined" || typeof window === "undefined") return;

  const canvas = document.getElementById("cme-ecliptic-canvas");
  const eclipticNode = document.getElementById("smc-cme-ecliptic");
  const dataNode = document.getElementById("smc-chart-data");
  if (!canvas || (!eclipticNode && !dataNode)) return;

  let payload = {};
  try {
    if (eclipticNode) {
      payload = JSON.parse(eclipticNode.textContent || "{}") || {};
    } else if (dataNode) {
      const parsed = JSON.parse(dataNode.textContent || "{}");
      payload = (parsed && parsed.cme_ecliptic) ? parsed.cme_ecliptic : {};
    }
  } catch (_) {
    payload = {};
  }

  const playBtn = document.getElementById("ecliptic-play-btn");
  const nowBtn = document.getElementById("ecliptic-now-btn");
  const etaBtn = document.getElementById("ecliptic-eta-btn");
  const slider = document.getElementById("ecliptic-slider");
  const speedBtn = document.getElementById("ecliptic-speed-btn");
  const ensBtn = document.getElementById("ecliptic-ensemble-btn");
  const coneBtn = document.getElementById("ecliptic-cone-btn");
  const spiralsBtn = document.getElementById("ecliptic-spirals-btn");
  const soloBtn = document.getElementById("ecliptic-solo-btn");
  const modeBtns = Array.from(document.querySelectorAll("[data-ecliptic-mode]"));
  const timeReadout = document.getElementById("ecliptic-time-readout");
  const statusLine = document.getElementById("ecliptic-status-line");

  const AU_KM = 149597870.7;
  const SUN_START_KM = 21.5 * 695700.0;
  const SUN_START_AU = SUN_START_KM / AU_KM;
  const OMEGA_SOLAR = 2.902e-6; // rad/s

  const refMs = Date.parse(payload.reference_time_utc || "") || Date.now();
  const ambientW = Number(payload.ambient_wind_kms) > 0 ? Number(payload.ambient_wind_kms) : 400;
  const stereoLonDeg = Number.isFinite(Number(payload.stereo_a_lon_deg)) ? Number(payload.stereo_a_lon_deg) : -25;
  const ringSpeeds = Array.isArray(payload.huxt_ecliptic_ring_speeds_kms) ? payload.huxt_ecliptic_ring_speeds_kms : [];
  const solarMach = (payload.solar_mach && typeof payload.solar_mach === "object") ? payload.solar_mach : {};
  const machBodies = Array.isArray(solarMach.spacecraft) ? solarMach.spacecraft : [];
  const mpData = (payload.magnetopause && typeof payload.magnetopause === "object") ? payload.magnetopause : {};
  const wakeBz = Array.isArray(payload.l1_bz_wake) ? payload.l1_bz_wake : [];
  const cmes = Array.isArray(payload.cmes) ? payload.cmes : [];

  let viewMode = "ecliptic"; // "ecliptic" | "magnetosphere" | "time_distance"
  let offsetHours = 0;
  let playing = true;
  let speedMult = 3;
  let showEnsemble = true;
  let useGcsCone = true;
  let showSpirals = true;
  let earthOnly = false;
  let selectedCmeId = null;
  let lastFrameTs = null;
  let particlePhase = 0;
  let clickableCones = [];
  let tdBounds = null;

  function dbmRadiusAU(tHours, v0, w, gamma) {
    if (!Number.isFinite(tHours) || tHours <= 0) return SUN_START_AU;
    const tSec = tHours * 3600;
    const vInit = Math.max(150, v0 || 450);
    const wAmb = Math.max(200, w || 400);
    const dv = vInit - wAmb;
    const g = Math.abs(gamma || 0.2e-7);
    if (Math.abs(dv) < 1.0 || g <= 0) {
      return (SUN_START_KM + vInit * tSec) / AU_KM;
    }
    const sign = dv > 0 ? 1 : -1;
    const arg = Math.max(1e-9, 1 + sign * g * dv * tSec);
    const rKm = SUN_START_KM + wAmb * tSec + (sign / g) * Math.log(arg);
    return Math.max(SUN_START_AU, rKm / AU_KM);
  }

  function speedColor(vKms) {
    if (vKms >= 600) return "rgba(249, 115, 22, 0.55)";
    if (vKms >= 480) return "rgba(245, 158, 11, 0.45)";
    return "rgba(56, 189, 248, 0.35)";
  }

  function cmeStrokeColor(v0, isEarth) {
    if (v0 >= 1000) return "#f87171";
    if (isEarth || v0 >= 500) return "#f59e0b";
    return "#38bdf8";
  }

  function cmeFillColor(v0, isEarth, alpha) {
    if (v0 >= 1000) return "rgba(248, 113, 113, " + alpha + ")";
    if (isEarth || v0 >= 500) return "rgba(245, 158, 11, " + alpha + ")";
    return "rgba(56, 189, 248, " + alpha + ")";
  }

  function drawLabelPill(ctx, text, x, y, align, textColor) {
    ctx.save();
    ctx.font = "10px ui-monospace, monospace";
    const tw = Math.ceil(ctx.measureText(text).width);
    const padX = 4;
    const boxW = tw + padX * 2;
    let boxX = x - padX;
    if (align === "right") boxX = x - tw - padX;
    else if (align === "center") boxX = x - boxW / 2;
    ctx.fillStyle = "rgba(5, 11, 20, 0.84)";
    ctx.fillRect(boxX, y - 10, boxW, 13);
    ctx.fillStyle = textColor;
    ctx.textAlign = align || "left";
    ctx.fillText(text, x, y);
    ctx.restore();
  }

  function traceConePath(ctx, cx, cy, rPx, centerAngRad, halfRad, gcsMode) {
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    if (!gcsMode) {
      ctx.arc(cx, cy, rPx, -(centerAngRad + halfRad), -(centerAngRad - halfRad));
      ctx.closePath();
      return;
    }
    const steps = 22;
    for (let i = 0; i <= steps; i++) {
      const f = -1 + (2 * i) / steps;
      const a = centerAngRad + f * halfRad;
      const rNose = rPx * (0.78 + 0.22 * Math.cos(f * Math.PI * 0.5));
      ctx.lineTo(cx + rNose * Math.cos(a), cy - rNose * Math.sin(a));
    }
    ctx.closePath();
  }

  function traceConeFront(ctx, cx, cy, rPx, centerAngRad, halfRad, gcsMode) {
    ctx.beginPath();
    if (!gcsMode) {
      ctx.arc(cx, cy, rPx, -(centerAngRad + halfRad), -(centerAngRad - halfRad));
      return;
    }
    const steps = 22;
    for (let i = 0; i <= steps; i++) {
      const f = -1 + (2 * i) / steps;
      const a = centerAngRad + f * halfRad;
      const rNose = rPx * (0.78 + 0.22 * Math.cos(f * Math.PI * 0.5));
      const px = cx + rNose * Math.cos(a);
      const py = cy - rNose * Math.sin(a);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
  }

  function planetLonRelEarthRad(simMs, periodDays, epochLonDeg) {
    const j2000Ms = Date.UTC(2000, 0, 1, 12, 0, 0);
    const days = (simMs - j2000Ms) / 86400000;
    const lPlanet = epochLonDeg + (days / periodDays) * 360;
    const lEarth = 100.46 + (days / 365.25636) * 360;
    return (((lPlanet - lEarth) % 360) * Math.PI) / 180;
  }

  function drawPlanetWithTerminator(ctx, px, py, radius, dayColor, sunX, sunY) {
    ctx.save();
    ctx.fillStyle = "#0b1220";
    ctx.beginPath();
    ctx.arc(px, py, radius, 0, Math.PI * 2);
    ctx.fill();
    const angToSun = Math.atan2(sunY - py, sunX - px);
    ctx.fillStyle = dayColor;
    ctx.beginPath();
    ctx.arc(px, py, radius, angToSun - Math.PI * 0.5, angToSun + Math.PI * 0.5);
    ctx.closePath();
    ctx.fill();
    ctx.restore();
  }

  function updateHudReadouts(simMs, text) {
    if (timeReadout) {
      const iso = new Date(simMs).toISOString().slice(0, 16).replace("T", " ") + " UTC";
      const sign = offsetHours >= 0 ? "+" : "";
      timeReadout.textContent = iso + " (" + sign + offsetHours.toFixed(1) + "h)";
    }
    if (statusLine && text) statusLine.textContent = text;
  }

  function drawEclipticMode(ctx, cssW, cssH, simMs) {
    const splitSide = cssW >= 560;
    const eclW = splitSide ? Math.round(cssW * 0.65) : cssW;
    const cx = eclW * 0.48;
    const cy = cssH * 0.52;
    const maxAU = 1.32;
    const scalePx = Math.min(eclW * 0.41, cssH * 0.42) / maxAU;

    // 1. Inner Planets (Mercury 0.39 AU, Venus 0.72 AU) + Polar AU Rings
    [
      { au: 0.39, dash: [2, 4], col: "rgba(148, 163, 184, 0.11)", lbl: null },
      { au: 0.50, dash: [4, 4], col: "rgba(148, 163, 184, 0.16)", lbl: "0.50 AU" },
      { au: 0.72, dash: [2, 4], col: "rgba(148, 163, 184, 0.11)", lbl: null },
      { au: 1.00, dash: [], col: "rgba(56, 189, 248, 0.36)", lbl: "1.0 AU" },
      { au: 1.25, dash: [4, 4], col: "rgba(148, 163, 184, 0.16)", lbl: "1.25 AU" },
    ].forEach(function (ring) {
      ctx.beginPath();
      ctx.arc(cx, cy, ring.au * scalePx, 0, Math.PI * 2);
      ctx.strokeStyle = ring.col;
      ctx.lineWidth = ring.au === 1.0 ? 1.4 : 1;
      ctx.setLineDash(ring.dash);
      ctx.stroke();
      ctx.setLineDash([]);
      if (ring.lbl) {
        ctx.fillStyle = "#94a3b8";
        ctx.font = "10.5px ui-monospace, monospace";
        ctx.textAlign = "left";
        ctx.fillText(ring.lbl, cx + 4, cy - ring.au * scalePx + 12);
      }
    });

    // Sun-Earth line
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + 1.28 * scalePx, cy);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.20)";
    ctx.lineWidth = 1;
    ctx.stroke();

    // Downstream L1 Magnetic Wake behind Earth (1.00 -> 1.28 AU antisunward ONLY; never sunward!)
    if (wakeBz.length >= 2) {
      const wakeStart = 1.015 * scalePx;
      const wakeLen = 0.26 * scalePx;
      const segW = wakeLen / wakeBz.length;
      for (let i = 0; i < wakeBz.length; i++) {
        const bzVal = Number(wakeBz[wakeBz.length - 1 - i]);
        if (!Number.isFinite(bzVal)) continue;
        ctx.fillStyle = bzVal < -1.0
          ? "rgba(239, 68, 68, 0.55)"
          : (bzVal > 1.0 ? "rgba(56, 189, 248, 0.45)" : "rgba(148, 163, 184, 0.25)");
        ctx.fillRect(cx + wakeStart + i * segW, cy - 3.5, Math.max(1.5, segW - 0.5), 7);
      }
    }

    // HUXt Parker spiral ambient wind streamlines (12 arms)
    if (showSpirals) {
      const nArms = 12;
      const rotPhase = (offsetHours * 3600) * OMEGA_SOLAR;
      for (let i = 0; i < nArms; i++) {
        const basePhi = (i / nArms) * Math.PI * 2 + rotPhase;
        const ringIdx = ringSpeeds.length ? Math.floor((i / nArms) * ringSpeeds.length) % ringSpeeds.length : -1;
        const vArm = ringIdx >= 0 ? Number(ringSpeeds[ringIdx]) : ambientW;
        ctx.beginPath();
        for (let s = 0; s <= 28; s++) {
          const rAU = SUN_START_AU + (s / 28) * (1.28 - SUN_START_AU);
          const rKm = (rAU - SUN_START_AU) * AU_KM;
          const phi = basePhi - (OMEGA_SOLAR * rKm) / Math.max(220, vArm);
          const px = cx + rAU * scalePx * Math.cos(phi);
          const py = cy - rAU * scalePx * Math.sin(phi);
          if (s === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
        ctx.strokeStyle = speedColor(vArm);
        ctx.lineWidth = 1.2;
        ctx.stroke();
      }
    }

    // Mercury & Venus discs
    const mercAng = planetLonRelEarthRad(simMs, 87.969, 252.25);
    const venAng = planetLonRelEarthRad(simMs, 224.701, 181.98);
    const mercX = cx + 0.39 * scalePx * Math.cos(mercAng);
    const mercY = cy - 0.39 * scalePx * Math.sin(mercAng);
    const venX = cx + 0.72 * scalePx * Math.cos(venAng);
    const venY = cy - 0.72 * scalePx * Math.sin(venAng);
    drawPlanetWithTerminator(ctx, mercX, mercY, 3.0, "#cbd5e1", cx, cy);
    drawPlanetWithTerminator(ctx, venX, venY, 4.2, "#fde68a", cx, cy);

    // Active / recent CME cones via DBM R(t) + Uncertainty Ensemble Envelope
    let activeCount = 0;
    let earthHitCount = 0;
    let nearestEarthItem = null;
    const activeList = [];
    const placedLabels = [
      { x: cx + 1.0 * scalePx, y: cy + 18 },
      { x: cx + 1.0 * scalePx - 12, y: cy - 38 },
    ];
    clickableCones = [];

    const filteredCmes = earthOnly ? cmes.filter(function (c) { return !!c.is_earth_directed; }) : cmes;
    filteredCmes.forEach(function (cme) {
      const t0Ms = Date.parse(cme.start_time || "");
      if (!Number.isFinite(t0Ms)) return;
      const dtH = (simMs - t0Ms) / 3600000;
      if (dtH < 0) return;
      const v0 = Number(cme.v0_kms) || 450;
      const rAU = dbmRadiusAU(dtH, v0, ambientW, cme.gamma_km_inv);
      const rFast = dbmRadiusAU(dtH, v0 * 1.15, ambientW, 0.1e-7);
      const rSlow = dbmRadiusAU(dtH, Math.max(200, v0 * 0.85), ambientW, 0.35e-7);
      if (rSlow > 1.38) return;
      activeCount++;

      const lonRad = ((Number(cme.longitude_deg) || 0) * Math.PI) / 180;
      const latRad = ((Number(cme.latitude_deg) || 0) * Math.PI) / 180;
      const halfRad = (Math.max(10, Math.min(75, Number(cme.half_angle_deg) || 28)) * Math.PI) / 180;
      const isEarth = !!cme.is_earth_directed;
      const isSelected = selectedCmeId && selectedCmeId === (cme.activity_id || cme.start_time);
      if (isEarth && rFast >= 0.94 && rSlow <= 1.06) earthHitCount++;

      const item = {
        cme: cme, v0: v0, rAU: rAU, rFast: rFast, rSlow: rSlow,
        lonRad: lonRad, latRad: latRad, halfRad: halfRad,
        isEarth: isEarth, isSelected: isSelected,
      };
      activeList.push(item);
      if (isEarth && !nearestEarthItem) nearestEarthItem = item;
      clickableCones.push({
        id: cme.activity_id || cme.start_time,
        cme: cme,
        cx: cx, cy: cy, rPx: rAU * scalePx, lonRad: lonRad, halfRad: halfRad,
      });

      if (showEnsemble) {
        const ensHalf = Math.min(Math.PI * 0.45, halfRad + 0.09);
        ctx.beginPath();
        for (let i = 0; i <= 20; i++) {
          const f = -1 + (2 * i) / 20;
          const a = lonRad + f * ensHalf;
          const rm = rFast * scalePx * (useGcsCone ? (0.78 + 0.22 * Math.cos(f * Math.PI * 0.5)) : 1);
          const px = cx + rm * Math.cos(a);
          const py = cy - rm * Math.sin(a);
          if (i === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
        for (let i = 20; i >= 0; i--) {
          const f = -1 + (2 * i) / 20;
          const a = lonRad + f * ensHalf;
          const rm = rSlow * scalePx * (useGcsCone ? (0.78 + 0.22 * Math.cos(f * Math.PI * 0.5)) : 1);
          ctx.lineTo(cx + rm * Math.cos(a), cy - rm * Math.sin(a));
        }
        ctx.closePath();
        ctx.fillStyle = cmeFillColor(v0, isEarth, isSelected ? 0.28 : 0.16);
        ctx.fill();
      }

      traceConePath(ctx, cx, cy, rAU * scalePx, lonRad, halfRad, useGcsCone);
      ctx.fillStyle = cmeFillColor(v0, isEarth, isSelected ? 0.24 : 0.12);
      ctx.fill();

      traceConeFront(ctx, cx, cy, rAU * scalePx, lonRad, halfRad, useGcsCone);
      ctx.strokeStyle = cmeStrokeColor(v0, isEarth);
      ctx.lineWidth = isSelected ? 3.2 : (isEarth ? 2.4 : 1.7);
      ctx.stroke();

      // Earth-directed uncertainty bracket along Sun-Earth line
      if (isEarth && showEnsemble && rFast > SUN_START_AU && rSlow < 1.25) {
        const b0 = Math.max(SUN_START_AU, rSlow) * scalePx;
        const b1 = Math.min(1.25, rFast) * scalePx;
        ctx.save();
        ctx.strokeStyle = "rgba(248, 113, 113, 0.85)";
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(cx + b0, cy);
        ctx.lineTo(cx + b1, cy);
        ctx.moveTo(cx + b0, cy - 4);
        ctx.lineTo(cx + b0, cy + 4);
        ctx.moveTo(cx + b1, cy - 4);
        ctx.lineTo(cx + b1, cy + 4);
        ctx.stroke();
        ctx.restore();
      }

      const lx = cx + (rAU * scalePx + 8) * Math.cos(lonRad);
      let ly = cy - (rAU * scalePx + 8) * Math.sin(lonRad) + 3;
      const lAlign = Math.cos(lonRad) >= 0 ? "left" : "right";
      const exPos = cx + 1.0 * scalePx;
      if (Math.abs(lx - exPos) < 62 && Math.abs(ly - (cy + 18)) < 16) {
        ly = ly <= cy ? cy - 16 : cy + 32;
      }
      for (let attempt = 0; attempt < 6; attempt++) {
        const hit = placedLabels.some(function (pt) {
          return Math.abs(pt.x - lx) < 76 && Math.abs(pt.y - ly) < 16;
        });
        if (!hit) break;
        ly += (attempt % 2 === 0 ? -16 : 16) * (1 + Math.floor(attempt / 2));
      }
      placedLabels.push({ x: lx, y: ly });
      drawLabelPill(ctx, Math.round(v0) + " km/s", lx, ly, lAlign, isEarth ? "#fde68a" : "#bae6fd");
    });

    // Floating Earth-arrival callout badge (CME Tracker style)
    if (nearestEarthItem && nearestEarthItem.cme.eta_utc) {
      const etaMs = Date.parse(nearestEarthItem.cme.eta_utc);
      if (Number.isFinite(etaMs)) {
        const etaH = (etaMs - simMs) / 3600000;
        const uncH = Number(nearestEarthItem.cme.uncertainty_hours);
        const etaTxt = (etaH >= 0 ? "Earth ETA in +" + etaH.toFixed(0) + "h" : "Earth ETA " + etaH.toFixed(0) + "h ago")
          + (Number.isFinite(uncH) ? " (±" + Math.round(uncH) + "h)" : "");
        const bx = cx + 1.0 * scalePx - 12;
        const by = cy - 48;
        ctx.save();
        ctx.strokeStyle = "rgba(245, 158, 11, 0.55)";
        ctx.setLineDash([2, 2]);
        ctx.beginPath();
        ctx.moveTo(cx + 1.0 * scalePx, cy - 8);
        ctx.lineTo(bx, by + 13);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.restore();
        drawLabelPill(ctx, etaTxt, bx, by + 10, "right", "#fde68a");
      }
    }

    // Sun with subtle coronal rays
    ctx.save();
    for (let rIdx = 0; rIdx < 12; rIdx++) {
      const ra = (rIdx / 12) * Math.PI * 2 + offsetHours * 0.03;
      ctx.strokeStyle = "rgba(253, 224, 71, 0.22)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(cx + 8 * Math.cos(ra), cy - 8 * Math.sin(ra));
      ctx.lineTo(cx + 14 * Math.cos(ra), cy - 14 * Math.sin(ra));
      ctx.stroke();
    }
    ctx.restore();

    const sunGrad = ctx.createRadialGradient(cx, cy, 2, cx, cy, 16);
    sunGrad.addColorStop(0, "#fef08a");
    sunGrad.addColorStop(0.5, "#f59e0b");
    sunGrad.addColorStop(1, "rgba(245, 158, 11, 0)");
    ctx.fillStyle = sunGrad;
    ctx.beginPath();
    ctx.arc(cx, cy, 16, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#fde047";
    ctx.beginPath();
    ctx.arc(cx, cy, 6.5, 0, Math.PI * 2);
    ctx.fill();

    // Earth with day/night terminator
    const ex = cx + 1.0 * scalePx;
    const ey = cy;
    if (earthHitCount > 0) {
      ctx.beginPath();
      ctx.arc(ex, ey, 14, 0, Math.PI * 2);
      ctx.strokeStyle = "#ef4444";
      ctx.lineWidth = 2;
      ctx.stroke();
    }
    drawPlanetWithTerminator(ctx, ex, ey, 6, "#38bdf8", cx, cy);
    drawLabelPill(ctx, "Earth", ex, ey + 18, "center", "#f8fafc");

    // STEREO-A
    const stRad = (stereoLonDeg * Math.PI) / 180;
    const sx = cx + 0.96 * scalePx * Math.cos(stRad);
    const sy = cy - 0.96 * scalePx * Math.sin(stRad);
    ctx.fillStyle = "#c084fc";
    ctx.beginPath();
    ctx.arc(sx, sy, 4.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#e9d5ff";
    ctx.font = "10.5px ui-monospace, monospace";
    ctx.fillText("STEREO-A", sx + 8, sy + 3);

    // Solar-MACH Parker spiral connectivity lines & inner-heliosphere spacecraft (SolO, PSP, BepiColombo)
    const machVsw = Number(solarMach.solar_wind_speed_kms) > 180 ? Number(solarMach.solar_wind_speed_kms) : ambientW;
    const OMEGA_CARR = (2 * Math.PI) / (25.38 * 86400);
    machBodies.forEach(function (sc) {
      if (!sc || !Number.isFinite(Number(sc.r_au)) || !Number.isFinite(Number(sc.lon_hee_deg))) return;
      const rSc = Number(sc.r_au);
      const lonScRad = (Number(sc.lon_hee_deg) * Math.PI) / 180;
      const col = sc.color || "#94a3b8";
      if (showSpirals) {
        ctx.save();
        ctx.beginPath();
        ctx.setLineDash([3, 3]);
        for (let s = 0; s <= 20; s++) {
          const rPt = 0.02 + (s / 20) * Math.max(0.05, rSc - 0.02);
          const dKm = (rSc - rPt) * AU_KM;
          const phi = lonScRad + (OMEGA_CARR * dKm) / Math.max(220, machVsw);
          const px = cx + rPt * scalePx * Math.cos(phi);
          const py = cy - rPt * scalePx * Math.sin(phi);
          if (s === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
        ctx.strokeStyle = col;
        ctx.globalAlpha = 0.55;
        ctx.lineWidth = 1.1;
        ctx.stroke();
        ctx.restore();
      }
      if (sc.id && sc.id !== "Earth" && sc.id !== "STEREO-A") {
        const bx = cx + rSc * scalePx * Math.cos(lonScRad);
        const by = cy - rSc * scalePx * Math.sin(lonScRad);
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.arc(bx, by, 3.8, 0, Math.PI * 2);
        ctx.fill();
        const scX = bx + 6;
        let scY = by + 3;
        for (let attempt = 0; attempt < 4; attempt++) {
          const hit = placedLabels.some(function (pt) {
            return Math.abs(pt.x - scX) < 68 && Math.abs(pt.y - scY) < 14;
          });
          if (!hit) break;
          scY += (attempt % 2 === 0 ? -14 : 14) * (1 + Math.floor(attempt / 2));
        }
        placedLabels.push({ x: scX, y: scY });
        drawLabelPill(ctx, sc.id, scX, scY, "left", col);
      }
    });
    if (Number.isFinite(Number(solarMach.reference_lon_deg))) {
      const refRad = (Number(solarMach.reference_lon_deg) * Math.PI) / 180;
      ctx.save();
      ctx.strokeStyle = "#fde047";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(cx + 8 * Math.cos(refRad), cy - 8 * Math.sin(refRad));
      ctx.lineTo(cx + 20 * Math.cos(refRad), cy - 20 * Math.sin(refRad));
      ctx.stroke();
      ctx.restore();
    }

    // 2. Side-View Meridional N-S Cross-Section (Right Panel)
    if (splitSide) {
      const mX0 = eclW + 8;
      const mW = cssW - mX0 - 10;
      ctx.strokeStyle = "rgba(148, 163, 184, 0.25)";
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(eclW, 12);
      ctx.lineTo(eclW, cssH - 12);
      ctx.stroke();

      const mSunX = mX0 + 26;
      const mSunY = cssH * 0.52;
      const mScale = Math.min((mW - 58) / 1.18, (cssH * 0.42) / 0.85);

      ctx.fillStyle = "#cbd5e1";
      ctx.font = "700 10.5px ui-monospace, monospace";
      ctx.textAlign = "left";
      ctx.fillText("MERIDIONAL N-S SLICE (LATITUDE)", mX0 + 6, 20);

      ctx.strokeStyle = "rgba(148, 163, 184, 0.28)";
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(mSunX, mSunY);
      ctx.lineTo(mSunX + 1.15 * mScale, mSunY);
      ctx.stroke();
      ctx.setLineDash([]);

      ctx.save();
      ctx.beginPath();
      ctx.rect(eclW + 2, 28, cssW - eclW - 4, cssH - 50);
      ctx.clip();

      ctx.strokeStyle = "rgba(56, 189, 248, 0.32)";
      ctx.beginPath();
      ctx.arc(mSunX, mSunY, 1.0 * mScale, -Math.PI * 0.42, Math.PI * 0.42);
      ctx.stroke();

      activeList.forEach(function (item) {
        const rProj = item.rAU * Math.max(0.25, Math.cos(item.lonRad * 0.5));
        traceConePath(ctx, mSunX, mSunY, rProj * mScale, item.latRad, item.halfRad, useGcsCone);
        ctx.fillStyle = cmeFillColor(item.v0, item.isEarth, 0.16);
        ctx.fill();
        traceConeFront(ctx, mSunX, mSunY, rProj * mScale, item.latRad, item.halfRad, useGcsCone);
        ctx.strokeStyle = cmeStrokeColor(item.v0, item.isEarth);
        ctx.lineWidth = 2;
        ctx.stroke();
      });

      ctx.fillStyle = "#fde047";
      ctx.beginPath();
      ctx.arc(mSunX, mSunY, 5.5, 0, Math.PI * 2);
      ctx.fill();
      drawPlanetWithTerminator(ctx, mSunX + 1.0 * mScale, mSunY, 5, "#38bdf8", mSunX, mSunY);
      drawLabelPill(ctx, "Earth (0°)", mSunX + 1.0 * mScale, mSunY + 16, "center", "#f8fafc");
      ctx.restore();

      ctx.fillStyle = "#94a3b8";
      ctx.font = "10px ui-monospace, monospace";
      ctx.textAlign = "left";
      ctx.fillText("N (+Lat)", mX0 + 6, 36);
      ctx.fillText("S (-Lat)", mX0 + 6, cssH - 12);
    }

    // Legend box (top-left of ecliptic)
    ctx.fillStyle = "rgba(15, 23, 42, 0.86)";
    ctx.fillRect(10, 10, 224, 102);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.25)";
    ctx.strokeRect(10, 10, 224, 102);
    ctx.font = "10px ui-monospace, monospace";
    ctx.textAlign = "left";
    ctx.fillStyle = "#f59e0b";
    ctx.fillText("— Earth-directed CME (" + (useGcsCone ? "GCS Cone" : "Arc") + ")", 18, 26);
    ctx.fillStyle = "#38bdf8";
    ctx.fillText("— Off-Sun-Earth CME", 18, 41);
    ctx.fillStyle = "#94a3b8";
    ctx.fillText("Band: DBM uncertainty (" + (showEnsemble ? "ON" : "OFF") + ")", 18, 56);
    ctx.fillText("Spirals: HUXt (" + Math.round(ambientW) + " km/s)" + (showSpirals ? "" : " [OFF]"), 18, 71);
    ctx.fillStyle = "#c084fc";
    ctx.fillText("• STEREO-A (" + stereoLonDeg.toFixed(1) + "° HEE)", 18, 86);
    ctx.fillStyle = "#f87171";
    ctx.fillText("Wake: L1 Bz downstream (Red=South)", 18, 101);

    let msg = cmes.length
      ? activeCount + " CME(s) in inner heliosphere (<1.38 AU)" + (earthHitCount ? " · EARTH ENCOUNTER WINDOW" : "")
      : "No recent catalogued CMEs in lookback window — showing HUXt Parker spiral + Solar-MACH field.";
    if (selectedCmeId) {
      const sel = activeList.find(function (it) { return (it.cme.activity_id || it.cme.start_time) === selectedCmeId; });
      if (sel) {
        const lon = Number(sel.cme.longitude_deg) || 0;
        const half = Number(sel.cme.half_angle_deg) || 30;
        const hitDesc = Math.abs(lon) <= half ? "inside ±" + half.toFixed(0) + "° cone" : "outside ±" + half.toFixed(0) + "° cone";
        msg = "Selected CME (" + Math.round(sel.v0) + " km/s): offset " + Math.abs(lon).toFixed(0) + "° from Sun-Earth line (" + hitDesc + ").";
      }
    }
    updateHudReadouts(simMs, msg);
  }

  function drawMagnetosphereMode(ctx, cssW, cssH, simMs) {
    // Sun is to the left (-X), magnetotail streams to the right (+X)
    const r0 = Number(mpData.standoff_re) > 2 ? Number(mpData.standoff_re) : 11.2;
    const bz = Number.isFinite(Number(mpData.bz_nt)) ? Number(mpData.bz_nt) : 0.0;
    const pdyn = Number(mpData.pdyn_npa) > 0 ? Number(mpData.pdyn_npa) : 1.5;
    const vsw = Number(mpData.speed_kms) > 150 ? Number(mpData.speed_kms) : ambientW;
    const alpha = Math.max(0.35, Math.min(0.85, (0.58 - 0.007 * bz) * (1 + 0.024 * Math.log(Math.max(0.2, pdyn)))));
    const geoExposed = r0 <= 6.6;

    const ex = cssW * 0.56;
    const ey = cssH * 0.53;
    const rePx = Math.min(cssW * 0.022, cssH * 0.032);

    // Distance rings (5, 10, 15, 20 R_E) + GEO 6.6 R_E dashed ring
    [5, 10, 15, 20].forEach(function (re) {
      ctx.beginPath();
      ctx.arc(ex, ey, re * rePx, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(148, 163, 184, 0.14)";
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 4]);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = "#64748b";
      ctx.font = "9.5px ui-monospace, monospace";
      ctx.textAlign = "center";
      ctx.fillText(re + " R_E", ex, ey - re * rePx - 3);
    });

    ctx.beginPath();
    ctx.arc(ex, ey, 6.6 * rePx, 0, Math.PI * 2);
    ctx.strokeStyle = geoExposed ? "#ef4444" : "rgba(250, 204, 21, 0.65)";
    ctx.lineWidth = geoExposed ? 2.0 : 1.3;
    ctx.setLineDash([4, 3]);
    ctx.stroke();
    ctx.setLineDash([]);
    drawLabelPill(ctx, "GEO (6.6 R_E)", ex, ey + 6.6 * rePx + 13, "center", geoExposed ? "#fca5a5" : "#fde047");

    // Bow shock (Farris & Russell 1994 ~1.33 * r0)
    const rBow = r0 * 1.33;
    ctx.beginPath();
    for (let i = -80; i <= 80; i++) {
      const th = (i / 80) * Math.PI * 0.72;
      const r = rBow * Math.pow(2 / (1 + Math.cos(th)), 0.62);
      const px = ex - r * rePx * Math.cos(th);
      const py = ey - r * rePx * Math.sin(th);
      if (i === -80) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.strokeStyle = "rgba(248, 113, 113, 0.55)";
    ctx.lineWidth = 1.6;
    ctx.setLineDash([5, 4]);
    ctx.stroke();
    ctx.setLineDash([]);

    // Shue (1998) Magnetopause
    ctx.beginPath();
    for (let i = -80; i <= 80; i++) {
      const th = (i / 80) * Math.PI * 0.80;
      const r = r0 * Math.pow(2 / (1 + Math.cos(th)), alpha);
      const px = ex - r * rePx * Math.cos(th);
      const py = ey - r * rePx * Math.sin(th);
      if (i === -80) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
    ctx.strokeStyle = geoExposed ? "#ef4444" : "#38bdf8";
    ctx.lineWidth = 2.6;
    ctx.stroke();

    // Inner plasmasphere lobes & tail field lines
    ctx.save();
    ctx.strokeStyle = "rgba(52, 211, 153, 0.32)";
    ctx.lineWidth = 1.2;
    [-1, 1].forEach(function (sgn) {
      ctx.beginPath();
      ctx.ellipse(ex, ey + sgn * 2.2 * rePx, 2.8 * rePx, 1.5 * rePx, 0, 0, Math.PI * 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(ex + 1.5 * rePx, ey + sgn * 1.2 * rePx);
      ctx.quadraticCurveTo(ex + 12 * rePx, ey + sgn * 3.5 * rePx, ex + 26 * rePx, ey + sgn * 4.5 * rePx);
      ctx.stroke();
    });
    ctx.restore();

    // Animated solar-wind stream particles flowing left -> right
    ctx.save();
    for (let p = 0; p < 28; p++) {
      const lane = ((p % 7) - 3) * (cssH * 0.11);
      const xFrac = ((p * 0.17 + particlePhase * (vsw / 400)) % 1.0);
      const px = xFrac * cssW;
      let py = ey + lane;
      const dx = px - (ex - rBow * rePx);
      if (dx > 0 && Math.abs(lane) < rBow * rePx * 1.2) {
        py += (lane >= 0 ? 1 : -1) * Math.min(48, dx * 0.24);
      }
      ctx.fillStyle = bz < -3 ? "rgba(248, 113, 113, 0.55)" : "rgba(56, 189, 248, 0.45)";
      ctx.fillRect(px, py, 6, 1.8);
    }
    ctx.restore();

    // Earth (Sun on left -> sunlit left hemisphere)
    drawPlanetWithTerminator(ctx, ex, ey, Math.max(7, rePx * 1.0), "#38bdf8", 0, ey);
    drawLabelPill(ctx, "Earth", ex, ey + 19, "center", "#f8fafc");
    drawLabelPill(ctx, "Magnetopause r0 = " + r0.toFixed(2) + " R_E", ex - r0 * rePx - 6, ey - 14, "right", geoExposed ? "#fca5a5" : "#bae6fd");
    drawLabelPill(ctx, "Bow Shock", ex - rBow * rePx - 6, ey + 18, "right", "#fda4af");

    // Header summary banner
    const summary = geoExposed
      ? "COMPRESSION ALERT: Magnetopause at " + r0.toFixed(1) + " R_E — Dayside GEO (6.6 R_E) exposed!"
      : "Shield nose at " + r0.toFixed(1) + " R_E — Geostationary orbit (6.6 R_E) is safely inside";
    drawLabelPill(ctx, summary, 14, 22, "left", geoExposed ? "#fca5a5" : "#6ee7b7");
    drawLabelPill(
      ctx,
      "Shue (1998) | Bz: " + bz.toFixed(1) + " nT | Pdyn: " + pdyn.toFixed(2) + " nPa | Vsw: " + Math.round(vsw) + " km/s",
      14, 40, "left", "#cbd5e1"
    );

    updateHudReadouts(simMs, summary);
  }

  function drawTimeDistanceMode(ctx, cssW, cssH, simMs) {
    const pad = { l: 84, r: 22, t: 28, b: 34 };
    const pw = cssW - pad.l - pad.r;
    const ph = cssH - pad.t - pad.b;
    tdBounds = { x: pad.l, y: pad.t, w: pw, h: ph };

    const minH = -48;
    const maxH = 96;
    const minAU = 0.08;
    const maxAU = 1.15;
    const xFn = function (h) { return pad.l + ((h - minH) / (maxH - minH)) * pw; };
    const yFn = function (au) { return pad.t + ((maxAU - au) / (maxAU - minAU)) * ph; };

    ctx.fillStyle = "#080d18";
    ctx.fillRect(pad.l, pad.t, pw, ph);

    // Distance grid (0.5 AU, 1.0 AU Earth)
    [0.25, 0.5, 0.75, 1.0].forEach(function (au) {
      const yy = yFn(au);
      ctx.strokeStyle = au === 1.0 ? "rgba(56, 189, 248, 0.45)" : "rgba(148, 163, 184, 0.14)";
      ctx.lineWidth = au === 1.0 ? 1.5 : 1;
      if (au !== 1.0) ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(pad.l, yy);
      ctx.lineTo(pad.l + pw, yy);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = au === 1.0 ? "#38bdf8" : "#94a3b8";
      ctx.font = "10px ui-monospace, monospace";
      ctx.textAlign = "right";
      ctx.fillText(au === 1.0 ? "Earth 1.0 AU" : au.toFixed(2) + " AU", pad.l - 6, yy + 3);
    });

    // Time ticks
    [-48, -24, 0, 24, 48, 72, 96].forEach(function (h) {
      const xx = xFn(h);
      ctx.strokeStyle = h === 0 ? "rgba(16, 185, 129, 0.45)" : "rgba(148, 163, 184, 0.12)";
      ctx.beginPath();
      ctx.moveTo(xx, pad.t);
      ctx.lineTo(xx, pad.t + ph);
      ctx.stroke();
      ctx.fillStyle = h === 0 ? "#34d399" : "#94a3b8";
      ctx.font = "10px ui-monospace, monospace";
      ctx.textAlign = "center";
      ctx.fillText(h === 0 ? "NOW" : (h > 0 ? "+" + h + "h" : h + "h"), xx, pad.t + ph + 15);
    });

    // Plot each CME's Sun -> Earth DBM curve + uncertainty envelope
    const filteredCmes = earthOnly ? cmes.filter(function (c) { return !!c.is_earth_directed; }) : cmes;
    let plotted = 0;
    filteredCmes.forEach(function (cme) {
      const t0Ms = Date.parse(cme.start_time || "");
      if (!Number.isFinite(t0Ms)) return;
      const launchH = (t0Ms - refMs) / 3600000;
      const v0 = Number(cme.v0_kms) || 450;
      const isEarth = !!cme.is_earth_directed;
      plotted++;

      if (showEnsemble) {
        ctx.beginPath();
        const ptsTop = [];
        const ptsBot = [];
        for (let h = Math.max(minH, launchH); h <= maxH; h += 2) {
          const dt = h - launchH;
          if (dt < 0) continue;
          const rF = Math.min(maxAU, dbmRadiusAU(dt, v0 * 1.15, ambientW, 0.1e-7));
          const rS = Math.min(maxAU, dbmRadiusAU(dt, Math.max(200, v0 * 0.85), ambientW, 0.35e-7));
          ptsTop.push([xFn(h), yFn(rF)]);
          ptsBot.push([xFn(h), yFn(rS)]);
        }
        if (ptsTop.length >= 2) {
          ptsTop.forEach(function (p, i) { if (i === 0) ctx.moveTo(p[0], p[1]); else ctx.lineTo(p[0], p[1]); });
          for (let i = ptsBot.length - 1; i >= 0; i--) ctx.lineTo(ptsBot[i][0], ptsBot[i][1]);
          ctx.closePath();
          ctx.fillStyle = cmeFillColor(v0, isEarth, 0.16);
          ctx.fill();
        }
      }

      ctx.beginPath();
      let started = false;
      let hitEarthH = null;
      for (let h = Math.max(minH, launchH); h <= maxH; h += 1.5) {
        const dt = h - launchH;
        if (dt < 0) continue;
        const r = dbmRadiusAU(dt, v0, ambientW, cme.gamma_km_inv);
        if (r > maxAU) break;
        const px = xFn(h);
        const py = yFn(r);
        if (!started) { ctx.moveTo(px, py); started = true; }
        else ctx.lineTo(px, py);
        if (hitEarthH === null && r >= 1.0) hitEarthH = h;
      }
      ctx.strokeStyle = cmeStrokeColor(v0, isEarth);
      ctx.lineWidth = isEarth ? 2.4 : 1.6;
      ctx.stroke();

      if (hitEarthH !== null && isEarth && hitEarthH >= minH && hitEarthH <= maxH) {
        ctx.fillStyle = "#f59e0b";
        ctx.beginPath();
        ctx.arc(xFn(hitEarthH), yFn(1.0), 4.5, 0, Math.PI * 2);
        ctx.fill();
        drawLabelPill(ctx, (hitEarthH >= 0 ? "+" : "") + hitEarthH.toFixed(0) + "h (" + Math.round(v0) + " km/s)", xFn(hitEarthH), yFn(1.0) - 9, "center", "#fde68a");
      }
    });

    // Current scrubbed time vertical cursor
    const scrubX = xFn(Math.max(minH, Math.min(maxH, offsetHours)));
    ctx.strokeStyle = "#fde047";
    ctx.lineWidth = 1.6;
    ctx.setLineDash([4, 3]);
    ctx.beginPath();
    ctx.moveTo(scrubX, pad.t);
    ctx.lineTo(scrubX, pad.t + ph);
    ctx.stroke();
    ctx.setLineDash([]);

    ctx.fillStyle = "#cbd5e1";
    ctx.font = "700 10.5px ui-monospace, monospace";
    ctx.textAlign = "left";
    ctx.fillText("TIME-DISTANCE TRANSIT (SUN 21.5 R_SUN -> EARTH 1.0 AU)", pad.l + 8, 18);

    const msg = plotted
      ? "Plotting " + plotted + " CME trajectory curve(s) with DBM ensemble spread. Click chart to scrub time."
      : "No CME trajectories in [-48h, +96h] window — click chart to scrub time.";
    updateHudReadouts(simMs, msg);
  }

  function drawFrame() {
    const rect = canvas.getBoundingClientRect();
    const cssW = Math.max(300, Math.round(rect.width || 900));
    const cssH = Math.max(240, Math.round(rect.height || 390));
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    if (canvas.width !== Math.round(cssW * dpr) || canvas.height !== Math.round(cssH * dpr)) {
      canvas.width = Math.round(cssW * dpr);
      canvas.height = Math.round(cssH * dpr);
    }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    ctx.fillStyle = "#050b14";
    ctx.fillRect(0, 0, cssW, cssH);

    const simMs = refMs + offsetHours * 3600000;
    if (viewMode === "magnetosphere") {
      drawMagnetosphereMode(ctx, cssW, cssH, simMs);
    } else if (viewMode === "time_distance") {
      drawTimeDistanceMode(ctx, cssW, cssH, simMs);
    } else {
      drawEclipticMode(ctx, cssW, cssH, simMs);
    }
  }

  function step(ts) {
    if (playing) {
      if (lastFrameTs !== null) {
        const dtSec = Math.min(0.1, Math.max(0, (ts - lastFrameTs) / 1000));
        particlePhase = (particlePhase + dtSec * 0.45) % 1.0;
        if (viewMode !== "magnetosphere") {
          offsetHours += dtSec * speedMult;
          if (offsetHours > 96) offsetHours = -48;
          if (slider) slider.value = String(offsetHours.toFixed(1));
        }
      }
      lastFrameTs = ts;
      drawFrame();
      window.requestAnimationFrame(step);
    } else {
      lastFrameTs = null;
    }
  }

  modeBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      viewMode = btn.dataset.eclipticMode || "ecliptic";
      modeBtns.forEach(function (b) { b.classList.toggle("active", b === btn); });
      drawFrame();
    });
  });

  canvas.addEventListener("click", function (ev) {
    const rect = canvas.getBoundingClientRect();
    const x = ev.clientX - rect.left;
    const y = ev.clientY - rect.top;
    if (viewMode === "time_distance" && tdBounds) {
      if (x >= tdBounds.x && x <= tdBounds.x + tdBounds.w) {
        const frac = (x - tdBounds.x) / tdBounds.w;
        offsetHours = Math.max(-48, Math.min(96, -48 + frac * 144));
        if (slider) slider.value = String(offsetHours.toFixed(1));
        drawFrame();
      }
      return;
    }
    if (viewMode === "ecliptic" && clickableCones.length) {
      let picked = null;
      let bestDist = Infinity;
      clickableCones.forEach(function (item) {
        const dx = x - item.cx;
        const dy = item.cy - y;
        const r = Math.hypot(dx, dy);
        if (r > item.rPx + 14 || r < 8) return;
        const ang = Math.atan2(dy, dx);
        const dAng = Math.abs(Math.atan2(Math.sin(ang - item.lonRad), Math.cos(ang - item.lonRad)));
        if (dAng <= item.halfRad + 0.14 && Math.abs(r - item.rPx * 0.7) < bestDist) {
          bestDist = Math.abs(r - item.rPx * 0.7);
          picked = item.id;
        }
      });
      selectedCmeId = (picked && picked === selectedCmeId) ? null : picked;
      drawFrame();
    }
  });

  if (playBtn) {
    playBtn.addEventListener("click", function () {
      playing = !playing;
      playBtn.textContent = playing ? "Pause" : "Play";
      if (playing) window.requestAnimationFrame(step);
    });
  }
  if (nowBtn) {
    nowBtn.addEventListener("click", function () {
      offsetHours = 0;
      if (slider) slider.value = "0";
      drawFrame();
    });
  }
  if (etaBtn) {
    etaBtn.addEventListener("click", function () {
      let bestH = null;
      cmes.forEach(function (c) {
        if (!c.is_earth_directed || !c.eta_utc) return;
        const etaMs = Date.parse(c.eta_utc);
        if (!Number.isFinite(etaMs)) return;
        const h = (etaMs - refMs) / 3600000;
        if (h >= -48 && h <= 96 && (bestH === null || Math.abs(h) < Math.abs(bestH))) bestH = h;
      });
      offsetHours = bestH !== null ? bestH : 12;
      if (slider) slider.value = String(offsetHours.toFixed(1));
      drawFrame();
    });
  }
  if (slider) {
    slider.addEventListener("input", function () {
      offsetHours = Number(slider.value) || 0;
      drawFrame();
    });
  }
  if (speedBtn) {
    speedBtn.addEventListener("click", function () {
      speedMult = speedMult === 1 ? 3 : (speedMult === 3 ? 6 : (speedMult === 6 ? 12 : 1));
      speedBtn.textContent = speedMult + "x";
    });
  }
  if (ensBtn) {
    ensBtn.addEventListener("click", function () {
      showEnsemble = !showEnsemble;
      ensBtn.textContent = "Ensemble: " + (showEnsemble ? "ON" : "OFF");
      drawFrame();
    });
  }
  if (coneBtn) {
    coneBtn.addEventListener("click", function () {
      useGcsCone = !useGcsCone;
      coneBtn.textContent = "Front: " + (useGcsCone ? "GCS Cone" : "Arc");
      drawFrame();
    });
  }
  if (spiralsBtn) {
    spiralsBtn.addEventListener("click", function () {
      showSpirals = !showSpirals;
      spiralsBtn.textContent = "Spirals: " + (showSpirals ? "ON" : "OFF");
      drawFrame();
    });
  }
  if (soloBtn) {
    soloBtn.addEventListener("click", function () {
      earthOnly = !earthOnly;
      soloBtn.textContent = "CMEs: " + (earthOnly ? "Earth-Only" : "All");
      drawFrame();
    });
  }

  window.addEventListener("resize", drawFrame);
  window.addEventListener("smc-layout-changed", function () {
    window.setTimeout(drawFrame, 40);
  });

  drawFrame();
  window.requestAnimationFrame(step);
})();
