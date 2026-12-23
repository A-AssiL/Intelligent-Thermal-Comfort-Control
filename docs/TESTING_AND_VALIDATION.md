# Testing and Validation Results

All numbers in this document are **actual outputs** of the code in this repository,
produced on 2026-12-23 by `pytest`, `scripts/run_validation.py`,
`scripts/generate_report_data.py`, `scripts/recovery_test.py`, the live FastAPI server
and a current Playwright browser audit. Machine-readable sources:
`data/results/*.json`, `data/results/report_data.json`, `reports/RESULTS_TABLE.md`,
`data/exports/`, `data/results/recovery_test.csv` and
`data/results/recovery_test.json`.

---

## 1. Automated test suite

Command (from the project root):

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest
```

**Fresh result: `145 passed, 1 warning`**. The warning is a third-party
Starlette/HTTPX deprecation warning from `fastapi.testclient`:
`StarletteDeprecationWarning: Using httpx2 instead of httpx for TestClient`
is not a project test failure.

`pytest.ini`: `pythonpath = backend`, `testpaths = backend/tests`, `addopts = -q`. No test is skipped, xfailed or deselected; no network access is required.

### 1.1 Tests by module

| Test file | Tests | What it verifies |
| --- | ---: | --- |
| `backend/tests/test_thermal_model.py` | 24 | Parameter validation; equilibrium and analytical solution (`T_eq`, `T_i(t)`, τ = R·C); heat-transfer direction; Forward Euler step (heating raises, cooling lowers, exact energy balance); analytic heat-up time (already at/above target → 0, unreachable → `None`, known reachable case, monotonicity); invalid step sizes/power rejected |
| `backend/tests/test_components.py` | 18 | Sensor: zero noise equals actual, constant bias, seeded reproducibility, common random numbers across noise levels; heater: ON/OFF power, efficiency, power limit clamping and rejection, step energy, no temperature side effects; outdoor profiles: constant value, daily cosine periodicity/extremes, `peak_hour`; occupancy schedule: parsing, wrap past midnight, adjacent merge, overlap/empty rejection, `is_occupied`, `seconds_until_next_occupied` |
| `backend/tests/test_controllers.py` | 24 | Shared interface; thermostat and occupancy-aware hysteresis; preheat latch and unreachable targets; reset behaviour; validated shared 300 s switching interval for both controllers |
| `backend/tests/test_metrics.py` | 11 | Exact energy values for known series; duration weighting of comfort and degree-hours; comfort evaluated on actual temperature and only when occupied; degree-hours below/above and max deviation; activation counting; `energy_saving_percent` (normal, zero baseline → `None`, negative saving); verdict table for every energy × comfort outcome; honest degraded/trade-off wording |
| `backend/tests/test_simulation.py` | 15 | Default comparison headline values; identical-conditions checks all true; series length and keys; logged state at step start vs `final_indoor_temperature_c`; final partial step (non-multiple duration, exact simulated duration, energies weighted by partial step); single-controller runs; determinism with fixed seed; sensor noise changes measured but not the sensor-free baseline; `validate_time_step`; controller reset between runs |
| `backend/tests/test_validation.py` | 13 | Physical checks all pass for defaults; physical checks fail honestly with zero heating power; analytical reference values (τ = 50 000 s, equilibria 5 / 24 °C, both cases within tolerance); time-step errors decrease; unstable step handled; full validation passes for defaults; analytical comparison fails honestly with a coarse step; full validation fails when a physical check fails; validation uses the supplied physical parameters; sensor-noise structure, values and reproducibility; power-limitation structure, limit enforcement, unreachable targets; full robustness structure |
| `backend/tests/test_api.py` | 41 | `GET /health`, `/config`, `/scenarios` contracts; `POST /simulate` for both controllers, default body, invalid controller (422, no traceback); `POST /compare` default and custom config, series/metrics/summary; `/validate` and `/robustness` contracts; error shapes (missing body handling, malformed JSON, out-of-range values, cross-field violations, invalid schedule, unknown keys, unknown endpoint 404, safe stack for invalid config); no traceback ever in response text; CORS allowed local origins vs rejected non-local origin; static frontend served at `/`; `/docs` and `/openapi.json` available; response model validation prevents leaking unexpected fields |
| **Total** | **145** | |

### 1.2 Honesty tests (failure paths are tested, not assumed)

The suite includes tests that deliberately break the plant or the request and assert that the system reports the failure instead of masking it:

- Zero heating power → the physical "heating raises temperature" check fails and the overall validation status is `failed`.
- A very coarse step (within the Euler stability limit but too coarse for the ±0.05 K tolerance) → the analytical comparison fails honestly.
- Baseline energy of zero → `energy_saving_percent` returns `null` / `not_comparable`, never `0 %` or `inf`.
- A saving combined with worse comfort → verdict `energy_saved_comfort_degraded` and wording that says the lower energy is not an overall improvement.
- Invalid requests → HTTP 422 with structured `errors[]` and no `Traceback` text; unexpected errors → safe HTTP 500 message.

---

## 2. Model validation (actual results, default configuration)

Endpoint: `POST /api/validate` with defaults; also `data/results/model_validation.json` and `reports/RESULTS_TABLE.md` §5.

Reference conditions (fixed, independent of the submitted scenario): constant outdoor temperature 5 °C, 24 h, Δt = 60 s for the analytical comparison, tolerance ±0.05 K, time-step levels 60 / 30 / 10 s. Physical parameters are taken from the submitted configuration (defaults: R = 0.01 K/W, C = 5 000 000 J/K, P_h = 2000 W, η = 0.95, Q_int = 0 W, T_i(0) = 18 °C).

**Overall status: `passed`** — physical checks **7 / 7**, analytical cases **2 / 2**, time-step sensitivity **passed**.

### 2.1 Physical checks

| # | Check | Result | Measured evidence |
| --- | --- | --- | --- |
| 1 | `parameter_validation` | pass | `R ≤ 0`, `C ≤ 0`, `Q_int < 0`, `η` outside (0, 1], `P_h < 0`, power limit > rated, `Δt ≤ 0` and `Δt ≥ 2·R·C` all raised `ValueError` |
| 2 | `heat_transfer_direction` | pass | `(T_o − T_i)/R = −1000.0 W` when `T_o` is 10 K below `T_i`; `+1000.0 W` when 10 K above |
| 3 | `heating_raises_temperature` | pass | With `T_o = T_i` and `Q_h = 1900.0 W`, one 60 s step raised `T_i` by 0.022800 K (expected `Δt·Q_h/C = 0.022800 K`) |
| 4 | `cooling_lowers_temperature` | pass | With `Q_h = 0` and `T_o = T_i − 10 K`, one 60 s step changed `T_i` by −0.012000 K (expected −0.012000 K) |
| 5 | `equilibrium_heater_off` | pass | `T_eq(OFF) = 5.0000 °C`; room initialised there drifted `0.00e+00 K` over 60 steps |
| 6 | `equilibrium_heater_on` | pass | `T_eq(ON) = 24.0000 °C`; room initialised there drifted `0.00e+00 K` over 60 steps |
| 7 | `time_constant_response` | pass | `τ = R·C = 50000.0 s`; 36.79 % of the initial deviation remains after one time constant (e⁻¹ = 36.79 %) |

### 2.2 Analytical comparison (open loop, 24 h, Δt = 60 s, T_o = 5 °C, T_i(0) = 18 °C)

| Case | Delivered heat | Analytical final | Forward Euler final | \|Error\| | Relative error | Within ±0.05 K |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Heater ON | 1900.0 W | 22.934164 °C | 22.935269 °C | 0.001105 K | 0.00482 % | yes |
| Heater OFF | 0.0 W | 7.309311 °C | 7.306916 °C | 0.002395 K | 0.03277 % | yes |

Reference values: τ = 50 000 s; `T_eq(OFF) = 5.000 °C`; `T_eq(ON) = 24.000 °C`; maximum absolute error 0.002395 K (~0.003 % of the 18 K initial span).

### 2.3 Time-step sensitivity

| Δt | Stable | ON Euler | ON \|error\| | ON rel. | OFF Euler | OFF \|error\| | OFF rel. | Within ±0.05 K |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 60 s | yes | 22.935269 °C | 0.001105 K | 0.00482 % | 7.306916 °C | 0.002395 K | 0.03277 % | yes |
| 30 s | yes | 22.934717 °C | 0.000553 K | 0.00241 % | 7.308114 °C | 0.001197 K | 0.01638 % | yes |
| 10 s | yes | 22.934348 °C | 0.000184 K | 0.00080 % | 7.308912 °C | 0.000399 K | 0.00546 % | yes |

- `errors_decrease_as_step_shrinks`: **true** (`convergence_by_case`: `heater_on = true`, `heater_off = true`).
- `all_within_tolerance`: **true**.
- Errors drop approximately by 2× per halving of Δt (ON: 0.001105 → 0.000553 → 0.000184 K; OFF: 0.002395 → 0.001197 → 0.000399 K), consistent with the first-order accuracy of Forward Euler.

---

## 3. Comparison results (default experiment)

Source: `POST /api/compare` with defaults, `data/results/default_comparison.json`, `reports/RESULTS_TABLE.md` §1–2.

Conditions: outdoor daily cosine mean 5 °C, amplitude 3 K, peak 15:00; 24 h, Δt = 60 s (1 440 steps); occupancy 07:00–09:00 and 17:00–23:00 (8 h/day); comfort band 20–22 °C on the actual temperature; thermostat 21 °C setpoint with 20/22 °C thresholds; occupancy-aware 21 °C occupied / 17 °C setback, half-bands 1.0 / 0.5 K, preheat lead 360 min; sensor bias 0, noise σ = 0 °C, seed 42.

| Metric | Unit | Conventional thermostat | Occupancy-aware | Change (smart − baseline) |
| --- | --- | ---: | ---: | ---: |
| Electrical energy | kWh | 43.733 | 40.000 | −3.733 |
| Delivered thermal energy | kWh | 41.547 | 38.000 | −3.547 |
| Occupied comfort | % | 74.583 | 75.000 | +0.417 pp |
| Occupied discomfort | h | 2.033 | 2.000 | −0.033 |
| Degree-hours below band | K·h | 0.772 | 2.369 | +1.597 |
| Degree-hours above band | K·h | 0.000 | 0.000 | 0.000 |
| Max comfort deviation | K | 0.632 | 1.489 | +0.857 |
| Heater ON time | h | 21.867 | 20.000 | −1.867 |
| Heater duty cycle | % | 91.111 | 83.333 | −7.778 pp |
| Heater activations | – | 2 | 2 | 0 |
| Unreachable preheat target steps | steps | 0 | 1 | +1 |
| Average indoor temperature | °C | 20.215 | 19.278 | −0.938 |
| Min indoor temperature | °C | 18.000 | 16.931 | −1.069 |
| Max indoor temperature | °C | 22.003 | 21.996 | −0.007 |
| Indoor temperature std | °C | 1.146 | 1.622 | +0.476 |
| Final indoor temperature (after last step) | °C | 21.621 | 20.688 | −0.933 |

- **Energy saving:** 3.733 kWh = **8.5366 %** of baseline electrical energy.
- **Comfort difference:** **+0.4167 pp** (75.000 % vs 74.583 %).
- **Verdict:** `energy_saved_comfort_improved`.
- **Identical conditions:** `all_identical = true` — all five checks true (`same_initial_indoor_temperature`, `same_outdoor_temperature_series`, `same_occupancy_series`, `same_time_grid`, `same_step_durations`).

Interpretation, including the trade-off the headline hides: the occupancy-aware controller holds the room lower during unoccupied hours (min 16.93 °C vs 18.00 °C) and avoids heating through the evening setback, saving 8.5 % electricity and slightly more occupied comfort. Both controllers are **below 20 °C for the entire 07:00–09:00 morning period**: the thermostat heats from midnight (18.00 °C) and reaches 20.00 °C at 09:23, i.e. after the morning occupancy has ended; the occupancy-aware controller starts preheating at 01:00 and reaches 18.51 °C at 07:00 and 19.15 °C at 09:00. The thermostat's out-of-band occupied steps are 120 in the morning (07:00–08:59) plus 2 in the evening (17:02–17:03, a brief dip just below 20 °C); the occupancy-aware controller's are 120, all in the morning. The comfort gain (`+0.42 pp`) therefore comes entirely from the evening period (20.62 °C at 17:00 vs 20.02 °C), with zero overshoot above 22 °C in either run. This is why degree-hours below the band and maximum deviation are worse for the occupancy-aware controller despite slightly higher comfort: the headline result is a **modest gain with a distributional trade-off**, not a uniform improvement, and the backend's notes say so explicitly.

---

## 4. Scenario comparison (actual results)

Source: `data/results/scenario_comparison.json`, `reports/RESULTS_TABLE.md` §3. All scenarios: 24 h, Δt = 60 s, occupancy 07:00–09:00 and 17:00–23:00, preheat lead 360 min, zero sensor noise; only the outdoor profile changes.

| Scenario | Outdoor | Thermostat kWh | Smart kWh | Saving % | Thermostat comfort % | Smart comfort % | Δ comfort pp | Verdict |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `default_24h` | daily cosine 5 ± 3 °C | 43.733 | 40.000 | 8.54 | 74.58 | 75.00 | +0.42 | `energy_saved_comfort_improved` |
| `constant_outdoor_5c` | constant 5 °C | 44.500 | 40.000 | 10.11 | 99.38 | 80.21 | −19.17 | `energy_saved_comfort_degraded` |
| `cold_snap` | daily cosine 0 ± 4 °C | 48.000 | 44.000 | 8.33 | 0.00 | 0.00 | 0.00 | `energy_saved_comfort_unchanged` |
| `mild_day` | daily cosine 9 ± 3 °C | 32.500 | 30.000 | 7.69 | 99.58 | 99.58 | 0.00 | `energy_saved_comfort_unchanged` |

Details verified from the logged series:

- **`constant_outdoor_5c`** is the honest counter-example. The occupancy-aware controller preheats from 01:00 (360 min lead), yet reaches only 19.52 °C at 07:00 because the set-back room is cold and heating under constant 5 °C weather is slow; **all 95 out-of-band occupied steps are between 07:00 and 08:34** (20 °C is crossed at 08:35). The evening occupied period stays in band (20.17 °C at 17:00, 21.51 °C at 23:00), so comfort is 80.21 % instead of the thermostat's 99.38 % (thermostat max deviation 0.014 K vs 0.481 K).
- **`cold_snap`** is a physical limit case: with mean outdoor 0 °C, ±4 K, the full-power equilibrium `T_o + 19 K` ranges from 15.0 °C (03:00) to 23.0 °C (15:00) during the day, but the room starts at 18 °C and cannot recover fast enough for the occupied periods — the maximum occupied temperature is 19.70 °C for the thermostat and 19.38 °C for the occupancy-aware controller, so both score 0 % comfort (all 480 occupied steps out of band). The occupancy-aware controller flags 601 unoccupied steps with an unreachable preheat target.
- **`mild_day`** is the easiest case: both controllers achieve 99.58 % comfort (max deviation 0.007 K), the occupancy-aware controller saves 7.69 % with 3 activations vs 4.

---

## 5. Sensitivity studies (actual results)

Source: `data/results/preheat_lead_sensitivity.json`, `data/results/duration_sensitivity.json`, `reports/RESULTS_TABLE.md` §4.

### 5.1 Preheat lead time (default scenario, lead time varied)

| Lead (min) | Thermostat kWh | Smart kWh | Saving % | Thermostat comfort % | Smart comfort % | Δ comfort pp | Smart ON h | Smart activations | Verdict |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 60 | 43.733 | 33.300 | 23.86 | 74.58 | 2.71 | −71.88 | 16.65 | 5 | degraded |
| 120 | 43.733 | 34.567 | 20.96 | 74.58 | 21.88 | −52.71 | 17.28 | 4 | degraded |
| 240 | 43.733 | 37.567 | 14.10 | 74.58 | 67.08 | −7.50 | 18.78 | 2 | degraded |
| **360** | 43.733 | 40.000 | 8.54 | 74.58 | 75.00 | +0.42 | 20.00 | 2 | **improved** |
| 480 | 43.733 | 40.400 | 7.62 | 74.58 | 74.17 | −0.42 | 20.20 | 4 | degraded |
| 600 | 43.733 | 40.400 | 7.62 | 74.58 | 74.17 | −0.42 | 20.20 | 4 | degraded |
| 720 | 43.733 | 40.400 | 7.62 | 74.58 | 74.17 | −0.42 | 20.20 | 4 | degraded |

360 min is the **only** tested value combining an energy saving with a comfort gain in the 24 h default scenario. Short leads save more but leave the morning cold (2.71 % comfort at 60 min). From 480 min onward the 07:00 occupancy is already inside the preheat window at t = 0, so preheating latches at the start of the simulation and the 480 / 600 / 720 min runs are identical (40.4 kWh, 74.17 % comfort, 4 activations). The choice of 360 min as default is therefore tuned to this scenario and is not a universal recommendation.

### 5.2 Simulation horizon (default scenario, duration varied; occupancy/weather repeat daily)

| Duration | Thermostat kWh | Smart kWh | Saving % | Thermostat comfort % | Smart comfort % | Δ comfort pp | Smart activations | Unreachable steps | Verdict |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 24 h | 43.733 | 40.000 | 8.54 | 74.58 | 75.00 | +0.42 | 2 | 1 | improved |
| 48 h | 83.833 | 76.267 | 9.03 | 87.08 | 87.08 | 0.00 | 5 | 2 | unchanged |
| 72 h | 123.933 | 112.833 | 8.96 | 91.11 | 82.85 | −8.26 | 8 | 3 | degraded |
| 168 h | 284.700 | 259.367 | 8.90 | 95.74 | 77.74 | −18.01 | 20 | 7 | degraded |

The saving is stable at ≈9 %, but smart comfort is equal at 48 h and **worse at
72 h and 168 h**. The 168 h series is 77.7381 % smart occupied comfort versus
95.7440 % baseline, and 12.4667 occupied discomfort hours for smart. Dividing the
logged series into 24 h days shows 25.0 % below-band occupied time on day 1 and
approximately 25.21–26.25 % on days 3–7 (day 2 is 0.62 % below-band). This finding
is a limitation of the existing fixed 360 min setback/preheat rule interacting with
the repeated cold-day thermal cycle, not evidence from a changed controller. An
earlier or adaptive preheat rule is future work only.

---

## 6. Robustness results (actual results)

Source: `POST /api/robustness` with defaults, `data/results/robustness.json`, `reports/RESULTS_TABLE.md` §6–7.

### 6.1 Sensor noise

Levels: none (σ = 0), small (σ = 0.2 °C), large (σ = 0.5 °C); bias 0 °C; seed 42; common random numbers across all levels and both controllers. Comfort is evaluated on the **actual** temperature during occupied steps.

| Noise | Controller | Energy kWh | Δ energy kWh | Comfort % | Δ comfort pp | Heater ON h | Δ ON h | Activations | Δ activations | Max dev K |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| none | thermostat | 43.733 | 0.000 | 74.58 | 0.00 | 21.87 | 0.00 | 2 | 0 | 0.632 |
| none | occupancy-aware | 40.000 | 0.000 | 75.00 | 0.00 | 20.00 | 0.00 | 2 | 0 | 1.489 |
| small (0.2 °C) | thermostat | 42.733 | −1.000 | 75.00 | +0.42 | 21.37 | −0.50 | 3 | +1 | 0.632 |
| small (0.2 °C) | occupancy-aware | 37.500 | −2.500 | 75.00 | 0.00 | 18.75 | −1.25 | 3 | +1 | 1.489 |
| large (0.5 °C) | thermostat | 42.167 | −1.567 | 75.00 | +0.42 | 21.08 | −0.78 | 11 | +9 | 0.632 |
| large (0.5 °C) | occupancy-aware | 38.367 | −1.633 | 75.00 | 0.00 | 19.18 | −0.82 | 8 | +6 | 1.358 |

Findings: comfort is unchanged across the three listed noise levels for the smart
controller (75.00 % all levels); the thermostat rises 74.58 % → 75.00 % under noise.
The clear effect is on **actuator activity**: thermostat activations rise 2 → 3 → 11
and occupancy-aware 2 → 3 → 8 as σ grows to 0.5 °C. The minimum switching interval
is 300 s by default and is shared by both controllers, so it limits rapid changes
but does not remove switching caused by enough measured-threshold crossings.

### 6.2 Heater power limitation

Power limit applied to the physical heater and to the controller's estimate; mean outdoor 5 °C; efficiency 0.95. `all_power_limits_respected = true` (observed maxima equal the caps in every run, never exceed them; tolerance-checked).

| Level | P_el cap | Max thermal | T_eq at 5 °C | 20 °C reachable | 21 °C reachable | Controller | Energy kWh | Comfort % | Discomfort h | K·h below | ON h | Activations | Unreachable steps | Max dev K |
| --- | ---: | ---: | ---: | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Nominal 100 % | 2000 W | 1900 W | 24.00 °C | yes | yes | thermostat | 43.733 | 74.58 | 2.033 | 0.772 | 21.87 | 2 | 0 | 0.632 |
| | | | | | | occupancy-aware | 40.000 | 75.00 | 2.000 | 2.369 | 20.00 | 2 | 1 | 1.489 |
| Reduced 75 % | 1500 W | 1425 W | 19.25 °C | no | no | thermostat | 36.000 | 0.00 | 8.000 | 7.481 | 24.00 | 1 | 0 | 2.513 |
| | | | | | | occupancy-aware | 33.000 | 0.00 | 8.000 | 10.204 | 22.00 | 1 | 623 | 3.156 |
| Reduced 50 % | 1000 W | 950 W | 14.50 °C | no | no | thermostat | 24.000 | 0.00 | 8.000 | 33.332 | 24.00 | 1 | 0 | 4.643 |
| | | | | | | occupancy-aware | 23.000 | 0.00 | 8.000 | 35.147 | 23.00 | 1 | 960 | 5.015 |
| Severely limited 35 % | 700 W | 665 W | 11.65 °C | no | no | thermostat | 16.800 | 0.00 | 8.000 | 48.842 | 24.00 | 1 | 0 | 6.650 |
| | | | | | | occupancy-aware | 16.100 | 0.00 | 8.000 | 50.112 | 23.00 | 1 | 960 | 6.745 |

Observed maximum electrical power equals the cap in every run (2000 / 1500 / 1000 / 700 W) and observed maximum thermal power equals 1900 / 1425 / 950 / 665 W. From 75 % downward the maximum-heating equilibrium at mean outdoor 5 °C (19.25 °C and below) is below the comfort band, so both controllers score 0 % comfort and 8 h discomfort — this is physical, not a controller defect. The occupancy-aware controller detects and flags the unreachable preheat target in **623 unoccupied steps at 75 %** and in **960 unoccupied steps at 50 % and 35 %** (`target_reachable = False` in the logged series; `target_reachable` is `None` while occupied, so only unoccupied steps with a future occupied start are counted). At 35 % the occupancy-aware controller uses 16.1 kWh vs 16.8 kWh for the thermostat, which is irrelevant to the verdict because both have zero comfort. Full per-metric detail is in `reports/RESULTS_TABLE.md` §7.

---

### 6.3 72 h heater-power recovery test

Source: rerun of `scripts/recovery_test.py`, `data/results/recovery_test.csv`,
`data/results/recovery_test.json` and `reports/recovery_test.png`.

The script calls `run_simulation()` from the real engine for both controllers.
It applies a 50 % heater-power limit (1000 W electrical / 950 W thermal) from
30 h through 42 h and restores nominal 2000 W / 1900 W after 42 h.

The controller is assumed to know the reduced limit. The engine passes the
heater's current `max_thermal_power_w` into `ControlInput`, and the occupancy-aware
preheat estimate uses that same limit.

| Controller | Healthy comfort | Fault comfort | Recovery after restore |
| --- | ---: | ---: | ---: |
| Thermostat | 91.1111 % | 69.5833 % | 4.0167 h |
| Occupancy-aware | 82.8472 % | 49.9306 % | 23.0000 h |

The smart fault run has 543 unreachable preheat steps; the thermostat run has 0.

Recovery was calculated from the faulty-run block of `recovery_test.csv`.
The smart controller first reaches the 20.0 °C lower comfort limit while occupied
at 65.0 h, 23.0 h after the 42 h restoration. The script's earlier 21.6333 h
figure came from using the first actual-temperature value at or above 20.0 °C
regardless of occupancy (63.6333 h). It therefore was not the occupied-comfort
recovery value.

## 7. API and static-serving verification

Verified against a live uvicorn server (`http://127.0.0.1:8000`) in addition to the in-process API tests:

| Check | Result |
| --- | --- |
| `GET /`, `/css/style.css`, `/js/*.js`, `/assets/favicon.svg` | 200, correct content types |
| `GET /docs`, `/redoc`, `/openapi.json` | 200 |
| `GET /api/health` | `{"status":"ok","service":"Intelligent Thermal Comfort Control API","version":"1.0.0",...}` |
| `GET /api/config`, `GET /api/scenarios` | 200, validated payloads |
| `POST /api/simulate`, `/api/compare`, `/api/validate`, `/api/robustness` | 200 with expected fields |
| Invalid configuration | 422 `{"detail":"Invalid request: ...","errors":[{"field":"config.<path>","message":"..."}]}`, no `Traceback` in body |
| Unknown API path | 404 JSON |
| CORS preflight from `http://localhost:5500` | allowed; non-local origin not allowed |
| CORS preflight from `file://` (`Origin: null`) | allowed |
| Tracebacks in any HTTP response | none observed |

The 41 API tests in `backend/tests/test_api.py` cover these contracts in-process, including malformed JSON, missing/invalid fields, unknown keys, cross-field errors, CORS allow/reject and docs availability.

---

## 8. Frontend verification (current Playwright browser audit)

A current Playwright audit was run against the live local server while the backend was
running. This is a manual development check, not a pytest dependency or automated
regression suite.

| Check | Observed |
| --- | --- |
| Page title | `Intelligent Thermal Comfort Control` |
| Backend status pill | `Backend online`; `v1.0.0 · 4 scenarios · local FastAPI` |
| Navigation | 8 pages: Home, How it works, Configuration, Live visualization, Comparison, Validation, Robustness, Results & export |
| Live play | Timeline advanced from step 0 to step 70 during a timed 900 ms check |
| Live slider | Setting step 500 showed 08:20 / occupied status, heater ON and outdoor 4.5 °C |
| Live person | `display = inline` while the selected step was occupied |
| Heat-loss arrows | 3 outward-arrow paths present in `svg#live-house` |
| Controller selection | Both occupancy-aware and thermostat `aria-pressed` states switched correctly |
| Console / page errors | 0 console errors and 0 page errors in the tested run |

The audit verified live scene and playback behavior only. It did **not** verify a full
mobile viewport, all exports, chart tooltips, offline recovery or a complete screenshot
set. Existing screenshots under `reports/screenshots/` are older captured material and
must not be described as the result of this current audit. A new live screenshot was
not added.

---

## 9. Reproducing everything

```powershell
cd "C:\Users\assil\Desktop\home auto"

# 1. Automated tests
.\.venv\Scripts\python.exe -X utf8 -m pytest

# 2. Regenerate data/results/*.json (validation, robustness, default comparison,
#    scenario presets, preheat lead sweep, duration sweep)
.\.venv\Scripts\python.exe -X utf8 scripts\run_validation.py

# 3. Regenerate data/exports/*, data/results/report_data.json and reports/RESULTS_TABLE.md
.\.venv\Scripts\python.exe -X utf8 scripts\generate_report_data.py

# 4. Start the server and check the live API / dashboard
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
#    then open http://127.0.0.1:8000/ , /docs , /redoc , /api/health

# 5. Rerun the real-engine 72 h heater-power recovery test
.\.venv\Scripts\python.exe -X utf8 scripts\recovery_test.py
```

Fresh rerun summary: test suite `145 passed, 1 warning`; validation status `passed`,
physical `7/7`, analytical `2/2`, time-step `passed`, `errors_decrease: true`,
`power_limits_respected: true`, default comparison `8.5366 %` saving,
`+0.4167 pp` comfort, verdict `energy_saved_comfort_improved`.

All generated files are deterministic for the same configuration and seed: re-running the scripts changes only the `generated_at` timestamps.

---

## 10. Test coverage by requirement area

| Requirement area | Tests | Validation evidence |
| --- | --- | --- |
| Single-zone ODE, Euler, analytical solution, τ, equilibria | `test_thermal_model.py` | validation physical checks 1–7, analytical 2/2 |
| Separate room / sensor / heater / outdoor / occupancy modules | `test_components.py` | — |
| Strategy 1 thermostat hysteresis, fixed targets | `test_controllers.py`, `test_simulation.py` | default comparison |
| Strategy 2 occupancy-aware, preheat, unreachable targets, modes | `test_controllers.py`, `test_simulation.py` | lead sensitivity, robustness power levels |
| Shared controller interface | `test_controllers.py` | — |
| Engine step order, single/both controllers, identical conditions, partial step | `test_simulation.py`, `test_api.py` | identical-conditions checks in every comparison |
| Metrics, zero baseline, honest verdict | `test_metrics.py` | scenario comparison (`energy_saved_comfort_degraded`) |
| Physical parameter validation & analytical comparison | `test_thermal_model.py`, `test_validation.py` | validation response |
| Time-step sensitivity 60 / 30 / 10 s | `test_validation.py` | validation response |
| Sensor-noise robustness | `test_validation.py` | robustness response |
| Heater-power limitation & unreachable targets | `test_validation.py` | robustness response |
| API endpoints, schemas, error handling, CORS, docs | `test_api.py` | live server checks |
| Frontend live scene, playback, controller selection | — | current Playwright audit (§8) |
| Scripts and exports | exercised by `scripts/run_validation.py`, `scripts/generate_report_data.py` | `data/results/*`, `data/exports/*` |
