# Project Documentation — Intelligent Thermal Comfort Control (MP01)

**Project:** Intelligent Thermal Comfort Control  
**Project ID:** MP01 — Smart-Building Control  
**Team Members:** Assil Anoune and Ahmed Aziz

This document describes the software architecture, module responsibilities, configuration system, REST API, frontend design, data flows and design decisions. For the equations and controller logic see [`ENGINEERING_MODEL.md`](ENGINEERING_MODEL.md); for measured results see [`TESTING_AND_VALIDATION.md`](TESTING_AND_VALIDATION.md) and [`../reports/RESULTS_TABLE.md`](../reports/RESULTS_TABLE.md).

---

## 1. Purpose and scope

The system is a local engineering workbench for a single-zone heating problem:

1. **Physical simulation** of one heated room with a deterministic outdoor profile, occupancy schedule, sensor model (bias + seeded Gaussian noise) and a power-limited binary heater.
2. **Two interchangeable controllers** behind one interface: a conventional thermostat with hysteresis (baseline) and an occupancy-aware rule-based controller with analytical preheating.
3. **Fair comparison** of both controllers on identical conditions with energy and comfort metrics and an honest verdict.
4. **Verification and robustness** experiments: physical checks, analytical comparison, time-step sensitivity, sensor-noise robustness and heater power limitation.
5. **Interactive dashboard** (eight pages, animated SVG scenes and exports) and a documented REST API with Swagger/ReDoc.

The backend is the single source of truth. The dashboard never computes physics or control; it renders API responses, builds exports from them and shows errors faithfully.

---

## 2. High-level architecture

```text
                         ┌────────────────────────────────────────────┐
                         │  Browser — frontend/ (HTML + CSS + JS)     │
                         │  index.html · style.css · api.js           │
                         │  charts.js · dashboard.js · app.js         │
                         │  no frameworks · no CDNs · SVG charts      │
                         └───────────────────┬────────────────────────┘
                                             │ fetch (JSON, same origin /api)
                                             ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│  FastAPI application — backend/app/main.py                                   │
│  CORS (local origins) · structured validation errors · safe 500 handler      │
│  StaticFiles("/") serves frontend/ · /docs Swagger · /redoc ReDoc            │
│                                                                              │
│  api/configuration.py   GET  /api/health · /api/config · /api/scenarios      │
│  api/simulation.py      POST /api/simulate · /api/compare · /api/validate    │
│                              · /api/robustness                               │
│  schemas.py             Pydantic request/response models                     │
└───────────────────────────────┬──────────────────────────────────────────────┘
                                │
        ┌───────────────────────┼───────────────────────────┐
        ▼                       ▼                           ▼
┌─────────────────┐   ┌──────────────────────┐   ┌───────────────────────────┐
│ config.py       │   │ simulation/          │   │ validation/               │
│ Pydantic config │   │ engine.py            │   │ model_validation.py       │
│ default.json    │   │ metrics.py           │   │ robustness.py             │
│ scenarios.json  │   │ scenarios.py         │   │                           │
└─────────────────┘   └───────┬──────────────┘   └────────────┬──────────────┘
                              │                               │
                              ▼                               ▼
                   ┌──────────────────────────────────────────────────┐
                   │ models/                    controllers/          │
                   │ thermal_room.py            base_controller.py    │
                   │ sensor.py                  thermostat.py          │
                   │ heater.py                  occupancy_aware.py    │
                   │ environment.py                                   │
                   └──────────────────────────────────────────────────┘
```

Key boundaries:

- **`models/`** contains physical/environmental models only. No model imports a controller or contains control rules. Only `ThermalRoom.step` changes the indoor temperature.
- **`controllers/`** contains decision rules only. A controller receives `ControlInput` (measured temperature, time, occupancy, outdoor temperature, plant limits, scheduled time to next occupancy) and returns a `ControlDecision` with a binary heater command, target, mode and diagnostic fields. Controllers never import or mutate the room, heater or sensor.
- **`simulation/engine.py`** is the only orchestrator; it wires models and a controller together in the fixed 13-step order.
- **`validation/`** runs controlled experiments on top of the engine/models and returns honest pass/fail evidence.
- **`api/`** validates requests with Pydantic and delegates to the modules above; no business logic lives in route handlers.

---

## 3. Directory layout and module responsibilities

```text
backend/
├── requirements.txt          fastapi, uvicorn, pydantic, pytest, httpx (range pins)
├── app/
│   ├── __init__.py           __version__ = "1.0.0"
│   ├── main.py               create_app(), CORS, exception handlers, routers, StaticFiles, /docs, /redoc
│   ├── config.py             PhysicalConfig, SimulationConfig, OutdoorTemperatureConfig, OccupancyPeriod,
│   │                         SensorConfig, ComfortConfig, ThermostatConfig, OccupancyAwareConfig,
│   │                         ControllersConfig, ExperimentConfig, Scenario; load_default_config(),
│   │                         apply_overrides(), load_scenarios(), deep_merge(), PROJECT_ROOT
│   ├── schemas.py            Request/response models for all endpoints (SimulationRequest, ExperimentRequest,
│   │                         HealthResponse, ScenarioListResponse, SimulationResponse, MetricsModel,
│   │                         ComparisonResponse, ValidationResponse, RobustnessResponse, …)
│   ├── api/
│   │   ├── configuration.py  GET /api/health, GET /api/config, GET /api/scenarios
│   │   └── simulation.py     POST /api/simulate, POST /api/compare, POST /api/validate, POST /api/robustness
│   ├── models/
│   │   ├── thermal_room.py   validate_thermal_parameters, equilibrium_temperature_c, analytical_temperature_c,
│   │   │                     heating_time_to_target_s, ThermalRoom (heat transfer, net power, derivative,
│   │   │                     equilibrium, Forward Euler step, analytical helper)
│   │   ├── sensor.py         TemperatureSensor (bias, Gaussian noise, seeded RNG, common random numbers)
│   │   ├── heater.py         VirtualHeater (efficiency, power limit, commanded state, step energy), HeaterStepEnergy
│   │   └── environment.py    OutdoorTemperatureProfile (constant, daily_sine), OccupancySchedule
│   │                         (parse/format clock, merge, overlap validation, wrap past midnight,
│   │                         is_occupied, seconds_until_next_occupied)
│   ├── controllers/
│   │   ├── base_controller.py  OperatingMode, ControlInput, ControlDecision, BaseController
│   │   ├── thermostat.py       ConventionalThermostat (Strategy 1)
│   │   ├── occupancy_aware.py  OccupancyAwareController (Strategy 2)
│   │   └── __init__.py         CONTROLLER_IDS, CONTROLLER_DISPLAY_NAMES, create_controller()
│   ├── simulation/
│   │   ├── engine.py         SERIES_KEYS, SimulationResult, validate_time_step, run_simulation,
│   │   │                     run_comparison, _verify_identical_conditions
│   │   ├── metrics.py        energy_saving_percent, compute_metrics, compare_metrics (energy/comfort/
│   │   │                     secondary comparisons, verdict and summary statements)
│   │   └── scenarios.py      describe_experiment(config) summary used by comparison responses
│   └── validation/
│       ├── model_validation.py  run_model_validation: physical checks, analytical comparison,
│       │                        time-step sensitivity, summary counts
│       └── robustness.py        run_robustness_experiments: sensor noise levels, heater power levels,
│                                reachability flags, power-limit checks
└── tests/                    conftest.py + 7 test modules, 146 tests (see TESTING_AND_VALIDATION.md)
```

Other top-level folders:

| Path | Purpose |
| --- | --- |
| `config/default.json` | Default experiment configuration loaded by `/api/config` and used when a request omits `config` |
| `config/scenarios.json` | Scenario presets: id, name, description and nested `overrides` on the default config |
| `frontend/` | Static dashboard served by FastAPI at `/` |
| `scripts/report_common.py` | Shared helpers that call the real backend and build CSV/Markdown exports and results tables |
| `scripts/run_validation.py` | CLI that writes `data/results/*.json` |
| `scripts/generate_report_data.py` | CLI that writes `data/exports/*`, `data/results/report_data.json`, `reports/RESULTS_TABLE.md` |
| `data/results/` | Generated JSON results (validation, robustness, comparisons, sensitivity, report data) |
| `data/exports/` | Generated CSV and Markdown exports mirroring the dashboard's download buttons |
| `docs/`, `reports/` | Documentation, report template, presentation outline, demo script, screenshot list, results table, screenshots |
| `run_project.bat` | Windows launcher: venv, dependencies, uvicorn, open browser |

---

## 4. Request lifecycle and data flow

Example: `POST /api/compare` with `{ "config": { … } }`

1. **Request parsing:** FastAPI validates the JSON body against `ExperimentRequest`. `config` is optional; if provided, `ExperimentConfig` validates every physical, simulation, comfort and controller parameter (types, ranges, cross-field constraints, Euler stability, schedule validity).
2. **Validation failure:** Pydantic raises `RequestValidationError`; the handler in `main.py` maps every error to `{ "field": "config.<path>", "message": "<pydantic msg>" }`, joins the first five into a human-readable `detail` string prefixed with `"Invalid request: "`, and returns HTTP 422. No traceback is returned.
3. **Resolution:** `_resolve_config` returns the supplied config or `load_default_config()` from `config/default.json`.
4. **Execution:** `run_comparison(config)` runs `run_simulation(config, "thermostat")` and `run_simulation(config, "occupancy_aware")`, then `compare_metrics(...)` and `_verify_identical_conditions(...)`.
5. **Response shaping:** `ComparisonResponse` validates the full JSON payload (config, conditions, identical-condition checks, both simulation results with series and metrics, energy/comfort/secondary comparisons, summary), guaranteeing a stable contract for the frontend and any API client.
6. **Frontend use:** `app.js` stores the response and calls renderers in `dashboard.js`; charts are drawn in `charts.js`; exports are built from the same in-memory response.

Other endpoints follow the same pattern. In particular `/api/validate` and `/api/robustness` also accept an empty body and use the default configuration.

---

## 5. Configuration system

- **Location:** `PROJECT_ROOT = Path(__file__).resolve().parents[2]` (`backend/app/config.py`), so `config/`, `frontend/` and `data/` are found regardless of the current working directory.
- **Models:** all config classes are Pydantic v2 models with `frozen=True` and `extra="forbid"` — unknown keys are rejected, and validated configs are immutable.
- **Ranges and invariants:**

| Model | Field | Rule |
| --- | --- | --- |
| `PhysicalConfig` | `initial_indoor_temperature_c` | [−20, 50] °C |
| | `thermal_resistance_k_per_w` | (0, 10] K/W |
| | `thermal_capacitance_j_per_k` | [1e4, 1e9] J/K |
| | `heater_power_w` | [0, 20000] W |
| | `heater_efficiency` | (0, 1] |
| | `internal_heat_gains_w` | [0, 5000] W |
| `OutdoorTemperatureConfig` | `profile` | `constant` or `daily_sine` |
| | `constant_temperature_c`, `mean_temperature_c` | [−50, 50] °C |
| | `amplitude_c` | [0, 30] K |
| | `peak_hour` | [0, 24] h |
| `SensorConfig` | `noise_std_c` | [0, 5] °C |
| | `bias_c` | [−5, 5] °C |
| | `seed` | [0, 2 147 483 647] |
| `OccupancyPeriod` | `start`, `end` | `HH:MM` 24-hour clock; normalized; empty/overlapping periods rejected; wrap past midnight allowed; adjacent periods merged |
| `SimulationConfig` | `duration_hours` | [1, 168] h |
| | `time_step_seconds` | [1, 3600] s |
| | `occupancy_schedule` | at least 1 valid period |
| `ComfortConfig` | `lower_c`, `upper_c` | [5, 35] °C; `lower_c < upper_c` |
| `ControllersConfig` | `minimum_switch_interval_s` | [0, 3600] s; default 300 s; shared by both controllers |
| `ThermostatConfig` | `setpoint_c`, `lower_threshold_c`, `upper_threshold_c` | [5, 35] °C; `lower < setpoint < upper` |
| `OccupancyAwareConfig` | `occupied_setpoint_c`, `setback_setpoint_c` | [5, 35] °C; `setback ≤ occupied` |
| | `occupied_hysteresis_band_c`, `unoccupied_hysteresis_band_c` | [0.05, 5] K |
| | `preheat_lead_time_minutes` | [0, 720] min |
| `ExperimentConfig` | numerical setup | `time_step_seconds < 2·R·C` and `time_step_seconds ≤ duration_s` |

- **Scenario presets:** `load_scenarios()` reads the default JSON, applies each entry's `overrides` via `deep_merge` and validates the resulting `ExperimentConfig`. Duplicate scenario ids or invalid overrides raise an error at load time (and are covered by tests). The default scenario id exposed by `/api/health` is `default_24h`.
- **Overrides helper:** `apply_overrides(config, overrides)` is used by the scripts for sensitivity sweeps (preheat lead time, duration).
- **Browser mirror:** the dashboard's form performs the same range checks (`dashboard.js` field definitions) before sending a request, and maps backend 422 errors back onto fields. The backend remains authoritative.

---

## 6. REST API reference

Base URL `http://127.0.0.1:8000`. All API responses are JSON. The interactive contract is at `/docs` (Swagger UI), `/redoc` (ReDoc) and `/openapi.json`.

### 6.1 `GET /api/health`

Returns service status and metadata used by the dashboard sidebar.

```json
{
  "status": "ok",
  "service": "Intelligent Thermal Comfort Control API",
  "version": "1.0.0",
  "controllers": [
    { "id": "thermostat", "name": "Conventional thermostat with hysteresis" },
    { "id": "occupancy_aware", "name": "Occupancy-aware intelligent controller" }
  ],
  "scenario_count": 4,
  "default_scenario_id": "default_24h"
}
```

### 6.2 `GET /api/config`

Returns the validated default configuration (`{"physical": …, "simulation": …, "comfort": …, "controllers": …}`), identical in shape to `config/default.json`. The dashboard uses it to populate the configuration form and the controller descriptions.

### 6.3 `GET /api/scenarios`

Returns `{ "scenarios": [ { "id", "name", "description", "config" }, … ] }` — four presets with fully resolved configurations (`default_24h`, `constant_outdoor_5c`, `cold_snap`, `mild_day`).

### 6.4 `POST /api/simulate`

Request (`SimulationRequest`): `controller` ∈ {`thermostat`, `occupancy_aware`} (default `occupancy_aware`), optional `config` (`ExperimentConfig`). An empty body `{}` runs the default configuration.

Response (`SimulationResponse`):

| Field | Meaning |
| --- | --- |
| `controller`, `controller_name`, `controller_parameters` | Controller id, display name and its parameter values |
| `config` | Fully resolved configuration used |
| `series` | Object of 15 equal-length arrays (see `SERIES_KEYS` in `ENGINEERING_MODEL.md` §5) |
| `metrics` | All metrics from `compute_metrics` plus controller id/name |
| `final_indoor_temperature_c` | True room temperature after the final step |
| `steps` | Number of logged steps |

### 6.5 `POST /api/compare`

Request (`ExperimentRequest`, optional body): `{ "config": { … } }`. Empty body or `{}` uses the default config.

Response (`ComparisonResponse`):

| Field | Meaning |
| --- | --- |
| `config`, `conditions` | Resolved config and a human-readable summary of the experiment conditions |
| `identical_conditions` | `{ "all_identical": bool, "checks": { same_initial_indoor_temperature, same_outdoor_temperature_series, same_occupancy_series, same_time_grid, same_step_durations } }` |
| `baseline`, `alternative` | Full `SimulationResponse` for `thermostat` (baseline) and `occupancy_aware` (alternative) |
| `energy_comparison` | Baseline/alternative electrical and thermal energy, difference (kWh), saving % (null if baseline is 0), outcome |
| `comfort_comparison` | Comfort %, discomfort seconds, degree-hours below/above, max deviation, differences, outcome (`improved` / `unchanged` / `degraded` within ±0.05 pp) |
| `other_comparisons` | Baseline/alternative/difference for 11 secondary metrics (average/min/max/std/final temperature, heater ON hours, activations, duty cycle, discomfort hours, degree-hours below/above) |
| `summary` | `verdict`, `energy_statement`, `comfort_statement`, `overall_statement`, `notes` |

### 6.6 `POST /api/validate`

Request: optional `{ "config": { … } }`. Response (`ValidationResponse`):

- `status`: `"passed"` or `"failed"`;
- `reference_conditions`: outdoor profile/temperature, duration, time step, time-step levels, tolerance;
- `physical`: the physical config used; `physical_checks`: list of `{ id, name, passed, detail }`;
- `analytical_comparison`: time constant, equilibria, tolerance, `cases` (analytical vs numerical final temperatures, absolute/relative errors, within tolerance, pass), `passed`;
- `time_step_sensitivity`: `steps` (per Δt: `stable`, per-case results), `errors_decrease_as_step_shrinks`, `convergence_by_case`, `all_within_tolerance`, `passed`;
- `summary_counts`: physical passed/total, analytical passed/total, time-step passed.

### 6.7 `POST /api/robustness`

Request: optional `{ "config": { … } }`. Response (`RobustnessResponse`):

- `config`: resolved config used;
- `sensor_noise`: `seed`, `bias_c`, `levels[]` (id, label, `noise_std_c`, `bias_c`, `seed`, per-controller metrics, `change_vs_no_noise` per controller), `note`;
- `power_limitation`: `nominal_heater_power_w`, `heater_efficiency`, `mean_outdoor_temperature_c`, `levels[]` (id, label, `power_fraction`, `heater_power_w`, `max_electrical_power_w`, `max_thermal_power_w`, equilibrium temperature, reachability flags, per-controller metrics with observed power maxima, `power_limit_respected`, `unreachable_target_steps`), `all_power_limits_respected`, `note`.

### 6.8 Recovery artifacts

- `GET /api/recovery` returns the saved 72 h recovery summary JSON.
- `GET /api/recovery/csv` downloads `recovery_test.csv`.
- `GET /api/recovery/plot` serves `recovery_test.png`.

These endpoints expose files generated by `scripts/recovery_test.py`; they do not
run a separate implementation. The 404/500 responses are handled through
`HTTPException` and the existing FastAPI error handling.

### 6.9 Errors

| Status | When | Body |
| --- | --- | --- |
| 400 | `ValueError` raised during processing (e.g. defensive input checks) | `{ "detail": "<message>" }` |
| 404 | Unknown API path | `{ "detail": "Not Found" }` (FastAPI default JSON 404) |
| 422 | Request body / config / query validation failure | `{ "detail": "Invalid request: <field>: <message>; …", "errors": [ { "field": "config.<path>", "message": "…" } ] }` |
| 500 | Missing config file on the server, or any unhandled exception | `{ "detail": "A required configuration file is missing on the server." }` or `{ "detail": "Internal server error while processing the request. Check the backend console for details." }` — full traceback is logged only on the server |

CORS: `allow_origins` is a fixed list of local origins (`http://localhost:8000`, `http://127.0.0.1:8000`, ports 5500, 8080, 3000, and `"null"` for `file://`), methods `GET, POST, OPTIONS`, headers `Content-Type`, credentials disabled. No wildcard origin.

Example requests:

```powershell
# Default comparison
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/compare -ContentType 'application/json' -Body '{}'

# Single thermostat run with defaults
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/simulate -ContentType 'application/json' -Body '{"controller":"thermostat"}'

# Validation and robustness
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/validate -ContentType 'application/json' -Body '{}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/robustness -ContentType 'application/json' -Body '{}'
```

---

## 7. Frontend architecture

The frontend is plain HTML5, CSS3 and JavaScript (ES2017+), organised as four IIFEs loaded with `defer` in `index.html`:

| File | Global | Responsibility |
| --- | --- | --- |
| `js/api.js` | `window.ThermalApi` | `resolveApiBase()` (same-origin `/api` when served on port 8000, `http://127.0.0.1:8000/api` for `file://` or other local static ports), `request()` with timeouts (5 s health, 45 s others) and abort, `ApiError` carrying `status`, `errors[]`, `offline`, `url`; methods `health`, `getConfig`, `getScenarios`, `simulate`, `compare`, `validate`, `robustness`, `recovery` |
| `js/charts.js` | `window.Charts` | SVG chart library: `renderLineChart` (multi-series lines, occupancy/comfort bands, horizontal reference lines, live cursor), `renderStepChart` (digital ON/OFF), `renderBarChart` (grouped bars with optional reference lines), `renderGroupedBars`-style helpers for robustness; axes, ticks, units, legends, pointer tooltips (mouse/pen/touch via Pointer Events), responsive `viewBox`, accessible `role="img"` labels |
| `js/dashboard.js` | `window.Dash` | Form schema and `buildConfigForm()`, local validation, derived preview tiles, schedule editor (`readSchedule`, `scheduleRowHtml`, `parseClock`), controller cards, live stats and chart mounting, comparison tables and KPI cards, validation panels, robustness tables, results/export cards, CSV and Markdown builders (`buildSimulationCsv`, `buildComparisonCsv`, `buildValidationCsv`, `buildRobustnessCsv`, `buildSummaryMarkdown`), `mapServerErrors()`, error/empty/offline state renderers |
| `js/app.js` | (IIFE, no global) | Application state, boot sequence, event delegation for every action, loading and error states, timeline playback, navigation scroll-spy, health polling, export downloads, form dirty tracking |

### 7.1 Page structure

`index.html` defines a sidebar (brand, eight anchor links, backend status pill, links
to `/docs`, `/redoc`, `/api/health`), a top bar with **Run full experiment**, a
global alert region, and eight page sections:

1. `#overview` — Home: headline KPIs, verdict, animated house graphic and result cards.
2. `#how-it-works` — Animated closed-loop feedback diagram.
3. `#configuration` — Scenario presets, physical/controller/sensor form fields,
   shared minimum switching interval, occupancy schedule and live derived quantities.
4. `#live` — Live simulation: controller selector, timeline slider, play/pause,
   speed controls, real-series room scene, thermometer, heater glow, occupant,
   outward heat-loss arrows and synchronized SVG charts.
5. `#comparison` — Baseline versus smart-controller KPIs, verdict, charts and metric table.
6. `#validation` — Physical checks, analytical comparison and time-step sensitivity.
7. `#robustness` — Sensor-noise, power-limit and 72 h recovery results.
8. `#results` — Downloadable result files and summary.

### 7.2 Application state and boot sequence (`app.js`)

State object (conceptual): `initializing`, `online`, `health`, `defaultConfig`, `config`, `scenarios`, `activeScenarioId`, `scenarioLabel`, `appliedAt`, `formDirty`, `singleStale`, `activeController`, `live`, `liveSource` (`comparison` | `single` | `null`), `comparison`, `validation`, `robustness`, `status` (per request), `errors`, `busy`, `timeline`.

Boot:

1. In parallel: `GET /api/health`, `GET /api/config`, `GET /api/scenarios` (no duplicate requests).
2. Build the configuration form, pick the scenario referenced by `health.default_scenario_id` (`default_24h`), populate the form.
3. Run the full experiment once: `POST /api/compare`, `POST /api/validate`, `POST /api/robustness` in parallel with loading states.
4. On success: store results, set `live` to the comparison's occupancy-aware alternative (`liveSource = "comparison"`), reset the timeline to step 0, render every section.
5. `POST /api/simulate` is **not** called on load (verified by request log); it is only used by **Run single controller**.

A full experiment triggered later (scenario click, Apply & run, Run full experiment) uses the same three parallel POSTs; **Run single controller** calls only `/api/simulate` for the selected controller and switches the live view and "live simulation" export to that run, while comparison/validation/robustness and the other exports keep the last full experiment. Changing the form after a single run marks it stale.

### 7.3 Validation, errors and offline behaviour

- Local validation runs before any request: numeric range checks, cross-field rules, schedule checks; invalid fields are highlighted with messages and the experiment is not sent.
- Backend 422 responses are mapped by `Dash.mapServerErrors()` onto the matching form fields (e.g. `config.physical.heater_power_w` → `physical.heater_power_w`); the app switches to the Configuration section, shows the field errors and a general message. If the request was a single run, the previous live result is kept and an error callout is shown.
- **Offline handling:** if the backend is unreachable during boot, `showOfflineState()` sets `online = false`, switches the pill to **Backend offline — Start the server, then retry**, renders a **Backend not reachable** card with a **Retry connection** button in each data section, and replaces the scenario list / form with guidance text. If the backend is lost during a session, the next health poll (every 30 s via `setInterval(pollHealth, 30000)`) or a failed action sets the pill to offline and shows the global alert (with **Retry connection** when retrying applies), disables run actions via `updateBusyUI()`, and keeps existing results visible; once `/api/health` responds again the pill returns to online and the alert clears automatically (the retry action re-runs the boot/init sequence).
- No duplicate concurrent requests: buttons are disabled while `busy.full` or `busy.single`, scenario buttons are disabled while busy/offline, and clicking the already-active, unmodified scenario is a no-op.
- No frameworks, no external fonts/scripts/CDNs; all icons are inline SVG; fonts are system font stacks.

### 7.4 Charts

The dashboard mounts SVG charts in the result pages from backend data. No fixed chart
count should be used as a historical requirement; the current implementation mounts
the overview bars, live time-series panels, comparison panels, validation panels and
robustness panels only through `Charts.renderLineChart` / `renderBarChart`.

Every chart has axis titles with units, tick labels, a legend (series and band items), and pointer-driven tooltips showing the step/time/title and per-series values with units. Charts scale via `viewBox` and re-render when the window size changes or new data arrives.

### 7.5 Exports (browser side)

| Export button | File name | Content |
| --- | --- | --- |
| Simulation — thermostat | `simulation_thermostat.csv` | Per-step series of the last full-experiment baseline (18 columns: step, time, day, clock, step duration, indoor/measured/outdoor/target temperature, occupied, heater on, powers, step/cumulative energy, mode, target reachable) |
| Simulation — occupancy-aware | `simulation_occupancy_aware.csv` | Same for the occupancy-aware alternative |
| Live simulation | `simulation_<controller>_live.csv` (or from the live run) | Series currently shown in the live view |
| Comparison | `comparison_metrics.csv` | Category, metric, unit, both values, change, plus energy-saving row |
| Validation | `validation_results.csv` | Long-format validation results (summary, reference conditions, analytical cases, time-step cases, physical checks) |
| Robustness | `robustness_results.csv` | Long-format robustness results (every level, controller, metric, delta, pass flag) |
| Summary | `experiment_summary.md` | Concise Markdown report: conditions, headline comparison table, validation, robustness, notes |

CSV files are prefixed with a UTF-8 BOM and use CRLF line endings so Excel opens them correctly on Windows. `scripts/generate_report_data.py` reproduces the same exports offline from the backend into `data/exports/` (also with the UTF-8 BOM on CSV files and CRLF line endings).

### 7.6 Accessibility and responsiveness

- Semantic landmarks (`aside`, `nav`, `main`, `section`, `header`, `footer`), a skip link, `aria-labelledby` per section, `role="alert"` error regions, `aria-live` for run status, focus-visible outlines, labelled form controls with units and hints, keyboard-operable buttons/links/inputs and range slider.
- Responsive layout: sidebar collapses into a horizontal scrollable navigation strip below 980 px; single-column grid on small screens; tables scroll inside card containers. The current browser audit did not verify a mobile viewport or retake screenshots.
- Respects `prefers-reduced-motion` for non-essential animation where implemented in CSS.

---

## 8. Scripts and generated artefacts

| Script | What it does | Outputs |
| --- | --- | --- |
| `scripts/run_validation.py` | Runs `run_model_validation`, `run_robustness_experiments`, `run_comparison` (default config), all four scenario presets, preheat lead-time sweep (60/120/240/360/480/600/720 min) and duration sweep (24/48/72/168 h); prints a console report | `data/results/model_validation.json`, `robustness.json`, `default_comparison.json`, `scenario_comparison.json`, `preheat_lead_sensitivity.json`, `duration_sensitivity.json`, `validation_summary.json` |
| `scripts/generate_report_data.py` | Re-runs the default experiment, validation, robustness and sweeps; builds the same CSV/Markdown exports as the dashboard plus results tables | `data/exports/*.csv`, `experiment_summary.md`; `data/results/report_data.json`; `reports/RESULTS_TABLE.md` |
| `scripts/recovery_test.py` | Runs both controllers through `run_simulation()` for a 72 h 50 % heater-power fault/restoration period | `data/results/recovery_test.csv`, `data/results/recovery_test.json`, `reports/recovery_test.png` |
| `scripts/report_common.py` | Shared implementation imported by both scripts (CSV escaping, number formatting, Markdown builders, summary rows, compact comparison) | — |

Both scripts add `backend/` to `sys.path` relative to their own location and can be run from any working directory. `--skip-sensitivity` skips the scenario/lead/duration sweeps for a faster run; `--out-dir`, `--exports-dir` and `--results-dir` allow alternate output locations.

---

## 9. Design decisions and trade-offs

| Decision | Rationale |
| --- | --- |
| Backend computes everything; frontend only renders and exports | Single source of truth; no duplicated physics or control; tests cover the backend; dashboard can never silently diverge from the model |
| Forward Euler + independent analytical solution | Simple, transparent integrator; analytical solution provides an objective error measure and the first-order convergence check; stability limit enforced in config validation |
| Common random numbers in the sensor | Different noise levels and both controllers see the same underlying random sequence with the same seed, isolating the effect of noise and controller from random draw luck |
| Controllers only receive `T_meas` and schedule look-ahead | Enforces the sensing boundary; prevents a controller from cheating with the true state or future weather |
| Preheat latched by analytical heat-up time; fixed lead window | Transparent, explainable rule using the same physical model; avoids arbitrary timers and chattering; unreachable targets are explicitly flagged |
| 168 h comfort limitation retained as measured | The Phase 1 investigation found that the first day is an initial transient and later repeated days 3–7 retain roughly 25–26 % below-band occupied time; smart comfort is 77.7381 % versus 95.7440 % baseline. No controller tune was applied |
| Comfort evaluated on actual temperature, occupied steps only, duration-weighted | Measures the occupant's real experience rather than sensor readings or setpoint tracking, and treats partial final steps correctly |
| Electricity as primary energy metric, thermal energy secondary | Electricity is what the user pays for; thermal energy (η·E_el) is shown separately for transparency |
| Verdict combines energy and comfort; explicit degraded/trade-off wording | Prevents reporting an energy saving as an improvement when comfort got worse; tested for every outcome combination |
| Validation designed to be able to fail | Checks use the submitted physical parameters and raise/fail honestly for degenerate plants; tests verify failing cases |
| Robustness applies the power limit to the physical heater | So the closed-loop run truly experiences limited power; controller estimate uses the same limit; observed power is checked against the cap |
| Frozen Pydantic config with `extra="forbid"` | Catches typos and unknown keys; request bodies are typed and documented in OpenAPI |
| Static frontend served by FastAPI; no build tooling | Zero Node dependency, one process to start, no CORS complexity in normal use; still works from `file://` via restricted local CORS |
| Custom SVG chart library | Avoids CDN/runtime network dependency and paid libraries; full control over units, legends, bands and tooltips; consistent look |
| Scripts mirror browser exports | Report artefacts are reproducible, reviewable in version control and verifiable against the API |

---

## 10. Security and operational notes

- **No tracebacks to clients:** unhandled exceptions are logged with `logger.exception` and answered with a generic 500 JSON message; validation failures are mapped to structured 422 responses.
- **CORS:** fixed local-origin allow-list; credentials disabled; limited methods/headers.
- **Resource bounds:** duration ≤ 168 h, time step ≥ 1 s (≤ 604 800 steps), heater power ≤ 20 kW, capacitance ≤ 1e9 J/K; robustness runs a bounded set of levels (3 noise × 2 controllers + 4 power × 2 controllers). A full default experiment completes well under a second on a normal laptop.
- **No secrets, no external calls:** the backend performs no outbound network requests and stores no user data.
- **Logging:** uvicorn access logs on the server console; application logger only for missing config files and unexpected exceptions.
- **Windows convenience:** `run_project.bat` checks for Python, creates `.venv`, installs dependencies if missing, starts uvicorn bound to `127.0.0.1` and opens the browser.

---

## 11. Extending the project

- **New controller:** implement a subclass of `BaseController` in `backend/app/controllers/`, raise `NotImplementedError`-free `decide(inputs) -> ControlDecision`, register its id/display name and config model in `controllers/__init__.py`, `config.py`, `schemas.py` and `scripts` (if comparison logic should stay two-way, add it as a third option in `run_simulation`). The engine, metrics and dashboard need no changes for single runs; comparison endpoints are explicitly thermostat vs occupancy-aware.
- **New scenario preset:** append an entry to `config/scenarios.json` with a unique `id` and nested `overrides` on the default configuration. It is validated at startup and appears automatically in `/api/scenarios` and the dashboard.
- **New metric:** add it to `compute_metrics` (and `compare_metrics` / `MetricsModel` if compared). Dashboard renderers and CSV builders read metrics by key in `dashboard.js`; add rows in `comparisonRows` / tables there and in `scripts/report_common.py` to include it in exports.
- **New robustness level:** edit the level tables in `backend/app/validation/robustness.py`; schema models accept lists of levels.

---

## 12. Dependencies

`backend/requirements.txt`:

```text
fastapi>=0.110,<1.0
uvicorn>=0.29,<1.0
pydantic>=2.6,<3.0
pytest>=8.0,<10.0
httpx>=0.27,<1.0
```

- Python 3.10+ (tested with 3.12.10).
- `httpx` is used by FastAPI's `TestClient` in the API tests.
- Frontend: no dependencies, no Node.js, no CDN. Playwright was used only for a development-time browser smoke check and is **not** required to run the project.
