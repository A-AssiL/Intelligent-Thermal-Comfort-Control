# Intelligent Thermal Comfort Control — experiment summary

Generated: 2026-12-22 23:56:19 UTC

Experiment: **Default winter day (24 h)**

## 1. Experiment conditions

- Outdoor temperature: daily cosine profile, mean 5.0 °C, amplitude ±3.0 K, peak at 15.0:00
- Horizon: 24 h with Δt = 60 s (1440 steps per controller)
- Occupancy schedule (daily): 07:00–09:00, 17:00–23:00 (8.0 h/day)
- Comfort band (evaluation only): 20.0–22.0 °C
- Thermal plant: R = 0.0100 K/W, C = 5000000 J/K (τ = R·C = 50000 s = 13.89 h), P_h = 2000.0 W, η = 0.950, Q_int = 0.0 W, T_i(0) = 18.0 °C
- Sensor: T_meas = T_actual + b + ε, b = 0.00 °C, σ = 0.00 °C, seed = 42
- Baseline (Strategy 1, conventional thermostat): setpoint 21.0 °C, switch ON below 20.0 °C, switch OFF above 22.0 °C, fixed regardless of occupancy
- Alternative (Strategy 2, occupancy-aware): occupied setpoint 21.0 °C, setback 17.0 °C, occupied hysteresis ±1.00 K, setback hysteresis ±0.50 K, preheat lead time 360 min

## 2. Headline comparison (identical conditions)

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

- Electrical energy saving: **8.54 %** (3.733 kWh, baseline − smart)
- Occupied comfort change: **+0.42 pp** (74.58 % → 75.00 %)
- Verdict: **Energy saved & comfort improved** (`energy_saved_comfort_improved`)
- Identical plant, weather, occupancy, time grid and sensor across both runs: **verified**

> The occupancy-aware controller used 3.733 kWh (8.5 %) less electrical energy than the conventional thermostat. Occupied comfort improved by 0.4 percentage points: 75.0 % of occupied time was inside the 20-22 °C band versus 74.6 % for the conventional thermostat.

## 3. Model validation

- Overall status: **passed**
- Physical checks: 7 / 7 passed
- Analytical comparison: 2 / 2 open-loop cases within ±0.05 K at Δt = 60 s (τ = 50000 s; T_eq OFF = 5.000 °C, T_eq ON = 24.000 °C)
- Time-step sensitivity: Δt 60 s → |err| ON 0.0011 K / OFF 0.0024 K; Δt 30 s → |err| ON 0.0006 K / OFF 0.0012 K; Δt 10 s → |err| ON 0.0002 K / OFF 0.0004 K
- Errors decrease as the step shrinks: **yes**; passing: **yes**

## 4. Robustness

### Sensor noise (fixed seed 42, bias 0.00 °C)

- No sensor noise: thermostat 74.6 % comfort (0.00 pp), 43.73 kWh, 2 activations (0) · smart 75.0 % comfort (0.00 pp), 40.00 kWh, 2 activations (0)
- Small noise (sigma = 0.2 °C): thermostat 75.0 % comfort (+0.42 pp), 42.73 kWh, 3 activations (+1) · smart 75.0 % comfort (0.00 pp), 37.50 kWh, 3 activations (+1)
- Large noise (sigma = 0.5 °C): thermostat 75.0 % comfort (+0.42 pp), 42.17 kWh, 11 activations (+9) · smart 75.0 % comfort (0.00 pp), 38.37 kWh, 8 activations (+6)

### Heater power limitation

- Power limits respected in every run: **yes**
- Nominal power (100 %) (2000 W electrical, 1900 W heat, equilibrium 24.00 °C at mean outdoor 5.00 °C): thermostat 74.6 % comfort / 43.73 kWh · smart 75.0 % comfort / 40.00 kWh · unreachable preheat steps (smart) 1 · comfort lower reachable at mean outdoor: yes, occupied setpoint reachable: yes
- Reduced power (75 %) (1500 W electrical, 1425 W heat, equilibrium 19.25 °C at mean outdoor 5.00 °C): thermostat 0.0 % comfort / 36.00 kWh · smart 0.0 % comfort / 33.00 kWh · unreachable preheat steps (smart) 623 · comfort lower reachable at mean outdoor: no, occupied setpoint reachable: no
- Reduced power (50 %) (1000 W electrical, 950 W heat, equilibrium 14.50 °C at mean outdoor 5.00 °C): thermostat 0.0 % comfort / 24.00 kWh · smart 0.0 % comfort / 23.00 kWh · unreachable preheat steps (smart) 960 · comfort lower reachable at mean outdoor: no, occupied setpoint reachable: no
- Severely limited (35 %) (700 W electrical, 665 W heat, equilibrium 11.65 °C at mean outdoor 5.00 °C): thermostat 0.0 % comfort / 16.80 kWh · smart 0.0 % comfort / 16.10 kWh · unreachable preheat steps (smart) 960 · comfort lower reachable at mean outdoor: no, occupied setpoint reachable: no

## 5. Notes and exports

- Primary energy metric: electrical input energy of the heater (kWh).
- Comfort is evaluated on the actual indoor temperature during occupied periods only (20-22 °C band).
- The comparison is only valid because both controllers ran on identical plant, weather, occupancy, duration, time step and sensor settings.
- Lower energy consumption alone is not reported as an overall improvement.
- All numbers in this summary come from the local FastAPI backend; nothing is mocked or hardcoded in the dashboard.
- Companion exports: simulation_<controller>.csv (per-step time series), comparison_metrics.csv, validation_results.csv, robustness_results.csv.
