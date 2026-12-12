# Solar Mission Control 6.2

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Docker Hub](https://img.shields.io/badge/docker-zixc1%2Fsolar--mission--control%3A6.2.0-2496ED?logo=docker&logoColor=white)](https://hub.docker.com/r/zixc1/solar-mission-control)
[![License: Proprietary](https://img.shields.io/badge/License-Proprietary-slate.svg)](LICENSE)
[![CSP Strict](https://img.shields.io/badge/CSP-script--src%20'self'-0ea5e9)](docs/security.md)

**Solar Mission Control 6.2** is an operational, fail-closed heliophysics and space-weather mission console engineered for real-time L1 solar-wind coupling diagnostics, multi-spacecraft CME kinematics, GOES X-ray/proton radiation monitoring, SDO/AIA & LASCO imagery synthesis, and deterministic sector risk assessment.

Built around strict data-contract validation, SQLite WAL persistence, verifiable forecast scoring, and a zero-inline-script HTML5/Canvas dashboard, it serves both live 24/7 operational deployments and reproducible offline storm-replay research.

---

## Core Operational Invariants

- **Fail-Closed Data Quality & Risk Semantics**: Every ingestion cycle evaluates explicit freshness SLAs (e.g., `kp` 25,200 s) and finite-value bounds. When mandatory telemetry is missing, stale, or invalid, the composite risk assessment is deterministically marked **`UNAVAILABLE`** (`N/A`) rather than fabricating an interpolated score ([Missing Data Policy](docs/missing_data_policy.md), [Risk Methodology](docs/risk_methodology.md)).
- **Immutable Provenance & Reproducibility**: Every snapshot, forecast, alert, and diagnostic figure is stamped with source attribution, schema version, and UTC timestamps backed by formal JSON Schemas ([Data Contracts](docs/data_contracts.md), [Provenance](docs/provenance.md)).
- **Strict Content Security Policy (CSP)**: Generated dashboards enforce `script-src 'self'` with zero inline executable `<script>` blocks and zero `on*=` event handlers ([Security Model](docs/security.md)).
- **Operational vs. Experimental Separation**: Verified NOAA/NASA operational metrics are cleanly isolated from experimental diagnostics ([Experimental Diagnostics](docs/experimental_diagnostics.md)).
- **v6.1 Operational Reliability Qualification**: Verified via sustained soak testing, resource/latency budgets, real subprocess kill-recovery exercises, backup/restore replay parity, package-vs-standalone parity, and cross-surface publication ID consistency ([Operational Acceptance Report](docs/operational_acceptance_v6_1.md), `python tools/run_v61_qualification.py`).
- **v6.2 Forecast Value & Model Cards**: Prospective shadow evaluation on the frozen 720 h untouched holdout ([Frozen Dataset](datasets/v6_2_eval/README.md), [Forecast Value Report](docs/forecast_value_v6_2.md), [Model Cards](model_registry/README.md), `python tools/run_v62_forecast_evaluation.py`).

---

## Multi-Spacecraft Telemetry & Imagery Sources

| Domain | Primary Sources & Instruments | Cadence / Role |
| :--- | :--- | :--- |
| **L1 Solar Wind & IMF** | NOAA SWPC RTSW (DSCOVR / ACE MAG & SWEPAM) | 1–5 min plasma ($V, n_p, T_p$) & IMF ($B_t, B_z$) |
| **Geomagnetic Indices** | NOAA SWPC Planetary $K_p$ (observed & 3-day forecast), Kyoto/GFZ $D_{st}$ | 3-hour synoptic $K_p$, hourly ring-current $D_{st}$ |
| **Solar X-Ray, SUVI & Protons** | GOES-16 / GOES-18 XRS (0.1–0.8 nm, 0.05–0.4 nm), SUVI (195 Å, 304 Å) & SGPS ($\ge 10, 50, 100$ MeV) | 1–5 min flare classification (R-scale), isothermal flare $T$/$EM$, EUV imagery & SEP flux (S-scale) |
| **Solar Radio & Regions** | Penticton / SWPC $F_{10.7}$ cm flux, NOAA SRS Active Regions & SWPC Type-II/III Radio Alerts | Daily solar cycle proxy, M/X flare probabilities & CME shock / SEP early-warning triggers |
| **CMEs & Alerts** | NASA DONKI (`CME`, `CMEAnalysis`, `GST`, `IPS`) & SWPC JSON Alerts | Real-time ENLIL cone kinematics, arrival windows & 10 h auto-expiration of passed events |
| **Solar Imagery** | SunPy FIDO/VSO/SOAR + JSOC (SHARP, cutouts) + Helioviewer JP2 (`glymur`) + NASA SDO / GOES SUVI Direct fallback (AIA 193/171/304/131 Å; HMI & `CEA`/`ARC` reprojections; LASCO C2/C3) | Multi-wavelength EUV, white-light coronagraph & active-region magnetic plates |
| **Optional Deep-Space** | Parker Solar Probe (PSP), Solar Orbiter (SolO MAG & EUI FSI 174/304 Å), STEREO-A, PROBA2/LYRA (with LYTAF filtering) | Geometric separation, inner-heliosphere & artifact-screened irradiance context |

---

## Heliophysics & Risk Methodology

All physical diagnostics are implemented as pure, unit-tested functions in `src/solar_mission_control/science/` and `src/solar_mission_control/risk/`.

### 1. Solar Wind–Magnetosphere Coupling (`science/coupling.py`)
- **Newell Coupling Function** (Newell et al., 2007):
  $$\frac{d\Phi_{MP}}{dt} = V^{4/3} \, B_T^{2/3} \, \sin^{8/3}\!\left(\frac{\theta_c}{2}\right), \qquad B_T = \sqrt{B_y^2 + B_z^2}, \qquad \theta_c = \operatorname{atan2}(B_y, B_z)$$
- **Solar Wind Dynamic Pressure**:
  $$P_{\text{dyn}} = 1.6726 \times 10^{-6} \, n_p \, V^2 \quad [\text{nPa}]$$
- **Dawn–Dusk Interplanetary Electric Field**:
  $$E_y = -V \cdot B_z \times 10^{-3} \quad [\text{mV/m}]$$
- **Boyle Polar Cap Potential** (Boyle et al., 1997):
  $$\Phi_{\text{Boyle}} = 10^{-4} V^2 + 11.7 \, B_T \sin^3\!\left(\frac{\theta_c}{2}\right) \quad [\text{kV}]$$
- **Akasofu Epsilon Parameter** (Perreault & Akasofu, 1978, with $l_0 = 7\,R_E$):
  $$\varepsilon = \frac{4\pi}{\mu_0} \, V \, B^2 \, l_0^2 \, \sin^4\!\left(\frac{\theta_c}{2}\right) \quad [\text{GW}]$$
- **Prolonged Southward IMF & Cumulative Energy Injection** (`science/coupling.py`, `nowcasting/features.py`):
  Tracks trailing 6 h / 12 h cumulative hours with $B_z < -5\ \text{nT}$ and $-10\ \text{nT}$, solar wind speed variability $\sigma_V$, and time-integrated $\int \varepsilon\,dt$ (GJ), $\int \text{Newell}\,dt$, and $\int E_y^+\,dt$ (also surfaced in the `dynamic_coupling_ridge` shadow candidate).

### 2. Magnetopause Standoff & Shock Coplanarity (`science/magnetopause.py`, `science/shock_analysis.py`)
- **Shue et al. (1998) Subsolar Magnetopause Standoff**:
  $$r_0 = \left(10.22 + 1.29 \tanh\!\left[0.184\,(B_z + 8.14)\right]\right) \, P_{\text{dyn}}^{-1/6.6} \quad [R_E]$$
  When $r_0 < 6.6\,R_E$, geostationary spacecraft risk magnetosheath crossing.
- **Rankine–Hugoniot Mixed-Mode Shock Coplanarity**:
  Computes shock normal $\hat{n}$ from upstream/downstream $\Delta \mathbf{B}$ and $\Delta \mathbf{V}$, shock angle $\theta_{Bn} = \arccos(|\hat{n}\cdot\hat{B}_u|)$, and Alfvén Mach number $M_A$.

### 3. CME Drag-Based Propagation & STEREO-A Geometry (`science/cme_transit.py`, `providers/stereo/geometry.py`)
- **Vršnak et al. (2013) Analytical Drag-Based Model (DBM)** from $r_0 = 21.5\,R_\odot$ to $1\,\text{AU}$ with ambient solar wind $w = 400\text{ km/s}$ and drag parameter $\gamma = 0.2 \times 10^{-7}\text{ km}^{-1}$:
  $$t_{\text{transit}} = \frac{e^{\gamma (1\,\text{AU} - r_0)} - 1}{\gamma \, (V_0 - w)} \quad (\text{and asymptotic limit for } V_0 \approx w)$$
- **STEREO-A Longitudinal Separation**: Tracked relative to Earth at $22.14^\circ/\text{yr}$ since the `2023-08-12` inferior conjunction.
- **Geometry-Based Speed Estimate**: Applies single-viewpoint cone/projection screening from source longitude and STEREO-A separation angle to approximate projection bias (explicitly **not** multi-spacecraft stereoscopic 3D reconstruction).

### 4. Auroral Boundary & Deterministic Sector Risk (`science/auroral_screening.py`, `risk/component_scores.py`)
- **Equatorward Auroral Boundary** (Starkov / Feldstein screening):
  $$\Lambda_{\text{eq}} = \max\!\left(42.0^\circ,\; 66.5^\circ - 2.2\,K_p\right)$$
- **Composite Operational Risk & NOAA R/S/G Scales**: Combines weighted domain scores (`X-Ray` 25%, `Protons` 20%, `Geomagnetic` 30%, `Solar Wind` 25%) into sector advisories for HF Radio, Satellite Operations, GPS/Navigation, Power Grid Systems, Polar Aviation, and Spacecraft Electronics—strictly returning `UNKNOWN` / `UNAVAILABLE` if any required input fails freshness or finiteness checks.

### 5. Magnetic Topology, Flare Diagnostics & Radio Triggers (Context & Shadow)
- **SDO/HMI SHARP Topology & PIL Mask (`providers/sunpy/sharp.py`)**: Extracts JSOC `MEANJZH` (current helicity), `MEANALP` (twist), `MEANSHR` (shear), `MEANGAM` (inclination), `R_VALUE`, and `ABSNJZH`, computes multi-record temporal evolution rates (`dMEANSHR/dt`, `dMEANGAM/dt`, flux-cancellation `dUSFLUX/dt`), and runs pure-NumPy Polarity Inversion Line (`|B| >= 150 G`) length, unsigned flux, and gradient diagnostics.
- **HMI Rigid-Carrington Reprojections (`providers/sunpy/hmi_reproject.py`)**: Reprojects cached full-disk HMI magnetograms into Carrington Cylindrical Equal-Area (`CEA`) maps and target-AR Postel (`ARC`) cutouts using `propagate_with_solar_surface(rotation_model="rigid")`.
- **GOES-XRS Flare Plasma $T$ & $EM$ (`providers/sunpy/goes_xrs.py`)**: Computes White et al. (2005) isothermal flare temperature ($\text{MK}$) and volume emission measure ($\text{cm}^{-3}$) via `sunkit_instruments.goes_xrs` during flare-level flux ($\ge \text{C1.0}$) and renders a 3-panel diagnostic plate.
- **Flare History & Type-II/III Triggers (`science/flare_history.py`, `providers/noaa/alerts.py`)**: Summarizes trailing 24h/72h C/M/X flare counts and Cumulative Flare Index, and flags NOAA SWPC Type-II (CME shock) and Type-III (SEP electron-beam early warning) radio bursts.
- **Dynamic Coupling Ridge Shadow Candidate (`nowcasting/ridge_model.py`, `shadow.py`)**: Prospective `dynamic_coupling_ridge` candidate incorporating prolonged southward $B_z$, cumulative coupling energy, and $\sigma_V$, gated by the v6.2 evaluation suite.

---

## Modernized Mission Console UI

- **13 Interactive HTML5 Canvas Plates (`interactive_charts.js`)**: Client-side pan/drag-to-zoom, hover crosshairs with live multi-series readouts, CSV export, PNG download/enlargement, and Interactive/Static PNG toggle across Geomagnetic $K_p$, Equatorward Auroral Boundary, 5-panel L1 Solar Wind & Newell Coupling Stack, GOES Soft X-Ray & Integral Proton Flux, Active-Region Flare Probabilities, DONKI CME Kinematics, CME Speed vs. Modeled Transit Time, and $F_{10.7}$ Radio Flux.
- **Sentrix-Inspired Bento Risk Monitor**: Circular composite hazard gauge, NOAA R/S/G scale cards, weighted domain progress bars, 24 h risk telemetry trace, and 6-sector operational impact pills.
- **Frosted-Glass Alerts & Event Feed**: Category tabs (`All`, `Flares`, `Radio & SWPC`, `CMEs`, `Incidents`), instant text search, severity-coded alert cards, word-boundary previews with expandable full-text `<details>` notes (no mid-word truncation), and automatic 10-hour expiration of passed events, bulletins, and CME arrivals.
- **Observatory Imagery Filters**: Filter chips across `SDO`, `LASCO`, `STEREO-A`, `Solar Orbiter`, `GOES SUVI`, `GOES T/EM`, `Aurora`, `Synoptic`, `LYRA`, and `PSP`.
- **Semantic Data Quality Banner**: Always-visible telemetry health indicator distinguishing `NOMINAL`, `DEGRADED`, and `UNAVAILABLE` states.

---

## System Architecture

```mermaid
flowchart LR
    Sources["NOAA SWPC / NASA DONKI / GOES / SDO"] --> Providers["Async Providers & Cache"]
    Providers --> Normalizer["Schema Validation & Quality Gate"]
    Normalizer --> Science["Heliophysics & Coupling Engine"]
    Science --> Risk["Fail-Closed Risk & Incident Engine"]
    Risk --> Store["SQLite WAL Store & Audit Log"]
    Store --> Publisher["Static Dashboard & JSON Artifacts"]
    Publisher --> UI["Mission Console UI (CSP Strict)"]
    Publisher --> Server["HTTP API & SSE Stream"]
```

---

## Quick Start & CLI Reference

### Installation

```bash
git clone https://github.com/Zixc1/solar-mission-control.git
cd solar-mission-control
python -m pip install -e ".[plotting,async,service,imagery]"
```

Copy and customize the example configuration if needed:

```bash
cp solar_mission_control.example.toml solar_mission_control.toml
```

### CLI Commands (`solar-mission-control` or `python -m solar_mission_control`)

| Command | Description |
| :--- | :--- |
| `health` | Run local environment, dependency, storage, and provider readiness checks |
| `quick` | Execute a fast single-cycle telemetry snapshot and print a concise summary |
| `report` | Generate a complete operational cycle, risk assessment, and HTML/JSON dashboard |
| `run` | Run continuous scheduled polling and publishing cycles |
| `serve` | Start the HTTP server (`--port 8080`, `--with-worker` for background polling) |
| `replay` | Deterministically replay historical or scenario telemetry (`--scenario`, `--policy`) |
| `simulate` | Run synthetic storm scenarios to test risk thresholds and alert escalation |
| `verify` | Score archived forecasts against observed outcomes (Brier, Skill, Reliability) |
| `backup` | Create a consistent SQLite WAL backup and artifact archive |
| `migrate` | Apply database schema migrations to the runtime SQLite store |

Common global flags: `--config <path>`, `--runtime-dir <dir>`, `--no-psp`, `--no-lyra`.

---

## Docker Hub & GitHub Pages Deployment

### Docker (`zixc1/solar-mission-control:6.2.0`)

```bash
docker pull zixc1/solar-mission-control:6.2.0
docker run -d --name smc -p 8080:8080 zixc1/solar-mission-control:6.2.0
```

Or build locally with Docker Compose:

```bash
docker compose -f deployment/compose.yaml up --build
```

The container runs as non-root user `smc`, includes `sunpy[image,map,net,timeseries,visualization]`, `sunkit-instruments`, `reproject`, `glymur`, and `libopenjp2-7` for SDO/JSOC FITS, GOES-XRS/SUVI, LYTAF, and Helioviewer JP2 imagery, and exposes the live dashboard and JSON/SSE endpoints on port `8080`.

### Static Site Export & Standalone Distribution

- **GitHub Pages Export**: `python tools/export_pages_site.py` packages the published dashboard, telemetry JSONs, and static assets into `_site/`.
- **Single-File / Standalone Build**: `python tools/build_standalone.py` and `python tools/validate_distribution.py` bundle and verify portable distribution artifacts.

---

## Testing, Schemas & Security

Run the full test suite, security CSP checks, and JSON Schema consistency verification:

```bash
python tools/generate_schemas.py --check
python -m compileall -q src tests tools
python -m unittest discover -s tests -t . -p "test_*.py"
python -m unittest discover -s tests/security -t . -p "test_*.py"
```

---

## Documentation, Schemas & Notebooks

### Engineering & Operations Docs
- [Architecture](docs/architecture.md) · [Configuration](docs/configuration.md) · [Operations Runbook](docs/operations_runbook.md)
- [Data Contracts](docs/data_contracts.md) · [Missing Data Policy](docs/missing_data_policy.md) · [Source Selection](docs/source_selection.md)
- [Risk Methodology](docs/risk_methodology.md) · [Forecast Target Semantics](docs/forecast_target_semantics.md) · [Verification Methodology](docs/verification_methodology.md)
- [Incident Lifecycle](docs/incident_lifecycle.md) · [Replay Guide](docs/replay.md) · [Provenance](docs/provenance.md)
- [API & SSE Reference](docs/api.md) · [Security Model](docs/security.md) · [Experimental Diagnostics](docs/experimental_diagnostics.md) · [2025–2026 Literature & Feature Roadmap](docs/scientific_references_2025_2026.md) · [Migration from v5.8](docs/migration_from_v58.md)

### JSON Schemas & Notebooks
- **Schemas (`schemas/`)**: [config](schemas/config.schema.json) · [snapshot](schemas/snapshot.schema.json) · [observation](schemas/observation.schema.json) · [forecast](schemas/forecast.schema.json) · [incident](schemas/incident.schema.json) · [stream_event](schemas/stream_event.schema.json) · [replay_manifest](schemas/replay_manifest.schema.json)
- **Notebooks (`notebooks/`)**: [Google Colab Quickstart](notebooks/SolarMissionControl_Colab.ipynb) · [Forecast Verification](notebooks/forecast_verification.ipynb) · [Replay Analysis](notebooks/replay_analysis.ipynb)

---

## Scientific References & Credits

### Credits & Attribution
- **Solar-MACH ([solar-mach.github.io](https://solar-mach.github.io/) · [jgieseler/solarmach](https://github.com/jgieseler/solarmach))**: Credit to **Jan Gieseler et al. (2023)** (*Frontiers in Astronomy and Space Sciences*, 9:1058810, [DOI: 10.3389/fspas.2022.1058810](https://doi.org/10.3389/fspas.2022.1058810), BSD-3-Clause) for the multi-spacecraft Parker-spiral magnetic footpoint and SEP connectivity screening across Earth, STEREO-A, Solar Orbiter, Parker Solar Probe, and BepiColombo.
- **PyHC Ecosystem ([heliopython.org/pyhc-docs](https://heliopython.org/pyhc-docs/))**: Built in alignment with the **Python in Heliophysics Community (PyHC)** standards alongside SunPy, `sunkit-instruments`, `PySPEDAS`, `cdflib`, HUXt, and Solar-MACH.
- **HUXt ([University-of-Reading-Space-Science/HUXt](https://github.com/University-of-Reading-Space-Science/HUXt))**: Credit to **Luke Barnard & Mathew Owens (2022)** (*Frontiers in Physics*, 10:1005621, [DOI: 10.3389/fphy.2022.1005621](https://www.frontiersin.org/journals/physics/articles/10.3389/fphy.2022.1005621/full), University of Reading Space Science, MIT-licensed) for the 1D/2D upwind inviscid-Burgers solar wind, residual coronal acceleration (`α=0.15`, `r_h=50 R_sun`), and `ConeCME` propagation formulation (`30 → 240 R_sun`).
- **CME-Forge ([talwindersinghphd/CME-Forge](https://github.com/talwindersinghphd/CME-Forge))**: Credit to **Dr. Talwinder Singh** ([@talwindersinghphd](https://github.com/talwindersinghphd), MIT-licensed, Copyright © 2026 Talwinder Singh) for inspiring Solar Mission Control's DBM uncertainty-ensemble envelope, N–S meridional CME slice, rounded GCS-style front rendering, and merged `LASCO C2+C3` NRGF composite coronagraph plate.
- **Upstream Scientific & Open-Source Foundations**:
  - **Johan von Forstner** (`gcs_python`, MIT © 2020) & **Thernisien** — Graduated Cylindrical Shell (GCS) flux-rope geometry.
  - **NOAA SWPC PyCAT** — Bernoulli-lemniscate CME cone geometry.
  - **Morgan, Habbal & Woo (2006)** (*Solar Physics*, 236, 263) — Normalizing Radial Graded Filter (NRGF) for coronagraph radial contrast enhancement.
- **Operational Dashboard UX Inspiration**: **APMSS Dark Operations**, **HamDash**, **Ohio EMA / ArcGIS Space Weather Dashboard**, **SpaceWeatherLive**, and **CME Tracker ([cmetracker.ai](https://www.cmetracker.ai/live))** (multi-view Ecliptic / Shue Magnetosphere / Time-Distance UX). All live telemetry and imagery are fetched directly from official public agencies (**NOAA SWPC**, **NASA DONKI / SDO / SOHO / STEREO**, **ESA Solar Orbiter / ROB**, **Kyoto WDC**, **USGS**).

### Literature References

1. Newell, P. T., Sotirelis, T., Liou, K., Meng, C.-I., & Rich, F. J. (2007). *A nearly universal solar wind-magnetosphere coupling function inferred from 10 magnetospheric state variables*. Journal of Geophysical Research: Space Physics, 112(A1).
2. Shue, J.-H., Song, P., Russell, C. T., Steinberg, J. T., Chao, J. K., Zastenker, G., et al. (1998). *Magnetopause location under extreme solar wind conditions*. Journal of Geophysical Research: Space Physics, 103(A8), 17691–17700.
3. Boyle, C. B., Reiff, P. H., & Hairston, M. R. (1997). *Empirical polar cap potentials*. Journal of Geophysical Research: Space Physics, 102(A1), 111–125.
4. Perreault, P., & Akasofu, S.-I. (1978). *A study of geomagnetic storms*. Geophysical Journal International, 54(3), 547–573.
5. Vršnak, B., Žic, T., Vrbanec, D., Temmer, M., Rollett, T., Möstl, C., et al. (2013). *Propagation of interplanetary coronal mass ejections: The drag-based model*. Solar Physics, 285(1–2), 295–315.
6. Starkov, G. V. (1994). *Mathematical model of the auroral boundaries*. Geomagnetism and Aeronomy, 34(3), 331–336.
7. White, S. M., Thomas, R. J., & Schwartz, R. A. (2005). *Updated expressions for determining temperatures and emission measures from GOES soft X-ray measurements*. Solar Physics, 227(2), 231–248.
8. Barnard, L., & Owens, M. (2022). *HUXt—An open source, computationally efficient reduced-physics solar wind model, written in Python*. Frontiers in Physics, 10, 1005621. https://doi.org/10.3389/fphy.2022.1005621
9. Owens, M. J., Lang, M., Barnard, L., Riley, P., Ben-Nun, M., Scott, C. J., et al. (2020). *A computationally efficient, time-dependent model of the solar wind for use as a surrogate to three-dimensional numerical magnetohydrodynamic simulations*. Solar Physics, 295(3), 43.
10. Riley, P., & Lionello, R. (2011). *Mapping solar wind streams from the Sun to 1 AU: A comparison of techniques*. Solar Physics, 270(2), 575–592.
11. Gieseler, J., Dresing, N., Palmroos, C., von Forstner, J. L. F., Price, D. J., Vainio, R., et al. (2023). *Solar-MACH: An open-source tool to analyze solar magnetic connection configurations*. Frontiers in Astronomy and Space Sciences, 9, 1058810. https://doi.org/10.3389/fspas.2022.1058810
12. **2025–2026 Literature Catalog**: See [2025–2026 Space Weather Literature & Feature Roadmap](docs/scientific_references_2025_2026.md) for recent flare topology (SHARP/PIL, winding/helicity), halo-CME, SEP (Type-III/SEPNET), and geomagnetic-storm (prolonged southward IMF, HELIOSICA, upstream SolO) references.

---

## Advisory Disclaimer & License

> **Operational Notice**: Solar Mission Control 6.2 is a research and situational-awareness engineering platform. Official space-weather watches, warnings, and alerts are issued exclusively by **NOAA SWPC** and **NASA CCMC/DONKI**. Never rely solely on unverified experimental metrics for safety-critical spacecraft or grid operations.

Proprietary software — all rights reserved (see [LICENSE](LICENSE)). Viewing and evaluation are permitted; copying, redistribution, modification, sublicensing, or commercial reuse requires prior written permission from the author. See [CHANGELOG.md](CHANGELOG.md), [CONTRIBUTING.md](CONTRIBUTING.md), and [SECURITY.md](SECURITY.md) for project governance.

**Author**: Ahmed.A.E — `ahmed.abdo@science.tanta.edu.eg`
