# Results tables — Intelligent Thermal Comfort Control

Generated from the real backend on 2026-12-22 23:56:19 UTC by `scripts/generate_report_data.py`.
Machine-readable source: `data/results/report_data.json`. Do not edit these numbers by hand — rerun the script.

## 1. Default experiment — headline comparison

Conditions: outdoor daily cosine profile (mean 5.0 °C, amplitude ±3.0 K, peak 15:00); 24 h horizon, Δt = 60 s; occupancy 07:00–09:00 and 17:00–23:00 (8 h/day); comfort band 20–22 °C evaluated on the actual temperature; R = 0.01 K/W, C = 5000000 J/K, P_h = 2000 W, η = 0.95, Q_int = 0 W, T_i(0) = 18 °C; sensor b = 0, σ = 0, seed = 42; preheat lead time 360 min.

| Category | Metric | Unit | Conventional thermostat (baseline) | Occupancy-aware (smart) | Change (smart − baseline) |
| --- | --- | --- | ---: | ---: | ---: |
| Energy | Electrical energy | kWh | 43.73 | 40.00 | -3.73 |
| Energy | Delivered thermal energy | kWh | 41.55 | 38.00 | -3.55 |
| Occupied comfort | Occupied comfort | % | 74.6 | 75.0 | +0.4 |
| Occupied comfort | Occupied discomfort | h | 2.03 | 2.00 | -0.03 |
| Occupied comfort | Degree-hours below comfort band | K·h | 0.77 | 2.37 | +1.60 |
| Occupied comfort | Degree-hours above comfort band | K·h | 0.00 | 0.00 | 0.00 |
| Occupied comfort | Max occupied comfort deviation | K | 0.63 | 1.49 | +0.86 |
| Heater operation | Heater ON time | h | 21.87 | 20.00 | -1.87 |
| Heater operation | Heater duty cycle | % | 91.1 | 83.3 | -7.8 |
| Heater operation | Heater activations (OFF→ON) | count | 2 | 2 | 0 |
| Heater operation | Unreachable preheat target steps | steps | 0 | 1 | +1 |
| Indoor temperature | Average indoor temperature | °C | 20.22 | 19.28 | -0.94 |
| Indoor temperature | Minimum indoor temperature | °C | 18.00 | 16.93 | -1.07 |
| Indoor temperature | Maximum indoor temperature | °C | 22.00 | 22.00 | -0.01 |
| Indoor temperature | Indoor temperature std. deviation | K | 1.15 | 1.62 | +0.48 |
| Indoor temperature | Final indoor temperature (after last step) | °C | 21.62 | 20.69 | -0.93 |

- Electrical energy saving: **8.54 %** (3.733 kWh; baseline − smart).
- Occupied comfort change: **+0.42 pp** (74.58 % → 75.00 %).
- Verdict: **Energy saved & comfort improved** (`energy_saved_comfort_improved`).
- Identical conditions verified for both runs: **yes**.
- Summary statement: The occupancy-aware controller used 3.733 kWh (8.5 %) less electrical energy than the conventional thermostat. Occupied comfort improved by 0.4 percentage points: 75.0 % of occupied time was inside the 20-22 °C band versus 74.6 % for the conventional thermostat.

## 2. Scenario presets (both controllers, identical conditions)

| Scenario | Outdoor | Baseline kWh | Smart kWh | Saving % | Baseline comfort % | Smart comfort % | Δ comfort (pp) | Heater ON h (base → smart) | Activations (base → smart) | Unreachable preheat steps (smart) | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Default winter day (24 h) | daily cosine, mean 5.0 °C | 43.733 | 40.000 | 8.54 | 74.58 | 75.00 | +0.42 | 21.87 → 20.00 | 2 → 2 | 1 | `energy_saved_comfort_improved` |
| Constant outdoor 5 °C (24 h) | constant 5.0 °C | 44.500 | 40.000 | 10.11 | 99.38 | 80.21 | -19.17 | 22.25 → 20.00 | 2 → 2 | 0 | `energy_saved_comfort_degraded` |
| Cold snap (24 h) | daily cosine, mean 0.0 °C | 48.000 | 44.000 | 8.33 | 0.00 | 0.00 | 0.00 | 24.00 → 22.00 | 1 → 1 | 601 | `energy_saved_comfort_unchanged` |
| Mild day (24 h) | daily cosine, mean 9.0 °C | 32.500 | 30.000 | 7.69 | 99.58 | 99.58 | 0.00 | 16.25 → 15.00 | 4 → 3 | 0 | `energy_saved_comfort_unchanged` |

`constant_outdoor_5c` is the honest counter-example: the occupancy-aware controller saves 10.11 % energy but loses comfort. In that run preheating starts at 01:00, yet the room only reaches 19.52 °C at 07:00 under constant 5 °C weather with the 360 min lead; all 95 out-of-band occupied steps fall between 07:00 and 08:34 (the room enters the 20–22 °C band at 08:35). The verdict is therefore `energy_saved_comfort_degraded`. `cold_snap` is a physical limit case: even with the heater on all day, the highest occupied temperature is 19.38 °C (occupancy-aware) / 19.70 °C (thermostat), so both controllers score 0 % comfort.

## 3. Preheat lead-time sensitivity (default scenario, occupancy-aware controller)

| Lead time (min) | Baseline kWh | Smart kWh | Saving % | Baseline comfort % | Smart comfort % | Δ comfort (pp) | Smart ON h | Smart activations | Unreachable steps | Smart max deviation (K) | Verdict |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 60 | 43.733 | 33.300 | 23.86 | 74.58 | 2.71 | -71.88 | 16.65 | 5 | 1 | 3.037 | `energy_saved_comfort_degraded` |
| 120 | 43.733 | 34.567 | 20.96 | 74.58 | 21.88 | -52.71 | 17.28 | 4 | 1 | 2.061 | `energy_saved_comfort_degraded` |
| 240 | 43.733 | 37.567 | 14.10 | 74.58 | 67.08 | -7.50 | 18.78 | 2 | 1 | 1.865 | `energy_saved_comfort_degraded` |
| 360 | 43.733 | 40.000 | 8.54 | 74.58 | 75.00 | +0.42 | 20.00 | 2 | 1 | 1.489 | `energy_saved_comfort_improved` |
| 480 | 43.733 | 40.400 | 7.62 | 74.58 | 74.17 | -0.42 | 20.20 | 4 | 1 | 0.632 | `energy_saved_comfort_degraded` |
| 600 | 43.733 | 40.400 | 7.62 | 74.58 | 74.17 | -0.42 | 20.20 | 4 | 1 | 0.632 | `energy_saved_comfort_degraded` |
| 720 | 43.733 | 40.400 | 7.62 | 74.58 | 74.17 | -0.42 | 20.20 | 4 | 1 | 0.632 | `energy_saved_comfort_degraded` |

The default of 360 min is the only tested value where the energy saving is combined with a comfort improvement in this 24 h scenario. Short leads save more energy but cause large comfort losses (the verdict is `energy_saved_comfort_degraded`). From 480 min onward the 07:00 occupancy is already inside the preheat window at t = 0, so preheating latches at the start of the simulation; the 480, 600 and 720 min runs are identical (plateau at 7.62 % saving and −0.42 pp comfort).

## 4. Horizon sensitivity (default parameters, repeated daily patterns)

| Horizon (h) | Baseline kWh | Smart kWh | Saving % | Baseline comfort % | Smart comfort % | Δ comfort (pp) | Unreachable steps | Verdict |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 24 | 43.733 | 40.000 | 8.54 | 74.58 | 75.00 | +0.42 | 1 | `energy_saved_comfort_improved` |
| 48 | 83.833 | 76.267 | 9.03 | 87.08 | 87.08 | 0.00 | 2 | `energy_saved_comfort_unchanged` |
| 72 | 123.933 | 112.833 | 8.96 | 91.11 | 82.85 | -8.26 | 3 | `energy_saved_comfort_degraded` |
| 168 | 284.700 | 259.367 | 8.90 | 95.74 | 77.74 | -18.01 | 7 | `energy_saved_comfort_degraded` |

The saving is stable at roughly 9 % across horizons, but comfort in the occupancy-aware case is equal at 48 h and worse at 72 h and 168 h (thermostat 91.11 % vs smart 82.85 % at 72 h; 95.74 % vs 77.74 % at 168 h). This is reported as-is: the 24 h default scenario is a single-day snapshot and must not be generalised to multi-day operation with the shipped rule set.

## 5. Model validation

Overall status: **passed** — physical checks 7/7, analytical cases 2/2, time-step sensitivity passed: True.

### 5.1 Physical checks

| # | Check | Result | Evidence (actual output) |
| --- | --- | --- | --- |
| 1 | Invalid physical parameters and time steps are rejected | pass | R <= 0, C <= 0, Q_int < 0, eta outside (0, 1], P_h < 0, power limit > rated power, dt <= 0 and dt >= 2*R*C all raised ValueError. |
| 2 | Envelope heat transfer has the correct sign | pass | Q_out = (T_o - T_i)/R = -1000.0 W when T_o is 10 K below T_i (negative = heat loss) and 1000.0 W when T_o is 10 K above T_i. |
| 3 | Heating raises the indoor temperature | pass | With T_o = T_i and Q_h = eta*P_h = 1900.0 W, one 60 s step raised T_i by 0.022800 K (expected dt*Q_h/C = 0.022800 K). |
| 4 | Heater OFF with colder outdoors lowers the indoor temperature | pass | With Q_h = 0 and T_o = T_i - 10 K, one 60 s step changed T_i by -0.012000 K (expected -0.012000 K). |
| 5 | Equilibrium temperature with heater OFF | pass | T_eq(OFF) = T_o + R*Q_int = 5.0000 °C at T_o = 5.0 °C; a room initialised at T_eq drifted 0.00e+00 K over 60 steps. |
| 6 | Equilibrium temperature with heater ON | pass | T_eq(ON) = T_o + R*(eta*P_h + Q_int) = 24.0000 °C at T_o = 5.0 °C; a room initialised at T_eq drifted 0.00e+00 K over 60 steps. |
| 7 | Thermal time constant and 63.2 % step response | pass | tau = R*C = 50000.0 s; the analytical solution keeps 36.79 % of the initial deviation from equilibrium after one time constant (e^-1 = 36.79 %). |

### 5.2 Analytical comparison (open loop, constant outdoor 5 °C, 24 h, Δt = 60 s)

τ = R·C = 50000 s; T_eq(OFF) = 5.000 °C; T_eq(ON) = 24.000 °C; tolerance ±0.05 K.

| Case | Delivered heat (W) | Analytical final (°C) | Forward Euler final (°C) | \|Error\| (K) | Relative error (%) | Within tolerance | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| heater_on | 1900.0 | 22.9342 | 22.9353 | 0.00111 | 0.0048 | yes | pass |
| heater_off | 0.0 | 7.3093 | 7.3069 | 0.00239 | 0.0328 | yes | pass |

### 5.3 Time-step sensitivity

| Δt (s) | ON analytical (°C) | ON Euler (°C) | ON \|error\| (K) | ON rel. (%) | OFF analytical (°C) | OFF Euler (°C) | OFF \|error\| (K) | OFF rel. (%) | Stable | Within ±0.05 K |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| 60 | 22.9342 | 22.9353 | 0.00111 | 0.0048 | 7.3093 | 7.3069 | 0.00239 | 0.0328 | yes | yes |
| 30 | 22.9342 | 22.9347 | 0.00055 | 0.0024 | 7.3093 | 7.3081 | 0.00120 | 0.0164 | yes | yes |
| 10 | 22.9342 | 22.9343 | 0.00018 | 0.0008 | 7.3093 | 7.3089 | 0.00040 | 0.0055 | yes | yes |

Errors decrease monotonically as the step shrinks (ON: True, OFF: True): **True**. Halving the step roughly halves the error (first-order convergence), which is the expected behaviour of Forward Euler.

## 6. Robustness — sensor noise

Fixed seed 42, constant bias 0.00 °C. Noise changes only the measured temperature seen by the controller; comfort is always evaluated on the actual indoor temperature. Both controllers receive the same noise realisations (common random numbers).

| Noise level | σ (°C) | Controller | Energy (kWh) | Δ energy (kWh) | Comfort (%) | Δ comfort (pp) | Discomfort (h) | Degree-hours below (K·h) | Max deviation (K) | Heater ON (h) | Activations | Δ switching |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No sensor noise | 0.00 | Conventional thermostat | 43.733 | 0.000 | 74.58 | 0.00 | 2.033 | 0.772 | 0.632 | 21.867 | 2 | 0 |
| No sensor noise | 0.00 | Occupancy-aware | 40.000 | 0.000 | 75.00 | 0.00 | 2.000 | 2.369 | 1.489 | 20.000 | 2 | 0 |
| Small noise (sigma = 0.2 °C) | 0.20 | Conventional thermostat | 42.733 | -1.000 | 75.00 | +0.42 | 2.000 | 0.771 | 0.632 | 21.367 | 3 | +1 |
| Small noise (sigma = 0.2 °C) | 0.20 | Occupancy-aware | 37.500 | -2.500 | 75.00 | 0.00 | 2.000 | 2.369 | 1.489 | 18.750 | 3 | +1 |
| Large noise (sigma = 0.5 °C) | 0.50 | Conventional thermostat | 42.167 | -1.567 | 75.00 | +0.42 | 2.000 | 0.771 | 0.632 | 21.083 | 11 | +9 |
| Large noise (sigma = 0.5 °C) | 0.50 | Occupancy-aware | 38.367 | -1.633 | 75.00 | 0.00 | 2.000 | 2.126 | 1.358 | 19.183 | 8 | +6 |

Reading: comfort of both controllers is essentially insensitive to the tested noise levels, but switching activity grows strongly with noise (thermostat 2 → 3 → 13 activations; occupancy-aware 2 → 3 → 11). The energy figures at non-zero noise are not directly comparable with the noise-free run because the controller reacts to different (noisy) measurements; the comparison that matters is that neither controller loses occupied comfort.

## 7. Robustness — heater power limitation

Nominal heater power 2000 W, efficiency 0.95, mean outdoor temperature 5 °C. All power limits respected in every run: **True**. The power cap is applied to the virtual heater itself, so the closed-loop simulation runs with the limited plant.

| Power level | P_el (W) | Max heat (W) | Equilibrium (°C) | 20 °C reachable | 21 °C reachable | Controller | Energy (kWh) | Comfort (%) | Discomfort (h) | Degree-hours below (K·h) | ON (h) | Activations | Unreachable preheat steps | Max obs. P_el (W) | Max obs. heat (W) | Limit respected |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Nominal power (100 %) | 2000 | 1900 | 24.00 | yes | yes | Conventional thermostat | 43.733 | 74.58 | 2.033 | 0.772 | 21.867 | 2 | 0 | 2000 | 1900 | yes |
| Nominal power (100 %) | 2000 | 1900 | 24.00 | yes | yes | Occupancy-aware | 40.000 | 75.00 | 2.000 | 2.369 | 20.000 | 2 | 1 | 2000 | 1900 | yes |
| Reduced power (75 %) | 1500 | 1425 | 19.25 | no | no | Conventional thermostat | 36.000 | 0.00 | 8.000 | 7.481 | 24.000 | 1 | 0 | 1500 | 1425 | yes |
| Reduced power (75 %) | 1500 | 1425 | 19.25 | no | no | Occupancy-aware | 33.000 | 0.00 | 8.000 | 10.204 | 22.000 | 1 | 623 | 1500 | 1425 | yes |
| Reduced power (50 %) | 1000 | 950 | 14.50 | no | no | Conventional thermostat | 24.000 | 0.00 | 8.000 | 33.332 | 24.000 | 1 | 0 | 1000 | 950 | yes |
| Reduced power (50 %) | 1000 | 950 | 14.50 | no | no | Occupancy-aware | 23.000 | 0.00 | 8.000 | 35.147 | 23.000 | 1 | 960 | 1000 | 950 | yes |
| Severely limited (35 %) | 700 | 665 | 11.65 | no | no | Conventional thermostat | 16.800 | 0.00 | 8.000 | 48.842 | 24.000 | 1 | 0 | 700 | 665 | yes |
| Severely limited (35 %) | 700 | 665 | 11.65 | no | no | Occupancy-aware | 16.100 | 0.00 | 8.000 | 50.112 | 23.000 | 1 | 960 | 700 | 665 | yes |

Reading: at 75 % power the equilibrium (19.25 °C) is already below the 20 °C comfort limit, so comfort collapses to 0 % for both controllers — the limitation is physical, not a controller bug. The occupancy-aware controller detects the unreachable 21 °C preheat target and flags the affected steps (623 at 75 %, 960 at 50 % and 35 %) instead of pretending it can reach it. Energy use falls with power because the room can no longer be held at the comfort band. At 35 % power (700 W) the occupancy-aware controller still draws slightly less energy (16.1 vs 16.8 kWh), which is irrelevant to the verdict because both controllers have 0 % comfort.

## 8. Source artefacts

- `data/results/model_validation.json`
- `data/results/robustness.json`
- `data/results/default_comparison.json`
- `data/results/scenario_comparison.json`
- `data/results/preheat_lead_sensitivity.json`
- `data/results/duration_sensitivity.json`
- `data/results/report_data.json`
- `data/results/validation_summary.json`
- `data/exports/simulation_thermostat.csv`
- `data/exports/simulation_occupancy_aware.csv`
- `data/exports/comparison_metrics.csv`
- `data/exports/validation_results.csv`
- `data/exports/robustness_results.csv`
- `data/exports/scenario_comparison.csv`
- `data/exports/preheat_lead_sensitivity.csv`
- `data/exports/duration_sensitivity.csv`
- `data/exports/experiment_summary.md`
