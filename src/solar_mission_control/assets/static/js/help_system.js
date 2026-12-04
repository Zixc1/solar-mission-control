/* Section Scientific Help System: brief hover popover (#help-tooltip) + detailed scientific modal (#help-modal). */
(function () {
  "use strict";
  if (typeof document === "undefined" || typeof window === "undefined") return;

  const HELP_KB = {
    kpi_ribbon: {
      title: "Live Space Weather Telemetry Ribbon & Forecast Strip",
      brief: "Real-time summary of solar flares, proton flux, Kp/Dst geomagnetic state, L1 solar wind, active alerts, and Earth-directed CME ETAs.",
      overview: "Consolidates key operational observables from GOES-16/18, DSCOVR/ACE at L1, GFZ/NOAA Kp, and Kyoto WDC Dst into one rapid triage header.",
      physics: [
        "Soft X-ray classification (A/B/C/M/X) tracks the 0.1-0.8 nm channel irradiance from GOES XRS.",
        "IMF Bz (GSM) controls magnetic reconnection rate along Earth's dayside magnetopause; sustained southward Bz (Bz < 0 nT) injects energy into the magnetosphere.",
        "Active Alerts tallies recent NOAA/DONKI solar flares, coronal mass ejections, radio bursts, and operational advisories."
      ],
      thresholds: [
        ["GOES X-Ray", "C (<1e-5 W/m^2)", "M1-M9 (1e-5..1e-4)", "X1+ (>=1e-4 W/m^2)"],
        ["Protons >=10 MeV", "<10 pfu (Quiet)", "10-100 pfu (S1 Minor)", ">=1000 pfu (S3+ Strong)"],
        ["Planetary Kp / Dst", "Kp < 4, Dst > -30 nT", "Kp 5-6 (G1-G2)", "Kp >= 7, Dst <= -100 nT"]
      ],
      sources: "NOAA SWPC GOES XRS & SEPS, DSCOVR/ACE RTSW, NOAA Kp, WDC Kyoto Dst, NASA CCMC DONKI."
    },
    risk_monitor: {
      title: "Live Operational Risk Monitor (Composite Index)",
      brief: "Weighted 0-100 mission risk score combining X-ray, proton, geomagnetic, solar wind, and forecast components with fail-closed NaN handling.",
      overview: "Computes an unweighted & domain-weighted composite risk index [0-100]. Required inputs (X-ray, protons, solar wind speed/Bz, Kp) must be valid and fresh; if missing, the score stays UNAVAILABLE rather than defaulting to zero.",
      physics: [
        "Weighted Blend: 80% Observations (0.25*X-ray + 0.20*Protons + 0.30*Geomagnetic + 0.25*Solar Wind) + 20% Short-Horizon Forecast (peak Kp & flare probabilities).",
        "X-Ray (25%): clamp((log10(flux_0.1_0.8nm) + 7.2) * 24, 0, 100); Protons (20%): 5 if <1 pfu else clamp(20*log10(flux) + 15, 5, 100).",
        "Geomagnetic (30%): (Kp / 9) * 100; Solar Wind (25%): min(50, max(0, (V - 350)/11)) + min(50, max(0, -Bz*2.5)).",
        "Fail-Closed Guarantee: Any missing/stale required input (TTL: 60m X-ray/Protons/Wind, 7h Kp) sets Assessment = UNAVAILABLE so an outage is never misread as NOMINAL."
      ],
      thresholds: [
        ["0 - 19", "NOMINAL", "Routine operations across HF comms, GNSS, and LEO/GEO assets"],
        ["20 - 39", "ELEVATED", "Minor HF/polar-cap degradation or high-latitude auroral enhancements"],
        ["40 - 59", "MODERATE", "G1-G2 storming possible; monitor LEO drag & GEO charging"],
        ["60 - 79", "HIGH", "R2-R3 / S2+ / G3 conditions; aviation polar routing & power grid reactive alerts"],
        ["80 - 100", "SEVERE", "Extreme R4-R5 / G4-G5 event; spacecraft safing and utility mitigation recommended"]
      ],
      sources: "Solar Mission Control Risk Engine v6.0 fed by NOAA SWPC primary & RTSW streams."
    },
    alerts_feed: {
      title: "Categorized Alerts & Event Feed",
      brief: "Unified chronological feed of GOES/DONKI solar flares, Type II/III/IV radio bursts, SWPC bulletins, CME launches, and operational incidents.",
      overview: "Aggregates NASA DONKI flare/CME/SEP/MPC/RBE notifications alongside active and recent 72h NOAA SWPC alerts, watches, and warnings.",
      physics: [
        "Type II Radio Bursts indicate MHD shock waves driven by fast CMEs through the corona (~500-2500 km/s).",
        "Type III Radio Bursts trace relativistic electron beams streaming along open magnetic field lines during impulsive flares.",
        "Type IV Radio Continua track trapped energetic electrons in post-eruption coronal loops and magnetic clouds."
      ],
      thresholds: [
        ["Amber Card", "C-Class / Advisory", "Routine eruptive monitoring or G1/R1 watch"],
        ["Orange Card", "M-Class / Radio Burst / Watch", "R2 radio blackout or Earth-directed CME screening active"],
        ["Crimson Card", "X-Class / S3+ / G3+ Warning", "Immediate high-energy flare, SEP storm, or major geomagnetic storm"]
      ],
      sources: "NASA CCMC DONKI (FLR, CME, GST, IPS, SEP, MPC, RBE, HSS) & NOAA SWPC Alerts JSON."
    },
    provenance: {
      title: "Operational Provenance & Completeness Ledger",
      brief: "Audit trail of active L1 spacecraft selection, feed completeness, DONKI availability, and immutable configuration hash.",
      overview: "Tracks exact data lineage for reproducibility. L1 primary spacecraft selection balances freshness, completeness, and inter-spacecraft consensus.",
      physics: [
        "DSCOVR and ACE orbit the Sun-Earth L1 Lagrange point (~1.5 million km sunward), providing ~15-60 minutes of geomagnetic lead time before plasma strikes Earth.",
        "When DSCOVR and ACE diverge significantly, consensus checks isolate plasma drop-outs or instrument glitches before risk scoring or nowcasting."
      ],
      thresholds: [
        ["Assessment VALID", "All required feeds present & within freshness TTL", "Composite score emitted"],
        ["DEGRADED / PARTIAL", "Required or DONKI feeds stale/missing", "Risk marked UNAVAILABLE; zero coercion strictly blocked"]
      ],
      sources: "Solar Mission Control Provenance Engine, SHA-256 Snapshot Store & Config Manifest."
    },
    observed_conditions: {
      title: "1. Observed Conditions & Sensor Provenance",
      brief: "Latest calibrated measurements across GOES X-ray/protons, L1 solar wind plasma/IMF, Planetary Kp, and context-only Kyoto Dst.",
      overview: "Each card reports the latest finite measurement, coordinate frame (e.g., GSM vs RTN), observation age, and despiking flags without concealing data gaps.",
      physics: [
        "IMF Bz (GSM): Z-component in Geocentric Solar Magnetospheric coordinates; anti-parallel (negative/southward) orientation maximizes Dungey-cycle reconnection.",
        "Kyoto Dst (Disturbance Storm Time): Equatorial ring-current depression in nT from four low-latitude magnetometers (kept context-only so Dst gaps do not invalidate risk).",
        "Despike Repair: Single-point non-physical spikes are repaired using MAD/median filtering and explicitly tagged DESPIKED:<field>."
      ],
      thresholds: [
        ["X-Ray Flux", "B/C quiet; M >= 1e-5; X >= 1e-4 W/m^2", "R1-R5 NOAA Radio Blackout Scale"],
        ["Proton >=10 MeV", ">= 10 pfu S1 .. >= 10^5 pfu S5", "Polar HF absorption & spacecraft upsets"],
        ["Kp Index", "0-4 Quiet/Active; 5-9 G1-G5 Storm", "3-hour quasi-logarithmic mid-latitude range"]
      ],
      sources: "NOAA SWPC primary/secondary GOES, DSCOVR, ACE, GFZ/NOAA Kp, Kyoto WDC."
    },
    forecast_outlook: {
      title: "2. Forecast Outlook, 24h Live Stream & 48h Timeline",
      brief: "NOAA 3-day SWPC outlook, 1-6h Dst nowcast ensemble, hoverable 24h L1 stream, reconstructed risk timeline, geomagnetic & auroral plots.",
      overview: "Combines official SWPC 3-day probabilities and Kp outlook with a 1-6h Dst linear/ensemble nowcast and hourly historical + 48h forecast risk reconstruction.",
      physics: [
        "Ensemble Spread indicates member disagreement across L1-driven Dst predictors (diagnostic uncertainty, not a calibrated Gaussian confidence interval).",
        "Interactive Curves: Hover any curve to inspect exact UTC values; drag horizontally to zoom into flare peaks or shock arrivals; double-click to reset.",
        "Geomagnetic Kp colors map directly to NOAA G1-G5 levels; Kyoto Dst plot marks -30, -50 (moderate), -100 (intense), and -250 nT (superstorm) levels."
      ],
      thresholds: [
        ["Dst > -30 nT", "Quiet / unsettled", "Normal magnetospheric convection"],
        ["-50 to -100 nT", "Moderate storm (G1-G2)", "Substorm injections & mid-latitude aurora possible"],
        ["<= -100 / -250 nT", "Intense / Superstorm (G3-G5)", "Severe ring current buildup & GIC risk"]
      ],
      sources: "NOAA SWPC 3-Day Forecast & Kp Forecast, Operational Nowcast Ensemble, Kyoto WDC."
    },
    diagnostics: {
      title: "5. Experimental Diagnostics & Science Context",
      brief: "Real-time magnetopause standoff, auroral boundary, Newell/Akasofu/Boyle coupling, L1 shocks, storm analogs & 9-system impact matrix.",
      overview: "Provides physical context models derived from live L1 telemetry without altering the deterministic operational risk weights.",
      physics: [
        "Shue et al. (1998) Magnetopause Standoff: r0 = (10.22 + 1.29*tanh(0.184*(Bz + 8.14))) * Pdyn^(-1/6.6) Earth radii. Values <= 6.6 R_E imply compression inside geostationary orbit.",
        "Newell Coupling (dPhi_MP/dt): v^(4/3) * Bt^(2/3) * sin^(8/3)(theta_c/2), where theta_c = atan2(By, Bz) is IMF clock angle (long-term mean ~4421).",
        "Akasofu Epsilon: E_A = (4*pi/mu0) * v * B^2 * sin^4(theta_c/2) * l0^2 in GW (~10^3 GW during major storms).",
        "Rankine-Hugoniot L1 Shock Screening checks abrupt jumps in speed, proton density compression (n2/n1), |B| compression (B2/B1), and magnetic coplanarity theta_Bn."
      ],
      thresholds: [
        ["r0 <= 6.6 R_E", "Geosynchronous Compression", "GEO satellites directly exposed to magnetosheath solar wind"],
        ["Boyle Potential > 100 kV", "Strong Cross-Polar Cap Drop", "Enhanced ionospheric convection & Joule heating"],
        ["Shock Speed Jump >= 25 km/s", "Interplanetary Shock Candidate", "Sudden Impulse / SSC expected upon Earth impact"]
      ],
      sources: "L1 RTSW (DSCOVR/ACE), Historical Storm Catalog, STEREO-A ephemeris geometry."
    },
    solar_wind: {
      title: "L1 Solar Wind Fleet Cross-Validation & 5-Panel Stack",
      brief: "Cross-spacecraft agreement between DSCOVR and ACE at L1 alongside synchronized hoverable Speed, Density, Log Temp, IMF & Newell curves.",
      overview: "Verifies physical consistency across independent L1 monitors and presents the full 5-panel solar wind plasma + IMF stack.",
      physics: [
        "Coronal Mass Ejections (CME/ICME): Elevated |B|, smooth rotation of Bz (magnetic cloud), unusually low proton temperature T_p, and bidirectional plasma waves.",
        "High-Speed Streams (CH HSS): Density compression ridge followed by fast (>550 km/s), hot solar wind and Alfvenic Bz fluctuations from equatorial coronal holes.",
        "Hovering any panel in the 5-panel interactive stack moves a synchronized vertical crosshair across Speed, n_p, log(T_p), IMF |B|/Bz, and Newell coupling simultaneously."
      ],
      thresholds: [
        ["v >= 500 / 600 km/s", "Enhanced / High-Speed Stream", "Long-duration substorm activity under negative Bz"],
        ["n_p >= 15 cm^-3", "Plasma Compression Sheath", "Elevated dynamic pressure P_dyn = m_p * n_p * v^2"],
        ["Bz <= -10 nT sustained", "Strong Geoeffective IMF", "Rapid ring current energization & G2-G4 storm potential"]
      ],
      sources: "NOAA SWPC DSCOVR & ACE Real-Time Solar Wind (RTSW) 1-minute feeds."
    },
    events: {
      title: "3. Recent Solar Events, Active Regions & CME Kinematics",
      brief: "72h NASA DONKI flares & CMEs, NOAA active-region flare probabilities, DBM transit modeling, geometry-based CME speed estimates & F10.7 solar cycle.",
      overview: "Tracks eruptive activity from sunspot active regions (magnetic classes alpha/beta/gamma/delta) through coronal liftoff and heliospheric drag propagation.",
      physics: [
        "Drag-Based Model (DBM, Vrsnak et al. 2013): CME deceleration/acceleration against ambient solar wind w = 400 km/s gives screening arrival ETA and +/- uncertainty window.",
        "Geometry-based speed estimate applies single-viewpoint cone/projection screening using source longitude and STEREO-A separation angle to approximate projection bias (not multi-spacecraft stereoscopic 3D reconstruction).",
        "F10.7 cm Radio Flux (2800 MHz, in sfu = 10^-22 W m^-2 Hz^-1) + 13-month smooth benchmarks Solar Cycle progression and thermospheric EUV heating."
      ],
      thresholds: [
        ["Delta/Beta-Gamma-Delta AR", "Complex Magnetic Inversion", "Elevated M- and X-class flare probability over next 24h"],
        ["CME POS Speed >= 750 km/s", "Shock-Driving Regime", "Capable of driving SEP storms and strong geomagnetic Sudden Commencements"],
        ["F10.7 > 180 sfu", "High Solar Cycle Flux", "Increased LEO thermospheric drag and satellite orbit decay"]
      ],
      sources: "NASA CCMC DONKI, NOAA SRS/Flare Probabilities, Dominion/Penticton F10.7 cm Flux."
    },
    incidents: {
      title: "Active Alert Incidents & NOAA SWPC Advisories",
      brief: "Stateful incident lifecycle (OPEN/UPDATED/RESOLVED) paired with official live NOAA Space Weather Prediction Center bulletins.",
      overview: "Separates persistent incident tracking (fingerprinted to avoid duplicate alert fatigue) from incoming external NOAA SWPC warnings and watches.",
      physics: [
        "Operational incident severity distinguishes SCIENTIFIC severity (R/S/G storm impact) from DATA_QUALITY severity (stale feeds, L1 divergence).",
        "Inspect SWPC bulletin valid-until timestamps and serial codes alongside local incident telemetry before executing mitigation."
      ],
      thresholds: [
        ["WARNING", "Imminent or Ongoing Event", "Detected in solar wind at L1 or confirmed in GOES/magnetometers"],
        ["WATCH", "Predicted Conditions (1-3 Days)", "Usually driven by modeled Earth-directed CME arrival or coronal hole HSS"],
        ["ALERT", "Threshold Crossed", "Issued upon exceeding K>=4/5/6/7, >=10 MeV proton >=10 pfu, or Type II/IV radio event"]
      ],
      sources: "Solar Mission Control Incident Manager & NOAA SWPC Alerts JSON."
    },
    imagery: {
      title: "4. Solar Disc, Corona & SunPy Observatory Imagery",
      brief: "Multi-wavelength SDO/AIA EUV, HMI magnetograms, SOHO/LASCO coronagraphs, STEREO-A & OVATION aurora with automatic NASA SDO Direct fallback.",
      overview: "Acquires science-grade FITS products via SunPy Fido/VSO/JSOC when reachable; automatically switches to NASA SDO GSFC direct mirrors if VSO/JSOC FITS times out or yields blank imagery.",
      physics: [
        "AIA 193 A (Fe XII/XXIV, ~1.2 MK & ~20 MK flare plasma): Highlights dark coronal holes (fast solar wind sources) and bright active-region loops.",
        "AIA 171 A (Fe IX, ~0.6 MK): Resolves fine quiet coronal loops and fan structures anchored in sunspots.",
        "AIA 304 A (He II, ~0.05 MK chromosphere): Captures erupting magnetic filaments and prominences at CME liftoff.",
        "AIA 131 A (Fe VIII/XXI, ~10 MK): Isolates super-hot flare reconnection arcades during M/X eruptions.",
        "HMI Magnetogram & LASCO C2/C3: Photospheric polarity inversion lines (flare triggers) and 2-30 R_S white-light CME halos."
      ],
      thresholds: [
        ["SUNPY FITS", "Reprojected FITS via SunPy Map", "Original 16-bit science dynamic range with helioprojective grid"],
        ["SDO DIRECT", "NASA GSFC Official Latest Plate", "Activated automatically as zero-gap fallback whenever VSO/JSOC fails"],
        ["QUICKLOOK", "SOHO / STEREO / OVATION / SWPC", "Official near-real-time observatory browse plates (context-only)"]
      ],
      sources: "SunPy Fido (VSO/JSOC), NASA SDO GSFC Direct, ESA/NASA SOHO, STEREO-A, NOAA SWPC OVATION."
    },
    data_health: {
      title: "6. Data Freshness & Availability Ledger",
      brief: "Per-feed acquisition diagnostics showing provider, quality status, valid vs invalid sample counts, retrieval time, and errors.",
      overview: "Documents every HTTP/FITS ingestion call so operators can immediately verify telemetry freshness, rate limits, or upstream outages.",
      physics: [
        "No Zero-Coercion Policy: Dropped packets or JSON errors increment invalid counts and transition feeds to UNAVAILABLE/STALE rather than substituting 0.0."
      ],
      thresholds: [
        ["VALID", "Fresh & finite within TTL", "Used for risk calculation and plotting"],
        ["STALE / UNAVAILABLE", "Age exceeded TTL or HTTP failure", "Excluded cleanly; flagged in quality banner"]
      ],
      sources: "Solar Mission Control Acquisition Cycle & Provider Health Tracker."
    },
    report_download: {
      title: "Comprehensive PDF & Machine-Readable Artifact Export",
      brief: "Download the multi-page scientific PDF dossier, raw ReportSnapshot JSON, interactive Plotly timeline, and full text report.",
      overview: "Every artifact on this page is generated deterministically from a single immutable ReportSnapshot, ensuring identical numbers across PDF, HTML, and JSON.",
      physics: [
        "Static Pages export runs cleanly without database secrets (.db/.sqlite/.fits artifacts strictly excluded) so the public dashboard remains safe and auditable."
      ],
      sources: "ReportLab PDF Builder, SnapshotStore Atomic Publisher."
    },
    full_report: {
      title: "7. Full 14-Section Operational Text Report",
      brief: "Complete archival plain-text operations report matching the PDF contents, methodology notes, and advisories.",
      overview: "Suitable for automated log ingestion, operational handover briefs, email distribution, and reproducible archival verification.",
      sources: "Solar Mission Control Text Report Renderer."
    }
  };

  const tooltip = document.getElementById("help-tooltip");
  const tooltipTitle = document.getElementById("help-tooltip-title");
  const tooltipBrief = document.getElementById("help-tooltip-brief");
  const modal = document.getElementById("help-modal");
  const modalTitle = document.getElementById("help-modal-title");
  const modalSubtitle = document.getElementById("help-modal-subtitle");
  const modalBody = document.getElementById("help-modal-body");
  const modalClose = document.getElementById("help-modal-close");

  let activeBtn = null;
  let lastTrigger = null;

  function escapeHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function showTooltip(btn) {
    if (!tooltip || !btn) return;
    const info = HELP_KB[btn.dataset.helpKey];
    if (!info) return;
    activeBtn = btn;
    if (tooltipTitle) tooltipTitle.textContent = info.title;
    if (tooltipBrief) tooltipBrief.textContent = info.brief;
    tooltip.hidden = false;

    const r = btn.getBoundingClientRect();
    const tw = Math.min(340, Math.max(220, tooltip.offsetWidth || 300));
    const th = tooltip.offsetHeight || 110;
    let left = r.left + r.width / 2 - tw / 2;
    let top = r.bottom + 8;
    if (left + tw > window.innerWidth - 10) left = window.innerWidth - tw - 10;
    if (left < 10) left = 10;
    if (top + th > window.innerHeight - 10) top = Math.max(10, r.top - th - 8);
    tooltip.style.left = left + "px";
    tooltip.style.top = top + "px";
  }

  function hideTooltip() {
    if (tooltip) tooltip.hidden = true;
    activeBtn = null;
  }

  function openModal(btn) {
    if (!modal || !btn) return;
    const info = HELP_KB[btn.dataset.helpKey];
    if (!info) return;
    hideTooltip();
    lastTrigger = btn;
    if (modalTitle) modalTitle.textContent = info.title;
    if (modalSubtitle) modalSubtitle.textContent = info.brief;

    if (modalBody) {
      let html = '<div class="help-block"><h4>Operational Summary</h4><p>' + escapeHtml(info.overview) + "</p></div>";
      if (Array.isArray(info.physics) && info.physics.length) {
        html += '<div class="help-block"><h4>Scientific Basis &amp; Physical Equations</h4><ul class="help-list">';
        info.physics.forEach(function (pt) {
          html += "<li>" + escapeHtml(pt) + "</li>";
        });
        html += "</ul></div>";
      }
      if (Array.isArray(info.thresholds) && info.thresholds.length) {
        html += '<div class="help-block"><h4>Operational Regimes &amp; Thresholds</h4><div class="table-wrap"><table class="events-table"><tbody>';
        info.thresholds.forEach(function (row) {
          html += "<tr><td><strong>" + escapeHtml(row[0]) + "</strong></td><td>" + escapeHtml(row[1]) + "</td><td>" + escapeHtml(row[2] || "") + "</td></tr>";
        });
        html += "</tbody></table></div></div>";
      }
      if (info.sources) {
        html += '<div class="help-block"><h4>Primary Data Sources</h4><p class="muted">' + escapeHtml(info.sources) + "</p></div>";
      }
      modalBody.innerHTML = html;
    }

    modal.classList.add("open");
    modal.setAttribute("aria-hidden", "false");
    if (modalClose) modalClose.focus();
  }

  function closeModal() {
    if (!modal || !modal.classList.contains("open")) return;
    modal.classList.remove("open");
    modal.setAttribute("aria-hidden", "true");
    if (lastTrigger && typeof lastTrigger.focus === "function") lastTrigger.focus();
  }

  document.querySelectorAll(".help-icon-btn[data-help-key]").forEach(function (btn) {
    btn.addEventListener("mouseenter", function () { showTooltip(btn); });
    btn.addEventListener("focus", function () { showTooltip(btn); });
    btn.addEventListener("mouseleave", function () { if (activeBtn === btn) hideTooltip(); });
    btn.addEventListener("blur", function () { if (activeBtn === btn) hideTooltip(); });
    btn.addEventListener("click", function (ev) {
      ev.stopPropagation();
      openModal(btn);
    });
  });

  if (modalClose) modalClose.addEventListener("click", closeModal);
  if (modal) modal.addEventListener("click", function (ev) { if (ev.target === modal) closeModal(); });
  document.addEventListener("keydown", function (ev) { if (ev.key === "Escape") closeModal(); });
  window.addEventListener("scroll", hideTooltip, { passive: true });
})();
