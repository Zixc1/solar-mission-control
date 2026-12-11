/* Top-View Heliocentric Ecliptic DBM CME Propagation & HUXt Ambient Wind Animator. */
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
  const cmes = Array.isArray(payload.cmes) ? payload.cmes : [];

  let offsetHours = 0;
  let playing = true;
  let speedMult = 3; // simulated hours per second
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

  function drawFrame() {
    const rect = canvas.getBoundingClientRect();
    const cssW = Math.max(320, Math.round(rect.width || 860));
    const cssH = Math.max(260, Math.round(rect.height || 400));
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    if (canvas.width !== Math.round(cssW * dpr) || canvas.height !== Math.round(cssH * dpr)) {
      canvas.width = Math.round(cssW * dpr);
      canvas.height = Math.round(cssH * dpr);
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    // Space background
    ctx.fillStyle = "#050b14";
    ctx.fillRect(0, 0, cssW, cssH);

    const cx = cssW * 0.47;
    const cy = cssH * 0.52;
    const maxAU = 1.32;
    const scalePx = Math.min(cssW * 0.41, cssH * 0.43) / maxAU;
    const simMs = refMs + offsetHours * 3600000;

    // Polar AU rings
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
    const rotPhase = ((offsetHours * 3600) * OMEGA_SOLAR);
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
      ctx.lineWidth = 1.25;
      ctx.stroke();
    }

    // Active / recent CME cones via DBM R(t)
    let activeCount = 0;
    let earthHitCount = 0;
    cmes.forEach(function (cme) {
      const t0Ms = Date.parse(cme.start_time || "");
      if (!Number.isFinite(t0Ms)) return;
      const dtH = (simMs - t0Ms) / 3600000;
      if (dtH < 0) return;
      const rAU = dbmRadiusAU(dtH, cme.v0_kms, ambientW, cme.gamma_km_inv);
      if (rAU > 1.38) return;
      activeCount++;

      const lonRad = ((Number(cme.longitude_deg) || 0) * Math.PI) / 180;
      const halfRad = (Math.max(10, Math.min(75, Number(cme.half_angle_deg) || 28)) * Math.PI) / 180;
      const isEarth = !!cme.is_earth_directed;
      if (isEarth && rAU >= 0.94 && rAU <= 1.06) earthHitCount++;

      // Cone sector
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.arc(cx, cy, rAU * scalePx, -(lonRad + halfRad), -(lonRad - halfRad));
      ctx.closePath();
      ctx.fillStyle = isEarth ? "rgba(245, 158, 11, 0.16)" : "rgba(56, 189, 248, 0.11)";
      ctx.fill();

      // Glowing CME leading edge arc
      ctx.beginPath();
      ctx.arc(cx, cy, rAU * scalePx, -(lonRad + halfRad), -(lonRad - halfRad));
      ctx.strokeStyle = isEarth ? "#f59e0b" : "#38bdf8";
      ctx.lineWidth = isEarth ? 2.6 : 1.8;
      ctx.stroke();

      // Label at CME nose
      const lx = cx + (rAU * scalePx + 8) * Math.cos(lonRad);
      const ly = cy - (rAU * scalePx + 8) * Math.sin(lonRad);
      ctx.fillStyle = isEarth ? "#fde68a" : "#bae6fd";
      ctx.font = "10px ui-monospace, monospace";
      ctx.textAlign = Math.cos(lonRad) >= 0 ? "left" : "right";
      ctx.fillText(Math.round(cme.v0_kms) + " km/s", lx, ly + 3);
    });

    // Sun at center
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

    // Earth at (1.0 AU, 0 deg)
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
    ctx.fillStyle = "#f8fafc";
    ctx.font = "bold 11px ui-monospace, monospace";
    ctx.textAlign = "left";
    ctx.fillText("Earth", ex + 10, ey + 4);

    // STEREO-A at (0.96 AU, stereoLonDeg)
    const stRad = (stereoLonDeg * Math.PI) / 180;
    const sx = cx + 0.96 * scalePx * Math.cos(stRad);
    const sy = cy - 0.96 * scalePx * Math.sin(stRad);
    ctx.fillStyle = "#c084fc";
    ctx.beginPath();
    ctx.arc(sx, sy, 4.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#e9d5ff";
    ctx.font = "10.5px ui-monospace, monospace";
    ctx.textAlign = "left";
    ctx.fillText("STEREO-A", sx + 8, sy + 3);

    // Legend box
    ctx.fillStyle = "rgba(15, 23, 42, 0.85)";
    ctx.fillRect(10, 10, 210, 74);
    ctx.strokeStyle = "rgba(148, 163, 184, 0.25)";
    ctx.strokeRect(10, 10, 210, 74);
    ctx.font = "10.5px ui-monospace, monospace";
    ctx.textAlign = "left";
    ctx.fillStyle = "#f59e0b";
    ctx.fillText("— Earth-directed CME (DBM)", 18, 28);
    ctx.fillStyle = "#38bdf8";
    ctx.fillText("— Off-Sun-Earth CME", 18, 45);
    ctx.fillStyle = "#94a3b8";
    ctx.fillText("Spirals: HUXt wind (" + Math.round(ambientW) + " km/s)", 18, 62);
    ctx.fillStyle = "#c084fc";
    ctx.fillText("• STEREO-A (" + stereoLonDeg.toFixed(1) + "° HEE)", 18, 77);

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

  window.addEventListener("resize", drawFrame);
  window.addEventListener("smc-layout-changed", function () {
    window.setTimeout(drawFrame, 40);
  });

  drawFrame();
  window.requestAnimationFrame(step);
})();
