# 2025–2026 Space Weather Literature & Feature Roadmap

This document catalogs the 2025–2026 peer-reviewed studies and preprints guiding **Solar Mission Control**'s dynamic, topological, and multi-modal science-context diagnostics, together with exact implementation boundaries inside this repository.

> **Operational Boundary**: All new magnetic-topology, cumulative-coupling, radio-burst, and flare-history diagnostics are **context-only** (`excluded_from_risk=True`) or prospective **shadow candidates** (`ModelLifecycleStage.SHADOW`). They do not alter deterministic NOAA/NASA operational risk weights unless promoted under the v6.2 release gate (`tools/run_v62_forecast_evaluation.py`).

---

## 1. Solar Flares (Magnetic Topology, PILs, Flare History, & Superflares)

* **Magnetic Topology (Winding & Helicity) & XGBoost Model**
  * **Reference**: Williams, T., Prior, C. B., MacTaggart, D., et al. (2026). *Investigating the Efficacy of Topologically Derived Time Series for Flare Forecasting. II. XGBoost Model*. The Astrophysical Journal, 999, 87.
  * **Links**: [IOPscience](https://iopscience.iop.org/article/10.3847/1538-4357/ae3f26/meta) | [arXiv:2512.14840](https://arxiv.org/abs/2512.14840)
  * **Key Features**: Time-dependent input rates of magnetic winding and helicity (especially current-carrying components), achieving TSS = 0.804 for 24-hour flare forecasts.

* **SHARP Parameters Along the Polarity Inversion Line (PIL)**
  * **Reference**: Liu, S., Wang, J., Fludra, A., et al. (2026). *Flare Prediction Modeling Based on the Time Series of SHARP Parameters Along the Polarity Inversion Line of Active Regions*. Space Weather, 24(3), e2025SW004687.
  * **Link**: [AGU Publications](https://agupubs.onlinelibrary.wiley.com/doi/abs/10.1029/2025SW004687)
  * **Key Features**: Computing SHARP parameters specifically along the strong-gradient PIL rather than averaging over the full active region yields substantial recall gains for strong flares.

* **Winding-Flux-Based Masked PILs**
  * **Reference**: Halder, P., Mishra, S. K., Srivastava, A. K., et al. (2026). *Magnetic Topological Evolution and the Predictive Role of Winding-flux-based Masked Polarity Inversion Lines in Extreme Solar Flares from NOAA AR 13664 and AR 13842*. The Astrophysical Journal, 1013, 71.
  * **Links**: [IOPscience](https://iopscience.iop.org/article/10.3847/1538-4357/aeb949) | [arXiv:2610.34510](https://arxiv.org/abs/2610.34510)
  * **Key Features**: Masked PIL gradients, unsigned PIL flux, and topological evolution rates around extreme flare regions.

* **Laplacian Diagnostics for Superflares (>X10 "S-Class")**
  * **Reference**: Velasco Herrera, V. M., Özgüç, A., Babynets, N., et al. (2026). *A New Method for Probabilistic Spatiotemporal Forecasts of Solar Soft X-Ray "S-Class" (>X10) Superflares*. Journal of Geophysical Research: Space Physics, 131(2), e2025JA034977.
  * **Link**: [AGU Publications](https://agupubs.onlinelibrary.wiley.com/doi/10.1029/2025JA034977)
  * **Key Features**: Spatiotemporal Laplacian of the soft X-ray flare butterfly diagram highlighting negative-Laplacian magnetic energy accumulation windows (identifying 2025.7–2026.6 as a high-risk Solar Cycle 25 window).

---

## 2. Coronal Mass Ejections (Pre-Eruption Helicity, Twist, Shear Rates, & Flux Cancellation)

* **Current Helicity, Twist & SHAP Analysis**
  * **Reference**: Abd-ur Raheem, Cavus, H., Wang, J. T. L., et al. (2026). *Physical Predictors of Halo Coronal Mass Ejection Formation Identified via Explainable Machine Learning: Linking Active Region Evolution to Solar Flares and Type II Radio Bursts*. The Astrophysical Journal Supplement Series, 287, 49.
  * **Link**: [IOPscience](https://beta.iopscience.iop.org/article/10.3847/1538-4365/aeb2ff/meta)
  * **Key Features**: Current helicity (`MEANJZH`), twist parameter (`MEANALP`), temporal rates of change of magnetic shear (`MEANSHR`) and inclination (`MEANGAM`), PIL flux cancellation, and Type-II radio burst linkage.

---

## 3. Solar Energetic Particles (Multi-Source Observations & Type-III Triggers)

* **Multi-Source & Multi-Task Learning (SEPNET-PRISM / SEPNET-Ov2)**
  * **Reference**: Yu, Y., Chen, Y., Zhao, L., et al. (2026). *Realtime forecasting of solar energetic particle event and proton flux using multi-source solar observations and multi-task deep learning*. arXiv preprint arXiv:2606.14440.
  * **Link**: [arXiv:2606.14440](https://arxiv.org/abs/2606.14440)
  * **Key Features**: Joint multi-task modeling of SEP occurrence, proton flux, and soft X-ray flux using SHARP/SMARP, EUV imagery, and proton time series.

* **Multi-Modal Ensemble Learning for High-Impact SEPs**
  * **Reference**: (2025). *An End-to-end Ensemble Machine Learning Approach for Predicting High-impact Solar Energetic Particle Events Using Multimodal Data*. The Astrophysical Journal Supplement Series.
  * **Link**: [NSF PAR](https://par.nsf.gov/)
  * **Key Features**: Combining EUV imagery, proton flux time series, and Type-III radio burst early-warning triggers.

---

## 4. Geomagnetic Storms (Prolonged Southward IMF, Cumulative Energy, & Upstream Monitors)

* **Solar Wind Coupling & IMF Trends (XGBoost & SHAP)**
  * **Reference**: (2025). *Robust Forecasting and Physical Interpretability of Geomagnetic Storms Using XGBoost and SHAP*. IOPscience.
  * **Link**: [IOPscience](https://beta.iopscience.iop.org/)
  * **Key Features**: Prolonged southward IMF ($B_z$) duration and cumulative energy injection dominate extreme storms ($D_{st} \le -121\ \text{nT}$), whereas coupling indicators, velocity fluctuations ($\sigma_V$), and $D_{st}$ memory drive moderate storms.

* **HELIOSICA Nine-Parameter MHD Framework**
  * **Reference**: Baladi, S. (2026). *HELIOSICA: A Nine-Parameter Solar MHD Framework for Real-Time Space Weather Forecasting*. Submitted to Journal of Geophysical Research — Space Physics.
  * **Link**: [Zenodo](https://zenodo.org/records/19042948)
  * **Key Features**: Real-time integration of CME launch kinematics, southward IMF $B_z$, and solar wind ram pressure $P_{\text{dyn}}$.

* **CME Arrival Time & Far-Upstream Solar Wind Characterization**
  * **Reference**: (2026). *Real-Time Prediction of Two Geomagnetic Storms Using Solar Orbiter as a Far Upstream Solar Wind Monitor*. Space Weather.
  * **Link**: [AGU Publications](https://agupubs.onlinelibrary.wiley.com/doi/10.1029/2026SW005013)
  * **Key Features**: Upstream solar wind characterization (including Solar Orbiter MAG/EUI context) and ambient solar wind conditions for CME arrival forecasting.

---

## Implementation Status & Boundaries in Solar Mission Control

| Capability / Feature | Module(s) | Status | Boundary / Notes |
| :--- | :--- | :--- | :--- |
| **SHARP `MEANJZH`, `MEANALP`, `MEANSHR`, `MEANGAM`, `R_VALUE`, `ABSNJZH`** | `providers/sunpy/sharp.py` | **Implemented** | Extracted from JSOC `hmi.sharp_cea_720s_nrt` / `720s` metadata |
| **SHARP Evolution Rates (`dMEANSHR/dt`, `dMEANGAM/dt`, `dUSFLUX/dt`)** | `providers/sunpy/sharp.py` | **Implemented** | Computed across multi-timestamp records for the active HARP (`>= 0.25 h` span) |
| **PIL-Masked Gradient & Unsigned Flux (`compute_pil_mask_diagnostics`)** | `providers/sunpy/sharp.py` | **Implemented** | Pure-NumPy bipolar dilation mask (`|B| >= 150 G`), PIL length (Mm), flux (Mx), max/mean gradient (G/Mm) |
| **Prolonged Southward $B_z$, $\sigma_V$, & Time-Integrated $\varepsilon$ / Newell / $E_y^+$** | `science/coupling.py` | **Implemented** | 3h / 6h / 12h causal integrations (`compute_cumulative_coupling_metrics`) |
| **Dynamic Coupling Ridge Shadow Candidate (`dynamic_coupling_ridge`)** | `nowcasting/features.py`, `ridge_model.py`, `shadow.py` | **Implemented (Shadow)** | Prospective shadow candidate; requires passing v6.2 release gate before operational promotion |
| **24h/72h Flare History & Cumulative Flare Index** | `science/flare_history.py`, `reporting/html_report.py` | **Implemented** | C/M/X counts + standard GOES CFI (`C1=1, M1=10, X1=100`) |
| **Type-II (CME Shock) & Type-III (SEP Electron) Radio Burst Triggers** | `providers/noaa/alerts.py`, `reporting/html_report.py` | **Implemented** | Parsed from NOAA SWPC `ALTTP2`/`ALTTP3` & bulletin text |
| **GOES-XRS Flare $T$ & $EM$ (`White et al. 2005`), HMI `CEA`/`ARC`, LYTAF, SUVI** | `providers/sunpy/goes_xrs.py`, `hmi_reproject.py`, `suvi.py`, `providers/lyra/level4.py` | **Implemented** | Context-only imagery & `sunkit-instruments` diagnostics |
| **External Trained ML Weights (XGBoost / CNN-BiLSTM / SEPNET-Ov2)** | `nowcasting/onnx_model.py` | **Extension Hook** | Bring-your-own ONNX weights; never fabricated without real trained artifacts |
