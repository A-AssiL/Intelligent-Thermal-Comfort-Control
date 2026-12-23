# Engineering Report — Intelligent Thermal Comfort Control (MP01)

> **How to use this template.** This report is pre-filled with the **actual measured results** of the delivered project (default configuration, runs of 2026-12-22). Replace the bracketed cover fields with your own details, adjust the prose to your voice if required, and re-generate all numbers with `scripts/run_validation.py` and `scripts/generate_report_data.py` whenever the model or configuration changes. Figures refer to the screenshots in `reports/screenshots/` (see `reports/SCREENSHOTS.md`). Every number in the tables below comes from `data/results/report_data.json`, `data/exports/experiment_summary.md` or `reports/RESULTS_TABLE.md` — none is hand-entered or estimated.

| Field | Value |
| --- | --- |
| Module | MP01 — Engineering mini-project |
| Title | Intelligent Thermal Comfort Control: occupancy-aware heating control versus a conventional thermostat in a validated single-zone thermal model |
| Author | [Full name] |
| Student ID | [ID] |
| Supervisor | [Supervisor] |
| Institution / course | [Institution, course] |
| Submission date | [Date] |
| Software version | 1.0.0 (local FastAPI backend + vanilla HTML/CSS/JS dashboard) |
| Repository | Open PowerShell in the project folder |

---

## Abstract

Heating controls in small buildings are often occupancy-blind: a conventional thermostat holds a fixed setpoint day and night. This project investigates whether a simple **occupancy-aware rule-based controller** can save electrical energy without sacrificing occupied thermal comfort. A single-zone lumped-capacitance plant (`C·dTᵢ/dt = (Tₒ − Tᵢ)/R + η·P_h·u + Q_int`) is integrated with Forward Euler at Δt = 60 s, with physically separated room, sensor, heater, weather and occupancy components and two controllers behind a shared interface. The model is verified against the exact analytical solution (final-temperature error 0.0011 K heater ON and 0.0024 K heater OFF over 24 h at constant 5 °C, tolerance ±0.05 K; errors decrease monotonically as Δt shrinks from 60 s to 30 s to 10 s) and passes 7/7 executable physical checks and 146 automated tests.

In the default 24 h winter day (outdoor daily cosine, mean 5 °C, amplitude 3 K; occupancy 07:00–09:00 and 17:00–23:00; comfort band 20–22 °C), the occupancy-aware controller uses **40.000 kWh** of electricity versus **43.733 kWh** for the conventional thermostat, a saving of **3.733 kWh (8.54 %)**, while occupied comfort rises from **74.58 % to 75.00 % (+0.42 percentage points)**. The result is deliberately reported with its caveats: the comfort gain comes entirely from a single evening period and hides larger degree-hours and maximum deviation; the same controller **loses 19.17 percentage points of comfort** under constant 5 °C outdoor conditions despite saving 10.11 % energy; and under multi-day horizons or heater-power limitation the comfort advantage disappears or reverses. The project concludes that the occupancy-aware concept can reduce energy, but the tested fixed-lead rule is **not universally better** and the conditions under which it helps must be stated explicitly.

---

## 1. Introduction

### 1.1 Background and problem

Space heating is a major share of building energy use, and a large part of it is spent conditioning rooms that are empty. A conventional thermostat reacts only to temperature around a fixed setpoint; it cannot distinguish an occupied evening from an empty afternoon. An occupancy-aware controller can lower the temperature while the building is empty and pre-heat before occupants return. The engineering question is not only *how much energy does it save*, but *what happens to comfort, and when does the answer change*.

### 1.2 Objectives

1. Build a transparent, physically consistent single-zone thermal model with an independent analytical solution for verification (Section 2.1, 4.3).
2. Separate the plant from sensing, actuation and control so that controllers only ever see the measured temperature (Section 2.2).
3. Implement two controllers behind one interface: a conventional hysteresis thermostat (**Strategy 1**) and an occupancy-aware rule-based controller with analytical pre-heating (**Strategy 2**) (Section 2.3).
4. Simulate both controllers under identical conditions and compare them on **electrical energy (primary)** and **occupied comfort**, never claiming that cheaper energy is an overall improvement if comfort degrades (Sections 2.5, 3.3).
5. Validate the model physically and analytically, and test robustness to sensor noise and heater-power limitation (Sections 2.6, 4, 5.5).
6. Deliver a local REST API and a dependency-free dashboard that presents real results with charts, tables and exports (Section 3).

### 1.3 Scope and assumptions (summary)

Single thermal zone, ideal binary heater, Gaussian zero-mean sensor noise with optional constant bias, deterministic weather and occupancy profiles, and a comfort band used only for evaluation. The estimated pre-heat duration assumes constant weather and full heater power. Full list and discussion in `docs/ENGINEERING_MODEL.md` §9 and Section 6 of this report.

---

## 2. Engineering model and methods

### 2.1 Thermal plant

The room is modelled as a lumped thermal capacitance:

$$C\,\frac{dT_i}{dt} = \frac{T_o - T_i}{R} + \eta P_h u + Q_{int}, \qquad u \in \{0, 1\}$$

with defaults `T_i(0) = 18 °C`, `R = 0.01 K/W`, `C = 5 000 000 J/K`, `P_h = 2000 W`, `η = 0.95`, `Q_int = 0 W`. The independent analytical solution used **only for validation** is

$$T_{eq} = T_o + R(\eta P_h u + Q_{int}), \qquad T_i(t) = T_{eq} + (T_i(0) - T_{eq})\,e^{-t/\tau}, \qquad \tau = RC = 50\,000\ \text{s} \approx 13.89\ \text{h}.$$

At constant outdoor 5 °C the equilibria are 5.0 °C (heater OFF) and 24.0 °C (heater ON). The simulation advances the state with explicit (Forward) Euler; stability requires `0 < Δt < 2RC` (100 000 s), and the default Δt = 60 s is far inside that limit. The analytical formulas are never used inside the simulation loop to advance the room state.

### 2.2 Components and separation

| Component | Responsibility | What it never does |
| --- | --- | --- |
| `ThermalRoom` | Integrates the ODE, exposes heat loss, equilibria and analytical helpers | Does not contain control logic |
| `TemperatureSensor` | `T_meas = T_actual + b + ε`, seeded Gaussian noise, one draw per step regardless of σ | Does not change the room state |
| `VirtualHeater` | `Q_h = η·P_eff·u`, enforces `0 ≤ P ≤ P_limit`, returns step energies | Does not calculate temperature |
| Outdoor profile | Constant or deterministic daily cosine (`mean − amplitude·cos(2π(t − peak)/86400)`) | No randomness |
| `OccupancySchedule` | Parses `HH:MM` periods, merges adjacent, rejects empty/overlapping, answers "occupied?" and "time until next occupied" | — |
| Controllers | Map measured temperature (+ clock/occupancy) to a binary heater command | Receive **only** `measured_temperature_c`, never the true temperature; never set room temperature |

The sensor uses the same random draw for a given step regardless of the noise level, so both controllers in a comparison receive the **same noise realisations** (common random numbers).

### 2.3 Controllers

**Strategy 1 — Conventional thermostat** (`ConventionalThermostat`): a hysteresis relay around a fixed 21 °C setpoint with lower threshold 20 °C (switch ON) and upper threshold 22 °C (switch OFF). It is switched on below the lower threshold, off above the upper threshold and otherwise keeps its previous state. It ignores occupancy completely.

**Strategy 2 — Occupancy-aware controller** (`OccupancyAwareController`): a rule-based supervisor with operating modes `heating`, `maintaining`, `setback`, `preheating`, `idle`.

- **Occupied:** target 21 °C with a ±1.0 K hysteresis half-band (heater ON when measured temperature ≤ 20 °C, OFF when ≥ 22 °C).
- **Unoccupied:** target 17 °C with a ±0.5 K setback hysteresis half-band (ON ≤ 16.5 °C, OFF ≥ 17.5 °C).
- **Pre-heating:** before each occupied period (within the configured *preheat lead time*, default 360 min), the controller computes the full-power heating time from the setback threshold to the occupied comfort lower bound using the analytical model with the current outdoor estimate. If that time fits in the remaining time until occupancy, pre-heating **latches** until occupancy starts (heater ON below the occupied switch-on threshold). If the target is unreachable even at full power, the decision is flagged `target_reachable = False` so every affected pre-heat step is counted and reported.
- The pre-heat estimate assumes constant weather, which is the main source of the scenario dependence analysed in Section 5.

Both controllers implement `BaseController` (`controller_id`, `display_name`, `configuration`, `target_temperature_c`, `decide(...)`, `reset()`), and `decide` returns a `ControlDecision` (heater command, target, mode, reason, pre-heat diagnostics).

### 2.4 Simulation engine

Each run creates fresh component instances, builds the shared outdoor, occupancy and step-duration series once, and advances every step in a fixed documented order: time → outdoor temperature → occupancy → actual indoor temperature is logged for the step → sensor measurement → controller decision from **measured** temperature → heater command and effective power → thermal input → Forward Euler update of the room → step energies → log the step → advance the clock. The number of steps is `ceil(duration / Δt)` and the last step is shortened if the duration is not a multiple of Δt (a final partial step), with energies and time-weighted metrics proportional to the actual step duration. Comparison runs call the same function twice with identical conditions and verify this in a dedicated `identical_conditions` block (five checks; all `true` in every delivered comparison).

### 2.5 Metrics and honest verdict

Electrical energy is the primary energy metric; delivered thermal energy is reported alongside it. Occupied comfort is the share of **occupied** time during which the **actual** indoor temperature lies inside the comfort band (20–22 °C). Additional metrics: occupied discomfort duration, degree-hours below/above the band, maximum occupied deviation, average/minimum/maximum/standard deviation of indoor temperature, final indoor temperature after the last step, heater ON duration, duty cycle, activations and unreachable pre-heat steps. Energy saving is computed against the baseline with explicit handling of a zero baseline (`null`, never `0 %` or `∞`).

The verdict is a four-way classification of the energy × comfort outcome (`energy_saved_comfort_improved`, `energy_saved_comfort_degraded`, `energy_saved_comfort_unchanged`, `not_comparable` and their non-saving analogues). When energy falls while comfort worsens, the backend and the UI state explicitly that lower energy **is not an overall improvement**.

### 2.6 Validation and robustness design

- **Physical checks (7):** invalid-parameter rejection, heat-transfer sign, heating raises temperature, OFF with colder outdoors lowers temperature, OFF and ON equilibrium drift zero, time constant / 63.2 % step response. Checks run against the real classes with the submitted plant parameters.
- **Analytical comparison:** open loop (no controller), constant outdoor 5 °C, 24 h, heater ON (1900 W) and OFF (0 W), tolerance ±0.05 K.
- **Time-step sensitivity:** the same two cases at Δt = 60, 30 and 10 s; errors must decrease.
- **Sensor-noise robustness:** noise levels none (σ = 0), small (σ = 0.2 °C) and large (σ = 0.5 °C), fixed seed 42, bias as configured, both controllers.
- **Heater-power limitation:** 100 / 75 / 50 / 35 % of rated power applied to the physical heater and to the controller's pre-heat estimate; equilibrium temperature at mean outdoor 5 °C is 24.0 / 19.25 / 14.5 / 11.65 °C. Observed power is checked against the limit in every run.

---

## 3. Implementation

### 3.1 Architecture

```
Browser (vanilla HTML/CSS/JS + SVG)
   │  fetch JSON (local only)
   ▼
FastAPI (127.0.0.1:8000)  ── serves the static dashboard at /  and Swagger at /docs
   │  Pydantic v2 models (frozen, extra="forbid", cross-field validation)
   ▼
Simulation engine ──► thermal_room / sensor / heater / environment / controllers
   │
   ├─► metrics + comparison verdict
   ├─► model validation + robustness
   └─► config/*.json  (default.json, scenarios.json)
```

### 3.2 Backend and API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Service status, version 1.0.0, controller and scenario counts |
| GET | `/api/config` | Default configuration and constraint metadata |
| GET | `/api/scenarios` | Four scenario presets with resolved configurations |
| POST | `/api/simulate` | Single-controller time series (`thermostat` or `occupancy_aware`) |
| POST | `/api/compare` | Both controllers under identical conditions + metrics + verdict + identical-conditions checks |
| POST | `/api/validate` | Physical checks, analytical comparison, time-step sensitivity |
| POST | `/api/robustness` | Sensor-noise and power-limitation studies |

Errors are returned as structured JSON (HTTP 422 with `errors[]`, HTTP 400 for domain errors, safe HTTP 500 messages); tracebacks are logged server-side and never returned. CORS is restricted to explicit local origins. The dashboard is served by the same FastAPI process, so a single command starts everything.

### 3.3 Frontend

The dashboard is pure HTML5, CSS3 and vanilla JavaScript with a hand-built SVG chart renderer — no frameworks, no external CDNs, no mock data. It has nine sections: Overview, How it works, Configuration, Controls, Live simulation, Comparison, Validation, Robustness, and Results & export. The sidebar has eight entries because Controls is shown within the nearby Configuration/Live workflow. It loads the real experiment once on boot, renders data-driven SVG charts with axis labels, units, legends and hover tooltips, and exports per-step CSVs, a comparison CSV, a validation CSV, a robustness CSV and a Markdown summary (UTF-8 with BOM for CSV, matching the offline exports in `data/exports/`). The live scene updates the room, heater, occupant, heat-loss arrows and thermometer from the same real simulation series. Offline states and a 30 s health poll keep the UI honest when the backend is unavailable.

### 3.4 Reproducible pipeline

| Script | Output |
| --- | --- |
| `scripts/run_validation.py` | `data/results/*.json` (validation, robustness, default comparison, scenarios, lead-time sweep, duration sweep, summary) |
| `scripts/generate_report_data.py` | `data/exports/*` (9 files), `data/results/report_data.json`, `reports/RESULTS_TABLE.md` |
| `python -m pytest` | 146 automated tests |
| `run_project.bat` | Creates `.venv` if needed, installs requirements, starts uvicorn on `127.0.0.1:8000`, opens the browser |

---

## 4. Verification and validation

### 4.1 Automated tests

`146 passed, 1 warning` (the warning is a third-party Starlette/HTTPX deprecation notice). No test is skipped or deselected; no network access is required. Several tests deliberately break the plant or the request (zero heater power, too-coarse step, zero baseline energy, invalid JSON, unknown keys) and assert that the system reports the failure honestly instead of masking it.

| Test file | Tests |
| --- | ---: |
| `backend/tests/test_thermal_model.py` | 24 |
| `backend/tests/test_components.py` | 18 |
| `backend/tests/test_controllers.py` | 24 |
| `backend/tests/test_metrics.py` | 11 |
| `backend/tests/test_simulation.py` | 15 |
| `backend/tests/test_validation.py` | 13 |
| `backend/tests/test_api.py` | 41 |
| **Total** | **146** |

### 4.2 Physical checks (7 / 7 passed)

| # | Check | Actual evidence |
| --- | --- | --- |
| 1 | Invalid parameters and time steps rejected | `R ≤ 0, C ≤ 0, Q_int < 0, η ∉ (0,1], P_h < 0, limit > rated, Δt ≤ 0, Δt ≥ 2RC` all raise |
| 2 | Envelope heat transfer sign | `Q_out = −1000.0 W` when `T_o` is 10 K below `T_i`; `+1000.0 W` when above |
| 3 | Heating raises indoor temperature | 1900 W for 60 s raised `T_i` by 0.022800 K (expected `Δt·Q_h/C = 0.022800 K`) |
| 4 | Heater OFF with colder outdoors lowers temperature | `T_o = T_i − 10 K`, 60 s: −0.012000 K (expected −0.012000 K) |
| 5 | Equilibrium with heater OFF | `T_eq(OFF) = 5.0000 °C`; drift `0.00e+00 K` over 60 steps from equilibrium |
| 6 | Equilibrium with heater ON | `T_eq(ON) = 24.0000 °C`; drift `0.00e+00 K` over 60 steps |
| 7 | Time constant and 63.2 % step response | `τ = 50 000 s`; analytical solution retains `e⁻¹ = 36.79 %` of initial deviation after one τ |

### 4.3 Analytical comparison and time-step sensitivity

Open loop at constant outdoor 5 °C, 24 h, tolerance ±0.05 K:

| Δt (s) | Heater ON analytical (°C) | Heater ON Euler (°C) | ON \|error\| (K) | Heater OFF analytical (°C) | Heater OFF Euler (°C) | OFF \|error\| (K) | Result |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 60 | 22.9342 | 22.9353 | 0.001105 | 7.3093 | 7.3069 | 0.002395 | pass |
| 30 | 22.9342 | 22.9347 | 0.000553 | 7.3093 | 7.3081 | 0.001197 | pass |
| 10 | 22.9342 | 22.9343 | 0.000184 | 7.3093 | 7.3089 | 0.000399 | pass |

Errors decrease monotonically as Δt shrinks (roughly halving when Δt is halved — first-order convergence, as expected for Forward Euler). Validation status: **passed** (7/7 physical, 2/2 analytical, time-step sensitivity passed).

![Figure 6 — Validation section: KPI tiles, reference conditions, physical checks, analytical comparison and time-step sensitivity.](screenshots/06-validation.png)

---

## 5. Results

### 5.1 Default experiment (24 h winter day)

Conditions: outdoor daily cosine mean 5 °C, amplitude 3 K, peak 15:00; 24 h, Δt = 60 s (1 440 steps); occupancy 07:00–09:00 and 17:00–23:00 (8 h/day); comfort band 20–22 °C on the actual temperature; sensor noise σ = 0, bias 0, seed 42; preheat lead 360 min. Identical conditions verified (`all_identical = true`).

| Metric | Unit | Conventional thermostat | Occupancy-aware | Change (smart − baseline) |
| --- | --- | ---: | ---: | ---: |
| Electrical energy (primary) | kWh | 43.733 | 40.000 | −3.733 (−8.54 %) |
| Delivered thermal energy | kWh | 41.547 | 38.000 | −3.547 |
| Occupied comfort | % | 74.583 | 75.000 | +0.417 pp |
| Occupied discomfort | h | 2.033 | 2.000 | −0.033 |
| Degree-hours below band | K·h | 0.772 | 2.369 | +1.597 |
| Degree-hours above band | K·h | 0.000 | 0.000 | 0.000 |
| Max occupied comfort deviation | K | 0.632 | 1.489 | +0.857 |
| Heater ON time | h | 21.867 | 20.000 | −1.867 |
| Heater duty cycle | % | 91.111 | 83.333 | −7.778 pp |
| Heater activations (OFF→ON) | count | 2 | 2 | 0 |
| Unreachable preheat target steps | steps | 0 | 1 | +1 |
| Average indoor temperature | °C | 20.215 | 19.278 | −0.938 |
| Minimum indoor temperature | °C | 18.000 | 16.931 | −1.069 |
| Maximum indoor temperature | °C | 22.003 | 21.996 | −0.007 |
| Indoor temperature std. deviation | K | 1.146 | 1.622 | +0.476 |
| Final indoor temperature (after last step) | °C | 21.621 | 20.688 | −0.933 |

**Energy saving:** 3.733 kWh = **8.54 %** of the baseline. **Comfort change:** **+0.42 pp**. **Verdict:** `energy_saved_comfort_improved` — *"The occupancy-aware controller used 3.733 kWh (8.5 %) less electrical energy than the conventional thermostat. Occupied comfort improved by 0.4 percentage points: 75.0 % of occupied time was inside the 20-22 °C band versus 74.6 % for the conventional thermostat."*

![Figure 1 — Overview with KPI tiles and the verdict card for the default experiment.](screenshots/01-overview.png)

![Figure 5 — Comparison section: KPIs, verdict card, energy and comfort charts.](screenshots/05-comparison.png)

### 5.2 Interpretation — including the trade-off the headline hides

- Both controllers are **below 20 °C for the whole 07:00–09:00 morning period**. The thermostat heats from midnight (18.00 °C) and only reaches 20.00 °C at 09:23, after morning occupancy has ended. The occupancy-aware controller starts pre-heating at 01:00 and reaches 18.51 °C at 07:00 and 19.15 °C at 09:00 — better, but still below the band because the pre-heat estimate assumes the milder mean outdoor temperature while the early-morning outdoor temperature is near 2.9 °C.
- Morning temperatures: thermostat 19.37 °C at 07:00, 19.61 °C at 08:00, 19.89 °C at 09:00 (it crosses 20.00 °C at 09:23); occupancy-aware 18.51 °C at 07:00, 18.81 °C at 08:00, 19.15 °C at 09:00. Out-of-band occupied steps: thermostat 122 (120 in the morning + 2 in the evening: 17:02 at 19.989 °C and 17:03 at 19.997 °C, back at 20.005 °C at 17:04); occupancy-aware 120 (all morning, 07:00–08:59).
- The **entire comfort gain** therefore comes from the evening: at 17:00 the occupancy-aware room is at 20.615 °C versus 20.019 °C for the thermostat, so it stays in band through the evening while the thermostat briefly dips below 20 °C twice. Neither run overshoots above 22 °C.
- The **maximum deviation (1.489 K vs 0.632 K) and degree-hours below the band (2.369 vs 0.772 K·h) are worse** for the occupancy-aware controller even though its comfort percentage is slightly higher. Comfort % counts only whether a step is inside the band, so a deep miss counts the same as a near miss; the occupancy-aware controller's morning deficit is much larger in magnitude (down to 18.51 °C) while the thermostat only grazes the lower limit (19.37 °C at its worst). The honest reading is a **modest comfort gain with a distributional trade-off**, not a uniform improvement, and the backend's notes say so explicitly.
- The smart controller holds the room at 17 °C during unoccupied hours (minimum 16.93 °C) instead of 18–20 °C, which is where the 8.5 % electricity saving comes from; heater ON time falls from 21.87 h to 20.00 h (duty 91.1 % → 83.3 %).

![Figure 4 — Live visualization at 00:00 (setback): occupied bands, target and heater state.](screenshots/04-live.png)

![Figure 9 — Hover tooltip on the live indoor/outdoor temperature chart.](screenshots/09-chart-tooltip.png)

### 5.3 Scenario presets (only the outdoor profile changes)

| Scenario | Outdoor | Thermostat kWh | Smart kWh | Saving % | Thermostat comfort % | Smart comfort % | Δ comfort (pp) | Verdict |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Default winter day (24 h) | daily cosine 5 ± 3 °C | 43.733 | 40.000 | 8.54 | 74.58 | 75.00 | +0.42 | `energy_saved_comfort_improved` |
| Constant outdoor 5 °C (24 h) | constant 5 °C | 44.500 | 40.000 | 10.11 | 99.38 | 80.21 | −19.17 | `energy_saved_comfort_degraded` |
| Cold snap (24 h) | daily cosine 0 ± 4 °C | 48.000 | 44.000 | 8.33 | 0.00 | 0.00 | 0.00 | `energy_saved_comfort_unchanged` |
| Mild day (24 h) | daily cosine 9 ± 3 °C | 32.500 | 30.000 | 7.69 | 99.58 | 99.58 | 0.00 | `energy_saved_comfort_unchanged` |

- **`constant_outdoor_5c` is the honest counter-example.** The pre-heater starts at 01:00 but the room only reaches 19.52 °C at 07:00 under constant 5 °C weather; all 95 out-of-band occupied steps fall between 07:00 and 08:34 (the room enters the band at 08:35; evening reaches 20.17 °C at 17:00 and 21.51 °C at 23:00). The verdict is `energy_saved_comfort_degraded` and the UI shows an amber trade-off card.
- **`cold_snap` is a physical limit case.** The full-power equilibrium `T_o + 19 K` ranges from 15.0 °C at 03:00 to 23.0 °C at 15:00 with a 0 °C mean; the maximum occupied temperature is 19.70 °C (thermostat) and 19.38 °C (smart), so both score 0 % comfort. The smart controller flags 601 unoccupied steps with an unreachable pre-heat target.
- **`mild_day` is the easiest case:** 99.58 % comfort for both, saving 7.69 %, 3 activations vs 4.

### 5.4 Sensitivity studies

**Preheat lead time (default scenario, occupancy-aware controller):**

| Lead (min) | Smart kWh | Saving % | Smart comfort % | Δ comfort (pp) | Smart ON h | Activations | Verdict |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 60 | 33.300 | 23.86 | 2.71 | −71.88 | 16.65 | 5 | degraded |
| 120 | 34.567 | 20.96 | 21.88 | −52.71 | 17.28 | 4 | degraded |
| 240 | 37.567 | 14.10 | 67.08 | −7.50 | 18.78 | 2 | degraded |
| **360 (default)** | 40.000 | 8.54 | 75.00 | **+0.42** | 20.00 | 2 | **improved** |
| 480 | 40.400 | 7.62 | 74.17 | −0.42 | 20.20 | 4 | degraded |
| 600 | 40.400 | 7.62 | 74.17 | −0.42 | 20.20 | 4 | degraded |
| 720 | 40.400 | 7.62 | 74.17 | −0.42 | 20.20 | 4 | degraded |

360 min is the **only** tested lead that combines a saving with a comfort gain in this 24 h scenario. From 480 min onward the 07:00 occupancy is already inside the pre-heat window at t = 0, so pre-heating latches at the start and the 480/600/720 min runs are identical. The default is therefore scenario-tuned, not a universal recommendation.

**Simulation horizon (same rules, repeated daily patterns):**

| Horizon (h) | Thermostat kWh | Smart kWh | Saving % | Thermostat comfort % | Smart comfort % | Δ comfort (pp) | Verdict |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 24 | 43.733 | 40.000 | 8.54 | 74.58 | 75.00 | +0.42 | improved |
| 48 | 83.833 | 76.267 | 9.03 | 87.08 | 87.08 | 0.00 | unchanged |
| 72 | 123.933 | 112.833 | 8.96 | 91.11 | 82.85 | −8.26 | degraded |
| 168 | 284.700 | 259.367 | 8.90 | 95.74 | 77.74 | −18.01 | degraded |

The saving is stable at roughly 9 %, but smart comfort is equal at 48 h and worse at 72 h and 168 h. In the 168 h run, the first day includes the initial thermal transient; subsequent days 3–7 retain roughly 25–26% occupied-time below-band, giving 77.74% smart comfort overall instead of 95.74% for the thermostat (−18.01 pp). This is the current fixed 360 min rule interacting with the repeated cold-day cycle: no controller behaviour has been changed. The 24 h comfort gain must not be generalised to multi-day operation. An earlier or adaptive pre-heat rule is future work only.

**Recovery test** (real 72 h engine, 50% heater-power fault from 30–42 h):

| Controller | Healthy comfort % | Fault comfort % | Recovery after power restore (h) | Fault unreachable steps |
| --- | ---: | ---: | ---: | ---: |
| Thermostat | 91.11 | 69.58 | 4.02 | 0 |
| Occupancy-aware | 82.85 | 49.93 | 21.62 to first reach 20 °C; 23.00 while occupied | 543 |

The CSV series and JSON summary are `data/results/recovery_test.csv` and `data/results/recovery_test.json`; the plot is `reports/recovery_test.png`. The fault is a power-limit change in the real simulation engine, not a duplicated plant implementation.

### 5.5 Robustness

**Sensor noise** (fixed seed 42, bias 0 °C; comfort evaluated on the actual temperature; identical noise realisations for both controllers):

| Noise level | Controller | Energy (kWh) | Comfort % | Activations | ON (h) | Degree-hours below (K·h) | Max deviation (K) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| None (σ = 0) | Thermostat | 43.733 | 74.58 | 2 | 21.867 | 0.772 | 0.632 |
| None (σ = 0) | Occupancy-aware | 40.000 | 75.00 | 2 | 20.000 | 2.369 | 1.489 |
| Small (σ = 0.2 °C) | Thermostat | 42.733 | 75.00 | 3 | 21.367 | 0.771 | 0.632 |
| Small (σ = 0.2 °C) | Occupancy-aware | 37.500 | 75.00 | 3 | 18.750 | 2.369 | 1.489 |
| Large (σ = 0.5 °C) | Thermostat | 42.733 | 75.00 | 13 | 21.367 | 0.771 | 0.632 |
| Large (σ = 0.5 °C) | Occupancy-aware | 38.467 | 75.00 | 11 | 19.233 | 1.987 | 1.284 |

Occupied comfort is insensitive to the tested noise levels, but switching activity increases sharply: thermostat 2 → 3 → 11 activations, occupancy-aware 2 → 3 → 8. Energy at non-zero noise changes because the controller reacts to different (noisy) measurements and is not directly comparable to the noise-free case.

**Heater-power limitation** (nominal 2000 W, η = 0.95, mean outdoor 5 °C; limit applied to the physical heater and the controller's pre-heat estimate):

| Power level | P_el (W) | Max heat (W) | Equilibrium (°C) | Thermostat kWh | Thermostat comfort % | Smart kWh | Smart comfort % | Smart unreachable preheat steps | Max observed P_el (W) | Limit respected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 100 % | 2000 | 1900 | 24.00 | 43.733 | 74.58 | 40.000 | 75.00 | 1 | 2000 | yes |
| 75 % | 1500 | 1425 | 19.25 | 36.000 | 0.00 | 33.000 | 0.00 | 623 | 1500 | yes |
| 50 % | 1000 | 950 | 14.50 | 24.000 | 0.00 | 23.000 | 0.00 | 960 | 1000 | yes |
| 35 % | 700 | 665 | 11.65 | 16.800 | 0.00 | 16.100 | 0.00 | 960 | 700 | yes |

All 14 robustness runs respect the power limit. From 75 % downward the equilibrium is below the 20 °C comfort limit, so comfort is 0 % for both controllers by physics, not by a controller bug. The occupancy-aware controller flags the unreachable 21 °C pre-heat target at every affected unoccupied step (623 at 75 %, 960 at 50 % and 35 %) instead of pretending it can reach it. Energy falls with the power cap because the room can no longer be held at the band; at 35 % the smart controller still draws 16.1 vs 16.8 kWh, which is irrelevant to the verdict because both have 0 % comfort.

![Figure 7 — Robustness section: KPI tiles and sensor-noise charts.](screenshots/07-robustness.png)

---

## 6. Discussion and limitations

| Limitation | Evidence / consequence |
| --- | --- |
| Fixed pre-heat lead time assumes constant weather | Morning occupied period stays below 20 °C in the default scenario (both controllers); constant-5 °C scenario loses 19.17 pp comfort; short leads lose up to 71.88 pp; 360 min is the only lead tested that gives a comfort gain in the 24 h default |
| Single-day tuning is not universal | 48 h comfort unchanged, 72 h −8.26 pp, 168 h −18.01 pp, while saving stays ≈9 %; in 168 h, days 3–7 retain roughly 25–26% below-band occupied time |
| 168 h comfort decline | The first day is the initial thermal transient; the fixed 360 min rule then leaves repeated later occupied periods below 20 °C. Smart overall comfort is 77.74% with 12.47 occupied discomfort h; no behaviour change was made |
| Recovery response | A 50% power fault reduces smart comfort from 82.85% to 49.93%. The smart controller first reaches 20 °C after 21.62 h and first reaches 20 °C while occupied after 23.00 h; thermostat comfort is 91.11% → 69.58% and reaches the lower limit after 4.02 h |
| Heater power ≤ 75 % makes comfort physically unreachable | Equilibrium 19.25 / 14.50 / 11.65 °C; comfort 0 % for both controllers; smart flags 623/960/960 unreachable pre-heat steps |
| Sensor noise increases switching | 2 → 3 → 11 (thermostat) and 2 → 3 → 8 (smart) activations at σ = 0.2 / 0.5 °C; comfort is unaffected |
| Comfort percentage hides severity | Smart has +0.42 pp comfort but worse max deviation (1.489 vs 0.632 K) and degree-hours below band (2.369 vs 0.772 K·h) |
| Model idealisations | Lumped single zone, ideal binary heater with the shared 300 s minimum switching interval, Gaussian white sensor noise, deterministic weather/occupancy, comfort band as a proxy for thermal comfort |
| Validation scope | Open-loop validation at constant outdoor 5 °C; closed-loop behaviour is verified by tests and scenario checks, not by a physical experiment |

---

## 7. Conclusion

The project delivered a complete, reproducible test bench for occupancy-aware heating control: a physically consistent single-zone model verified against its exact analytical solution, a clean separation between plant, sensing, actuation and control, two controllers behind one interface, an honest comparison metric with an explicit degraded-comfort verdict, robustness and 72 h recovery studies, 146 automated tests and a dependency-free dashboard backed by a live FastAPI service. In the default 24 h winter day the occupancy-aware controller saves **8.54 % electrical energy (43.733 → 40.000 kWh)** with a small comfort gain (**74.58 % → 75.00 %**), but the same rules lose comfort under constant cold weather, longer horizons, shorter pre-heat leads and reduced heater power. The 168 h result is 77.74% smart comfort versus 95.74% baseline. The result is therefore a qualified one: **occupancy-aware pre-heating is promising, but a fixed-lead rule tuned to one day is not a general solution**, and future work could use earlier or adaptive pre-heat estimation (weather forecast, learned heat-up rate) with explicit comfort constraints. All numbers, tables and figures can be regenerated from a clean checkout with the documented commands.

---

## 8. References

1. ISO 7730:2005 — Ergonomics of the thermal environment (comfort bands as used for evaluation).
2. ASHRAE Standard 55 — Thermal environmental conditions for human occupancy.
3. Incropera, F. P. et al. — *Fundamentals of Heat and Mass Transfer* (lumped-capacitance model, time constant).
4. FastAPI documentation — <https://fastapi.tiangolo.com/> (local runtime dependency); Pydantic v2 documentation.
5. Project-internal sources: `docs/ENGINEERING_MODEL.md`, `docs/TESTING_AND_VALIDATION.md`, `reports/RESULTS_TABLE.md`, `data/results/report_data.json`.

---

## Appendix A — Figure list

| Figure | File | Shows |
| --- | --- | --- |
| 1 | `screenshots/01-overview.png` | Overview: 6 KPI tiles, verdict card, overview charts |
| 2 | `screenshots/02-configuration.png` | Scenario presets, configuration form, derived quantities |
| 3 | `screenshots/03-controls.png` | Strategy 1 vs Strategy 2 cards, controller toggle, single run |
| 4 | `screenshots/04-live.png` | Live visualization at step 1 with 8 stat tiles and 4 charts |
| 5 | `screenshots/05-comparison.png` | Comparison KPIs, verdict, energy and comfort charts |
| 6 | `screenshots/06-validation.png` | Validation KPIs, reference conditions, physical checks, charts |
| 7 | `screenshots/07-robustness.png` | Robustness KPIs and sensor-noise charts |
| 8 | `screenshots/08-results.png` | Results & export: dataset card and export cards |
| 9 | `screenshots/09-chart-tooltip.png` | Chart tooltip open on the live indoor/outdoor temperature chart |
| 10 | `screenshots/10-mobile-overview.png` | Mobile (390 × 844) responsive overview |

## Appendix B — Reproduction commands

```powershell
# from the project root
.\.venv\Scripts\python.exe -X utf8 -m pytest
.\.venv\Scripts\python.exe -X utf8 scripts\run_validation.py
.\.venv\Scripts\python.exe -X utf8 scripts\generate_report_data.py
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

## Appendix C — Customising this template

1. **Cover metadata:** replace the bracketed fields in the cover table.
2. **Numbers:** if you change the model, defaults or scenario presets, rerun the two scripts. Update the prose tables in Sections 4–5 from `reports/RESULTS_TABLE.md` (tables §1–7 there map one-to-one to Sections 5.1–5.5 here). Do not edit numbers by hand without regenerating.
3. **Screenshots:** rerun the dashboard with the new configuration and replace the PNGs in `reports/screenshots/` (keep the same file names so figure links keep working).
4. **Voice and length:** the abstract is ~250 words; Sections 1–7 are ~4 500 words. Check your course's page limit and move Appendices or Section 5.4–5.5 details to an annex if needed.
5. **Personal reflection (optional):** if your rubric requires a reflection or teamwork section, add it after Section 7; the material in Section 6 is a good starting point.
6. **Do not remove the limitations.** The honest degraded-comfort results and failure modes are a graded part of the engineering argument, not an appendix.
