# Intelligent Thermal Comfort Control (MP01)

A complete, local engineering mini-project that simulates a single-zone heated room, compares a **conventional thermostat with hysteresis** against an **occupancy-aware rule-based controller with analytical preheating**, and presents every result in a self-contained dashboard.

Everything runs on your machine: a Python/FastAPI backend performs the physics and control calculations, and a dependency-free HTML/CSS/JavaScript dashboard (hand-built SVG charts, no CDNs, no frameworks) visualises and exports the real backend results. Nothing shown in the UI is mocked or hard-coded.

---

## 1. Quick start (Windows)

### Option A — one click / one command

Double-click `run_project.bat`, or from PowerShell in the project folder:

```powershell
cd "C:\Users\assil\Desktop\home auto"
.\run_project.bat
```

The script creates `.venv` if needed, installs `backend\requirements.txt`, starts the backend on `http://127.0.0.1:8000` and opens the dashboard in your default browser. Press `Ctrl+C` in the terminal to stop the server.

### Option B — manual PowerShell commands

```powershell
cd "C:\Users\assil\Desktop\home auto"

# 1. Create an isolated environment (once)
python -m venv .venv

# 2. Install the backend dependencies (once)
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt

# 3. Start the server
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

If you prefer an activated shell:

```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

If PowerShell refuses to run `Activate.ps1`, either call `.\.venv\Scripts\python.exe` directly (as above) or run `Set-ExecutionPolicy -Scope Process Bypass` for the current window only.

### URLs

| What | URL |
| --- | --- |
| Dashboard (9 pages) | <http://127.0.0.1:8000/> |
| Swagger UI (interactive API docs) | <http://127.0.0.1:8000/docs> |
| ReDoc (reference API docs) | <http://127.0.0.1:8000/redoc> |
| OpenAPI schema | <http://127.0.0.1:8000/openapi.json> |
| Health check | <http://127.0.0.1:8000/api/health> |

The dashboard loads the default configuration and automatically runs the full experiment (comparison, validation, robustness) once; it never sends duplicate requests on load.

> The frontend can also be opened directly from disk (`frontend\index.html`) while the backend is running — `frontend/js/api.js` then talks to `http://127.0.0.1:8000/api`, which is explicitly allowed by the local-only CORS policy.

---

## 2. What the project contains

- **Physical plant (no control logic):** single-zone lumped-capacitance model `C·dTᵢ/dt = (Tₒ − Tᵢ)/R + η·P_h·u + Q_int`, integrated with Forward Euler; an exact analytical solution is provided separately for verification.
- **Separate components:** room (`ThermalRoom`), sensor (`T_meas = T_actual + b + ε`, seeded Gaussian noise, common random numbers), virtual heater (`Q_h = η·P·u`, enforceable power limits, never calculates temperature), outdoor temperature profiles (constant or deterministic daily cosine), daily occupancy schedule (wrap-past-midnight supported).
- **Strategy 1 — conventional thermostat with hysteresis:** fixed setpoint 21 °C, ON below 20 °C, OFF above 22 °C, independent of occupancy (baseline).
- **Strategy 2 — occupancy-aware controller:** occupied setpoint 21 °C, setback 17 °C, separate hysteresis bands, preheating inside a lead-time window using the analytical heat-up time, unreachable-target detection, modes `heating / maintaining / setback / preheating / idle`. It only reads the measured temperature and issues an ON/OFF command — it never writes the room temperature.
- **Simulation engine:** deterministic 13-step loop per time step, identical conditions for both controllers (verified at runtime), shortened final partial step, full per-step logging.
- **Metrics:** electrical energy (primary) and delivered thermal energy, occupied comfort % (actual temperature, occupied steps only, step-duration weighted), discomfort duration, degree-hours below/above the comfort band, maximum deviation, average/min/max/std indoor temperature, heater ON time, duty cycle, ON transitions, energy saving % with zero-baseline handling, and an honest verdict that never presents energy savings as an improvement when comfort worsens.
- **Validation:** 7 executable physical checks, open-loop comparison with the analytical solution at Δt = 60 s (tolerance ±0.05 K), and time-step sensitivity at 60 / 30 / 10 s where errors must decrease.
- **Robustness:** sensor noise (none / σ = 0.2 °C / σ = 0.5 °C, fixed seed 42 and common random numbers) and heater power limitation (100 / 75 / 50 / 35 % of rated power, 2000 → 700 W) for both controllers, including unreachable-target detection and comfort degradation.
- **REST API (FastAPI + Pydantic):** `/api/health`, `/api/config`, `/api/scenarios`, `/api/simulate`, `/api/compare`, `/api/validate`, `/api/robustness`; structured 422 errors without tracebacks; CORS restricted to local origins; Swagger at `/docs`.
- **Dashboard (9 pages):** Home, How it works, Configuration (all parameters + editable occupancy schedule), Live simulation (step slider + play/pause + speed, animated room, temperature/mode/energy explorer), Comparison, Validation, Robustness and recovery, Results & export. SVG charts use real backend series with axes, units, legends and pointer tooltips.
- **Exports:** simulation CSV per controller, comparison CSV, validation CSV, robustness CSV, scenario/sensitivity CSVs and a concise Markdown summary — generated in the browser from backend data, or reproducibly via script into `data/exports/`.
- **Reproducible experiments:** `scripts/run_validation.py` and `scripts/generate_report_data.py` regenerate all JSON results, CSV exports, `reports/RESULTS_TABLE.md` and `data/results/report_data.json`.
- **Tests:** 145 automated pytest tests (physical model, components, controllers, metrics, engine, validation/robustness, API).

---

## 3. Headline results (default 24 h winter day)

Conditions: outdoor daily cosine, mean 5 °C, ±3 K, peak 15:00; 24 h, Δt = 60 s; occupancy 07:00–09:00 and 17:00–23:00 (8 h/day); comfort band 20–22 °C evaluated on the **actual** temperature during occupied steps; R = 0.01 K/W, C = 5 000 000 J/K, τ = 50 000 s (13.89 h), P_h = 2000 W, η = 0.95, Q_int = 0 W, Tᵢ(0) = 18 °C; zero sensor noise (seed 42); preheat lead time 360 min.

| Metric | Conventional thermostat | Occupancy-aware | Change (smart − baseline) |
| --- | ---: | ---: | ---: |
| Electrical energy (kWh) | 43.733 | 40.000 | −3.733 (−8.54 %) |
| Delivered thermal energy (kWh) | 41.547 | 38.000 | −3.547 |
| Occupied comfort (%) | 74.58 | 75.00 | +0.42 pp |
| Occupied discomfort (h) | 2.033 | 2.000 | −0.033 |
| Degree-hours below band (K·h) | 0.772 | 2.369 | +1.597 |
| Max comfort deviation (K) | 0.632 | 1.489 | +0.857 |
| Heater ON time (h) | 21.867 | 20.000 | −1.867 |
| Heater activations | 2 | 2 | 0 |
| Unreachable preheat target steps | 0 | 1 | +1 |

**Verdict (from the backend):** `energy_saved_comfort_improved` — 3.733 kWh (8.5 %) less electrical energy and +0.4 percentage points occupied comfort.

**Honest caveats — the controller is not universally better:**

- **Constant 5 °C outdoor scenario:** saving 10.11 % (44.50 → 40.00 kWh) but comfort **drops** from 99.38 % to 80.21 % (−19.17 pp); verdict `energy_saved_comfort_degraded`. With the 360 min lead the morning preheat only brings the room to 19.52 °C by 07:00.
- **Cold snap (mean 0 °C, ±4 K):** both controllers score 0 % occupied comfort (max occupied temperature 19.38 °C smart / 19.70 °C thermostat); saving 8.33 %, verdict `energy_saved_comfort_unchanged`.
- **Mild day (mean 9 °C, ±3 K):** saving 7.69 %, comfort unchanged at 99.58 %.
- **Longer horizons with the same rules:** 48 h → 9.03 % saving, comfort unchanged (87.08 % both); 72 h → 8.96 % saving, comfort −8.26 pp; 168 h → 8.90 % saving, smart comfort 77.74 % versus 95.74 % baseline (−18.01 pp). In the 168 h run, day 1 starts from the initial transient and is 25% below-band during occupied time; days 3–7 settle to about 25–26% below-band per day. The 24 h result must not be generalised to multi-day operation.
- **Preheat lead-time sweep (60–720 min):** 360 min is the only tested value that combines saving with a comfort gain in the 24 h default scenario; shorter leads cause large comfort losses, and 480–720 min plateau at 7.62 % saving / −0.42 pp.
- **Heater power limit:** at 75 % (1500 W) the equilibrium at mean outdoor 5 °C is 19.25 °C, below the comfort band, and both controllers score 0 % comfort. The occupancy-aware controller flags unreachable preheat targets (623 steps at 75 %, 960 at 50 % and 35 %). All power limits are respected.
- **Sensor noise:** occupied comfort is essentially unchanged at σ = 0.2 °C and σ = 0.5 °C, but switching activity rises sharply (thermostat 2 → 3 → 13 activations; occupancy-aware 2 → 3 → 11).

Full tables: [`reports/RESULTS_TABLE.md`](reports/RESULTS_TABLE.md) · machine-readable data: [`data/results/report_data.json`](data/results/report_data.json) · narrative summary: [`data/exports/experiment_summary.md`](data/exports/experiment_summary.md).

---

## 4. Model validation (actual results)

| Check | Result |
| --- | --- |
| Overall status | **passed** |
| Physical checks | 7 / 7 |
| Analytical comparison (Δt = 60 s, ±0.05 K) | 2 / 2 — ON: analytical 22.9342 °C, Euler 22.9353 °C, error 0.00111 K; OFF: analytical 7.3093 °C, Euler 7.3069 °C, error 0.00239 K |
| τ = R·C / equilibria | 50 000 s (13.89 h) / T_eq(OFF) = 5.000 °C, T_eq(ON) = 24.000 °C |
| Time-step sensitivity (60 → 30 → 10 s) | ON error 0.00111 → 0.00055 → 0.00018 K; OFF error 0.00239 → 0.00120 → 0.00040 K; errors decrease monotonically: **yes** |

---

## 5. Tests and reproducible scripts

Run from the project root:

```powershell
# Full test suite (145 tests)
.\.venv\Scripts\python.exe -X utf8 -m pytest

# Regenerate data/results/*.json (validation, robustness, default comparison, scenarios, sensitivity sweeps)
.\.venv\Scripts\python.exe -X utf8 scripts\run_validation.py

# Regenerate data/exports/*, data/results/report_data.json and reports/RESULTS_TABLE.md
.\.venv\Scripts\python.exe -X utf8 scripts\generate_report_data.py

# Run the real-engine 72 h heater-power recovery test
.\.venv\Scripts\python.exe -X utf8 scripts\recovery_test.py
```

`-X utf8` is recommended on Windows so that `°C`, `τ` and `η` print correctly in the console (the UTF-8 files themselves are unaffected).

Test breakdown: `test_api.py` 41 · `test_components.py` 18 · `test_controllers.py` 21 · `test_metrics.py` 11 · `test_simulation.py` 15 · `test_thermal_model.py` 24 · `test_validation.py` 13. See [`docs/TESTING_AND_VALIDATION.md`](docs/TESTING_AND_VALIDATION.md).

---

## 6. API overview

Base URL: `http://127.0.0.1:8000`. Interactive documentation: `/docs` (Swagger UI) and `/redoc`.

| Method | Path | Body | Purpose |
| --- | --- | --- | --- |
| GET | `/api/health` | — | Status, version 1.0.0, controller list, scenario count, default scenario id |
| GET | `/api/config` | — | Validated default configuration (same shape as `config/default.json`) |
| GET | `/api/scenarios` | — | Scenario presets with fully resolved configurations |
| POST | `/api/simulate` | `{ "controller": "thermostat" \| "occupancy_aware", "config": { … } }` (`config` optional) | One closed-loop simulation with full series and metrics |
| POST | `/api/compare` | `{ "config": { … } }` or empty body | Runs both controllers on identical conditions; returns series, metrics, comparisons, verdict |
| POST | `/api/validate` | `{ "config": { … } }` or empty body | Physical checks, analytical comparison, time-step sensitivity |
| POST | `/api/robustness` | `{ "config": { … } }` or empty body | Sensor-noise and heater-power limitation experiments for both controllers |
| GET | `/api/recovery` | — | Saved 72 h heater-power fault/restoration summary |
| GET | `/api/recovery/csv` | — | Download the recovery per-step CSV |
| GET | `/api/recovery/plot` | — | Recovery temperature plot PNG |

Validation errors return HTTP 422 with a friendly `detail` string and a structured list, for example:

```json
{
  "detail": "Invalid request: config.physical.heater_power_w: Input should be greater than or equal to 0",
  "errors": [{ "field": "config.physical.heater_power_w", "message": "Input should be greater than or equal to 0" }]
}
```

Unknown failures return a safe HTTP 500 JSON message; tracebacks are only logged on the server console. CORS is limited to local origins (`localhost` / `127.0.0.1` on ports 8000, 5500, 8080, 3000 and `null` for `file://`).

PowerShell example:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/compare -ContentType 'application/json' -Body '{}'
```

---

## 7. Project structure

```text
home auto/
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                  FastAPI app factory, error handlers, CORS, static frontend
│   │   ├── config.py                Pydantic configuration models + JSON loaders + overrides
│   │   ├── schemas.py               API request/response models
│   │   ├── api/
│   │   │   ├── configuration.py     GET /api/health, /api/config, /api/scenarios
│   │   │   └── simulation.py        POST /api/simulate, /api/compare, /api/validate, /api/robustness
│   │   ├── models/
│   │   │   ├── thermal_room.py      Single-zone ODE, Forward Euler, analytical solution, heat-up time
│   │   │   ├── sensor.py            T_meas = T_actual + b + ε (seeded, common random numbers)
│   │   │   ├── heater.py            Q_h = η·P·u, power limit, step energy
│   │   │   └── environment.py       Outdoor profiles + occupancy schedule
│   │   ├── controllers/
│   │   │   ├── base_controller.py   Shared interface (ControlInput, ControlDecision, OperatingMode)
│   │   │   ├── thermostat.py        Strategy 1 — conventional hysteresis thermostat
│   │   │   └── occupancy_aware.py   Strategy 2 — occupancy-aware controller with preheating
│   │   ├── simulation/
│   │   │   ├── engine.py            13-step engine loop, run_simulation, run_comparison
│   │   │   ├── metrics.py           Energy/comfort/temperature metrics, comparison + verdict
│   │   │   └── scenarios.py         Scenario summary helper
│   │   └── validation/
│   │       ├── model_validation.py  Physical checks, analytical comparison, time-step study
│   │       └── robustness.py        Sensor-noise and heater-power experiments
│   └── tests/                       conftest + 7 test modules (145 tests)
├── config/
│   ├── default.json                 Default physical/controller/environment configuration
│   └── scenarios.json               4 scenario presets (default_24h, constant_outdoor_5c, cold_snap, mild_day)
├── frontend/
│   ├── index.html                   Static shell, 9 pages
│   ├── assets/favicon.svg
│   ├── css/style.css                Complete responsive stylesheet
│   └── js/
│       ├── api.js                   Fetch wrapper + error model
│       ├── charts.js                SVG chart library (line, step, bar, tooltips)
│       ├── dashboard.js             Form, cards, renderers, CSV/Markdown builders
│       └── app.js                   State, boot sequence, events, exports
├── scripts/
│   ├── report_common.py             Shared export/markdown builders
│   ├── run_validation.py            Writes data/results/*.json
│   └── generate_report_data.py      Writes data/exports/*, report_data.json, reports/RESULTS_TABLE.md
├── data/
│   ├── results/                     JSON results from the scripts (real outputs)
│   └── exports/                     CSV/Markdown exports from the scripts (real outputs)
├── docs/
│   ├── ENGINEERING_MODEL.md         Equations, controller logic, engine loop, metrics, methodology
│   ├── PROJECT_DOCUMENTATION.md     Architecture, modules, API reference, design decisions
│   ├── USER_GUIDE.md                Dashboard walkthrough, workflows, exports, troubleshooting
│   ├── TESTING_AND_VALIDATION.md    Actual test/validation/robustness/UI verification results
│   └── REQUIREMENTS_TRACEABILITY.md Requirement → implementation → evidence checklist
├── reports/
│   ├── REPORT_TEMPLATE.md           Engineering report template with actual results pre-filled
│   ├── RESULTS_TABLE.md             Auto-generated results tables (from scripts/generate_report_data.py)
│   ├── PRESENTATION_OUTLINE.md      Slide-by-slide presentation plan
│   ├── DEMO_SCRIPT.md               Live demonstration script
│   ├── SCREENSHOTS.md               Screenshot list and what each image shows
│   └── screenshots/                 10 PNG screenshots captured from the running dashboard
├── run_project.bat                  One-command Windows launcher
├── pytest.ini                       pytest configuration (pythonpath = backend)
├── .gitignore
└── README.md
```

---

## 8. Configuration reference (defaults)

| Group | Parameter | Default | Meaning |
| --- | --- | --- | --- |
| Physical | `initial_indoor_temperature_c` | 18 °C | Indoor temperature at t = 0 |
| Physical | `thermal_resistance_k_per_w` | 0.01 K/W | Envelope resistance R |
| Physical | `thermal_capacitance_j_per_k` | 5 000 000 J/K | Lumped thermal capacitance C |
| Physical | `heater_power_w` | 2000 W | Rated electrical heater power P_h |
| Physical | `heater_efficiency` | 0.95 | Efficiency η ∈ (0, 1] |
| Physical | `internal_heat_gains_w` | 0 W | Constant internal gains Q_int |
| Simulation | `duration_hours` | 24 h | 1–168 h; daily patterns repeat |
| Simulation | `time_step_seconds` | 60 s | Must satisfy Δt < 2·R·C (stability) |
| Outdoor | `profile` | `daily_sine` | `constant` or `daily_sine` |
| Outdoor | `mean_temperature_c` / `amplitude_c` / `peak_hour` | 5 °C / 3 K / 15 h | Daily cosine `Tₒ(t) = mean + A·cos(2π(h − h_peak)/24)` |
| Outdoor | `constant_temperature_c` | 5 °C | Used when `profile = "constant"` |
| Sensor | `noise_std_c` / `bias_c` / `seed` | 0 °C / 0 °C / 42 | Gaussian noise, constant bias, reproducible seed |
| Comfort | `lower_c` / `upper_c` | 20 / 22 °C | Evaluation band (never used for control) |
| Schedule | `occupancy_schedule` | 07:00–09:00, 17:00–23:00 | Daily occupied periods; wrap-past-midnight allowed; overlaps/empty rejected |
| Thermostat | `setpoint_c` / `lower_threshold_c` / `upper_threshold_c` | 21 / 20 / 22 °C | ON below lower, OFF above upper, fixed regardless of occupancy |
| Occupancy-aware | `occupied_setpoint_c` / `setback_setpoint_c` | 21 / 17 °C | Occupied target / unoccupied setback |
| Occupancy-aware | `occupied_hysteresis_band_c` / `unoccupied_hysteresis_band_c` | 1.0 / 0.5 K | Half-bands: switching thresholds = setpoint ± half-band |
| Occupancy-aware | `preheat_lead_time_minutes` | 360 min | Earliest preheat start before occupancy (0–720 min) |

All ranges and cross-field rules (lower < setpoint < upper, setback ≤ occupied setpoint, Δt < 2RC, Δt ≤ duration, non-overlapping schedule) are enforced in both the browser and the backend Pydantic models.

---

## 9. Scenario presets (`config/scenarios.json`)

| Id | Name | Overrides on defaults |
| --- | --- | --- |
| `default_24h` | Default winter day (24 h) | none (reference experiment) |
| `constant_outdoor_5c` | Constant outdoor 5 °C (24 h) | outdoor profile `constant`, 5 °C |
| `cold_snap` | Cold snap (24 h) | outdoor mean 0 °C, amplitude 4 K |
| `mild_day` | Mild day (24 h) | outdoor mean 9 °C, amplitude 3 K |

---

## 10. Documentation

| Document | Contents |
| --- | --- |
| [`docs/ENGINEERING_MODEL.md`](docs/ENGINEERING_MODEL.md) | Governing equations, analytical solution, component models, controller algorithms, engine step order, metric definitions, validation and robustness methodology, assumptions and limitations |
| [`docs/PROJECT_DOCUMENTATION.md`](docs/PROJECT_DOCUMENTATION.md) | Architecture, module responsibilities, full API reference with examples, configuration system, frontend architecture, error handling, design decisions |
| [`docs/USER_GUIDE.md`](docs/USER_GUIDE.md) | Dashboard tour, configuration and scenario workflows, live explorer, validation/robustness reading guide, exports, API usage, troubleshooting |
| [`docs/TESTING_AND_VALIDATION.md`](docs/TESTING_AND_VALIDATION.md) | Actual test results (145 passed), what each test file covers, model validation and robustness results, sensitivity studies, browser UI verification |
| [`docs/REQUIREMENTS_TRACEABILITY.md`](docs/REQUIREMENTS_TRACEABILITY.md) | Requirement-by-requirement traceability to implementation files, tests and measured evidence |
| [`reports/REPORT_TEMPLATE.md`](reports/REPORT_TEMPLATE.md) | Engineering report structure with actual results pre-filled |
| [`reports/RESULTS_TABLE.md`](reports/RESULTS_TABLE.md) | All result tables, auto-generated from the backend |
| [`reports/PRESENTATION_OUTLINE.md`](reports/PRESENTATION_OUTLINE.md) | Presentation outline |
| [`reports/DEMO_SCRIPT.md`](reports/DEMO_SCRIPT.md) | Step-by-step live demo script |
| [`reports/SCREENSHOTS.md`](reports/SCREENSHOTS.md) | Screenshot list (`reports/screenshots/`) |

---

## 11. Known limitations and honest modelling notes

- **Lumped single-zone model:** one air/fabric temperature node, constant R and C, no solar gains through windows, no humidity, no thermal stratification, no HVAC dynamics beyond a binary heater.
- **Heater:** ideal ON/OFF with constant efficiency; no minimum ON/OFF time, no start-up losses. Sensor noise therefore translates directly into extra switching.
- **Sensor:** Gaussian white noise plus constant bias only; a persistent bias is not estimated or compensated.
- **Preheat estimator:** uses the analytical step response with the *current* outdoor temperature held constant and full heater power; future weather is unknown to the controller. It does not model the future setback heat loss explicitly, so with a short lead time (≤ 240 min in the default scenario) the room may still be below the comfort band when occupancy starts.
- **Fixed rules, not optimisation:** the occupancy-aware controller is a transparent rule set, not an MPC or learning controller. Its default 360 min lead time was chosen from the sensitivity study for the 24 h default scenario and is not universally optimal (see constant 5 °C, 72 h/168 h and low-power cases).
- **Comfort is a band metric:** occupied comfort % counts time inside the 20–22 °C band; it does not measure PMV/PPD, draught or air quality. Degree-hours and maximum deviation are reported alongside so that small comfort losses are not hidden by the percentage.
- **Simulation horizon:** 1–168 h; daily weather and occupancy patterns repeat, and there is no inter-day weather variability.
- **No persistence/database:** results live in browser memory until exported; scenario presets live in `config/scenarios.json`.

---

## 12. Troubleshooting

| Symptom | Fix |
| --- | --- |
| Dashboard shows **Backend offline** | Make sure the uvicorn command is still running in a terminal and that port 8000 is free; click **Retry connection** in the alert. |
| `[ERROR] Python was not found on PATH` from `run_project.bat` | Install Python 3.10+ (tested with 3.12.10), tick "Add python.exe to PATH" in the installer, reopen the terminal. |
| Port 8000 already in use | Find and stop the other process: `Get-NetTCPConnection -LocalPort 8000 -State Listen \| ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }`, then restart. |
| PowerShell cannot run `Activate.ps1` | Use `.\.venv\Scripts\python.exe ...` directly instead of activating. |
| Garbled `°C` in the console on Windows | Run Python with `-X utf8` and/or `chcp 65001` (the JSON/CSV/Markdown files are UTF-8 regardless). |
| `ImportError` when starting uvicorn | Start from the project root and keep `--app-dir backend`, or install dependencies with `.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt`. |
| Browser shows old JS/CSS after an update | Hard-refresh with `Ctrl+F5`. |

---

## 13. Environment

- Tested on Windows with Python 3.12.10 and package versions resolved from `backend/requirements.txt` (FastAPI, Uvicorn, Pydantic 2, pytest, httpx).
- Frontend: any modern browser (tested headless with Microsoft Edge via Playwright); no Node.js, no build step, no external network access required at runtime.
- No paid services, no API keys, no external CDNs.
#   I n t e l l i g e n t - T h e r m a l - C o m f o r t - C o n t r o l  
 