# Experimental Diagnostics & Science Context

Experimental diagnostics include:
- Shue et al. (1998) magnetopause standoff distance
- Prolonged southward IMF duration ($B_z < -5 / -10\ \text{nT}$), solar wind speed variability ($\sigma_V$), and time-integrated coupling energy ($\int \varepsilon\,dt$, $\int \text{Newell}\,dt$, $\int E_y^+\,dt$)
- Rankine-Hugoniot shock screening
- Geometry-based speed estimate for CMEs (single-viewpoint geometric projection screening; explicitly NOT multi-spacecraft stereoscopic reconstruction)
- Drag-Based Model CME transit uncertainty (km/s units)
- L1 inter-spacecraft spread sensitivity
- SDO/HMI SHARP magnetic topology (`MEANJZH`, `MEANALP`, `MEANSHR`, `MEANGAM`, `R_VALUE`), temporal shear/flux-cancellation rates, and pure-NumPy Polarity Inversion Line (PIL) gradient/flux diagnostics
- Trailing 24h/72h flare history (C/M/X counts & Cumulative Flare Index) and NOAA SWPC Type-II / Type-III radio burst triggers
- GOES-XRS isothermal flare temperature & emission measure (`sunkit-instruments`), HMI Carrington `CEA` & rigid-Carrington Postel (`ARC`) reprojections, PROBA2/LYRA LYTAF artifact filtering, and GOES-R SUVI EUV imagery
- Optional Parker Solar Probe (subprocess-isolated PySPEDAS/CDAWeb), STEREO-A, Solar Orbiter (CDAWeb MAG & EUI FSI), and local SunPy Map/TimeSeries context

See [2025–2026 Space Weather Literature & Feature Roadmap](scientific_references_2025_2026.md) for peer-reviewed citations and implementation boundaries.

None of these alter operational risk weights.
