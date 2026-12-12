/* Top-View Heliocentric Ecliptic + Side-View Meridional CME Animator (DBM Ensemble + HUXt Ambient Wind + Solar-MACH Connectivity).
 * HUXt reduced-physics upwind solar wind & ConeCME formulation: Barnard & Owens (2022), Front. Phys. 10:1005621 (Univ. of Reading, MIT).
 * Solar-MACH Parker-spiral magnetic connectivity: Gieseler et al. (2023), Front. Astron. Space Sci. 9:1058810 (BSD-3-Clause) & PyHC.
 * Ensemble & rounded GCS/cone front visualization inspired by CME-Forge (Talwinder Singh, MIT) & NOAA PyCAT. */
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
  const slider = document.getElementById("ecliptic-slider");
  const speedBtn = document.getElementById("ecliptic-speed-btn");
  const ensBtn = document.getElementById("ecliptic-ensemble-btn");
  const coneBtn = document.getElementById("ecliptic-cone-btn");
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
  const cmes = Array.isArray(payload.cmes) ? payload.cmes : [];

  let offsetHours = 0;
  let playing = true;
  let speedMult = 3;
  let showEnsemble = true;
  let useGcsCone = true;
  let lastFrameTs = null;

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
    // Rounded GCS / Bernoulli-lemniscate-style nose (cosine taper from apex to flanks)
    const steps = 22;
    for (let i = 0; i <= steps; i++) {
      const f = -1 + (2 * i) / steps;
      const a = centerAngRad + f * halfRad;
      const rMod = rPx * (0.78 + 0.22 * Math.cos(f * Math.PI * 0.5));
      ctx.lineTo(cx + rMod * Math.cos(a), cy - rMod * Math.sin(a));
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
      const rMod = rPx * (0.78 + 0.22 * Math.cos(f * Math.PI * 0.5));
      const px = cx + rMod * Math.cos(a);
      const py = cy - rMod * Math.sin(a);
      if (i === 0) ctx.moveTo(px, py);
      else ctx.lineTo(px, py);
    }
  }

  function drawFrame() {
    const rect = canvas.getBoundingClientRect();
    const cssW = Math.max(320, Math.round(rect.width || 880));
    const cssH = Math.max(280, Math.round(rect.height || 420));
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

    const splitSide = cssW >= 560;
    const eclW = splitSide ? Math.round(cssW * 0.65) : cssW;
    const cx = eclW * 0.48;
    const cy = cssH * 0.52;
    const maxAU = 1.32;
    const scalePx = Math.min(eclW * 0.41, cssH * 0.42) / maxAU;
    const simMs = refMs + offsetHours * 3600000;

    // 1. Ecliptic Polar AU Rings
    [0.5, 1.0, 1.25].forEach(function (au) {
      ctx.beginPath();
      ctx.arc(cx, cy, au * scalePx, 0, Math.PI * 2);
      ctx.strokeStyle = au === 1.0 ? "rgba(56, 189, 248, 0.36)" : "rgba(148, 163, 184, 0.16)";
      ctx.lineWidth = au === 1.0 ? 1.4 : 1;
      if (au !== 1.0) ctx.setLineDash([4, 4]);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = "#94a3b8";
      ctx.font = "10.5px ui-monospace, monospace";
      ctx.textAlign = "left";
      ctx.fillText(au.toFixed(au === 1.0 ? 1 : 2) + " AU", cx + 4, cy - au * scalePx + 12);
    });

    // Sun-Earth line
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(cx + 1.28 * scalePx, cy);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.20)";
    ctx.lineWidth = 1;
    ctx.stroke();

    // HUXt Parker spiral ambient wind streamlines (12 arms)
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

    // Active / recent CME cones via DBM R(t) + Uncertainty Ensemble Envelope
    let activeCount = 0;
    let earthHitCount = 0;
    const activeList = [];
    const placedLabels = [];
    cmes.forEach(function (cme) {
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
      if (isEarth && rFast >= 0.94 && rSlow <= 1.06) earthHitCount++;
      activeList.push({ cme: cme, rAU: rAU, rFast: rFast, rSlow: rSlow, lonRad: lonRad, latRad: latRad, halfRad: halfRad, isEarth: isEarth });

      // Shaded DBM uncertainty ensemble envelope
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
        ctx.fillStyle = isEarth ? "rgba(245, 158, 11, 0.18)" : "rgba(56, 189, 248, 0.14)";
        ctx.fill();
      }

      // Nominal CME cone
      traceConePath(ctx, cx, cy, rAU * scalePx, lonRad, halfRad, useGcsCone);
      ctx.fillStyle = isEarth ? "rgba(245, 158, 11, 0.14)" : "rgba(56, 189, 248, 0.09)";
      ctx.fill();

      traceConeFront(ctx, cx, cy, rAU * scalePx, lonRad, halfRad, useGcsCone);
      ctx.strokeStyle = isEarth ? "#f59e0b" : "#38bdf8";
      ctx.lineWidth = isEarth ? 2.4 : 1.7;
      ctx.stroke();

      const lx = cx + (rAU * scalePx + 8) * Math.cos(lonRad);
      let ly = cy - (rAU * scalePx + 8) * Math.sin(lonRad) + 3;
      const lAlign = Math.cos(lonRad) >= 0 ? "left" : "right";
      // Nudge vertically if colliding with Earth label or previously placed CME labels
      const exPos = cx + 1.0 * scalePx;
      if (Math.abs(lx - exPos) < 62 && Math.abs(ly - (cy + 18)) < 16) {
        ly = ly <= cy ? cy - 16 : cy + 32;
      }
      for (let attempt = 0; attempt < 4; attempt++) {
        const hit = placedLabels.some(function (pt) {
          return Math.abs(pt.x - lx) < 54 && Math.abs(pt.y - ly) < 13;
        });
        if (!hit) break;
        ly += attempt % 2 === 0 ? -14 : 14;
      }
      placedLabels.push({ x: lx, y: ly });
      drawLabelPill(ctx, Math.round(v0) + " km/s", lx, ly, lAlign, isEarth ? "#fde68a" : "#bae6fd");
    });

    // Sun & Earth & STEREO-A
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

    const ex = cx + 1.0 * scalePx;
    const ey = cy;
    if (earthHitCount > 0) {
      ctx.beginPath();
      ctx.arc(ex, ey, 14, 0, Math.PI * 2);
      ctx.strokeStyle = "#ef4444";
      ctx.lineWidth = 2;
      ctx.stroke();
    }
    ctx.fillStyle = "#38bdf8";
    ctx.beginPath();
    ctx.arc(ex, ey, 6, 0, Math.PI * 2);
    ctx.fill();
    drawLabelPill(ctx, "Earth", ex, ey + 18, "center", "#f8fafc");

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

      if (sc.id && sc.id !== "Earth" && sc.id !== "STEREO-A") {
        const bx = cx + rSc * scalePx * Math.cos(lonScRad);
        const by = cy - rSc * scalePx * Math.sin(lonScRad);
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.arc(bx, by, 3.8, 0, Math.PI * 2);
        ctx.fill();
        drawLabelPill(ctx, sc.id, bx + 6, by + 3, "left", col);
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

      // Ecliptic plane line
      ctx.strokeStyle = "rgba(148, 163, 184, 0.28)";
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.moveTo(mSunX, mSunY);
      ctx.lineTo(mSunX + 1.15 * mScale, mSunY);
      ctx.stroke();
      ctx.setLineDash([]);

      // 1 AU vertical arc + CMEs clipped inside meridional plot bounds so headers stay clean
      ctx.save();
      ctx.beginPath();
      ctx.rect(eclW + 2, 28, cssW - eclW - 4, cssH - 50);
      ctx.clip();

      ctx.strokeStyle = "rgba(56, 189, 248, 0.32)";
      ctx.beginPath();
      ctx.arc(mSunX, mSunY, 1.0 * mScale, -Math.PI * 0.42, Math.PI * 0.42);
      ctx.stroke();

      // Plot CMEs in N-S meridional projection (front hemisphere projection)
      activeList.forEach(function (item) {
        const rProj = item.rAU * Math.max(0.25, Math.cos(item.lonRad * 0.5));
        traceConePath(ctx, mSunX, mSunY, rProj * mScale, item.latRad, item.halfRad, useGcsCone);
        ctx.fillStyle = item.isEarth ? "rgba(245, 158, 11, 0.18)" : "rgba(56, 189, 248, 0.12)";
        ctx.fill();
        traceConeFront(ctx, mSunX, mSunY, rProj * mScale, item.latRad, item.halfRad, useGcsCone);
        ctx.strokeStyle = item.isEarth ? "#f59e0b" : "#38bdf8";
        ctx.lineWidth = 2;
        ctx.stroke();
      });

      // Sun & Earth on meridional plane
      ctx.fillStyle = "#fde047";
      ctx.beginPath();
      ctx.arc(mSunX, mSunY, 5.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#38bdf8";
      ctx.beginPath();
      ctx.arc(mSunX + 1.0 * mScale, mSunY, 5, 0, Math.PI * 2);
      ctx.fill();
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
    ctx.fillRect(10, 10, 224, 88);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.25)";
    ctx.strokeRect(10, 10, 224, 88);
    ctx.font = "10px ui-monospace, monospace";
    ctx.textAlign = "left";
    ctx.fillStyle = "#f59e0b";
    ctx.fillText("— Earth-directed CME (" + (useGcsCone ? "GCS Cone" : "Arc") + ")", 18, 27);
    ctx.fillStyle = "#38bdf8";
    ctx.fillText("— Off-Sun-Earth CME", 18, 43);
    ctx.fillStyle = "#94a3b8";
    ctx.fillText("Band: DBM uncertainty (" + (showEnsemble ? "ON" : "OFF") + ")", 18, 59);
    ctx.fillText("Spirals: HUXt wind (" + Math.round(ambientW) + " km/s)", 18, 75);
    ctx.fillStyle = "#c084fc";
    ctx.fillText("• STEREO-A (" + stereoLonDeg.toFixed(1) + "° HEE)", 18, 91);

    if (timeReadout) {
      const iso = new Date(simMs).toISOString().slice(0, 16).replace("T", " ") + " UTC";
      const sign = offsetHours >= 0 ? "+" : "";
      timeReadout.textContent = iso + " (" + sign + offsetHours.toFixed(1) + "h)";
    }
    if (statusLine) {
      statusLine.textContent = cmes.length
        ? activeCount + " CME(s) in inner heliosphere (<1.38 AU)" + (earthHitCount ? " · EARTH ENCOUNTER WINDOW" : "")
        : "No recent catalogued CMEs in lookback window — showing HUXt Parker spiral ambient flow.";
    }
  }

  function step(ts) {
    if (playing) {
      if (lastFrameTs !== null) {
        const dtSec = Math.min(0.1, Math.max(0, (ts - lastFrameTs) / 1000));
        offsetHours += dtSec * speedMult;
        if (offsetHours > 96) offsetHours = -48;
        if (slider) slider.value = String(offsetHours.toFixed(1));
      }
      lastFrameTs = ts;
      drawFrame();
      window.requestAnimationFrame(step);
    } else {
      lastFrameTs = null;
    }
  }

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
  if (slider) {
    slider.addEventListener("input", function () {
      offsetHours = Number(slider.value) || 0;
      drawFrame();
    });
  }
  if (speedBtn) {
    speedBtn.addEventListener("click", function () {
      speedMult = speedMult === 1 ? 3 : (speedMult === 3 ? 6 : 1);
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

  window.addEventListener("resize", drawFrame);
  window.addEventListener("smc-layout-changed", function () {
    window.setTimeout(drawFrame, 40);
  });

  drawFrame();
  window.requestAnimationFrame(step);
})();
