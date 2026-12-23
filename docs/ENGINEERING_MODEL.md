# Engineering Model — Intelligent Thermal Comfort Control

This document describes the mathematical model, the component models, both controller strategies, the simulation engine, the metric definitions, and the validation/robustness methodology implemented in `backend/app`. Every numerical value quoted here is produced by the code (see `data/results/` and `reports/RESULTS_TABLE.md`).

---

## 1. Notation and default parameters

| Symbol | Meaning | Unit | Default |
| --- | --- | --- | --- |
| `T_i(t)` | Actual indoor air / lumped-mass temperature | °C | `T_i(0) = 18.0` |
| `T_o(t)` | Outdoor temperature | °C | daily cosine, mean 5, amplitude 3, peak 15:00 |
| `T_meas` | Temperature reported by the sensor to the controller | °C | — |
| `R` | Thermal resistance between room and outdoor air | K/W | 0.01 |
| `C` | Lumped thermal capacitance of the room | J/K | 5 000 000 |
| `τ` | Thermal time constant `τ = R·C` | s | 50 000 (13.89 h) |
| `P_h` | Rated electrical heater power | W | 2000 |
| `η` | Heater efficiency | – | 0.95 |
| `u(t)` | Heater command (`1` = ON, `0` = OFF) | – | — |
| `Q_h(t)` | Thermal power delivered by the heater | W | `η·P_h·u` = 0 or 1900 |
| `Q_int` | Constant internal heat gains | W | 0 |
| `Δt` | Simulation time step | s | 60 |
| `b`, `σ` | Sensor bias and noise standard deviation | °C | 0, 0 |
| `E_el` | Electrical input energy of the heater (primary metric) | kWh | — |

Physical configuration (`config/default.json`, validated by `PhysicalConfig` in `backend/app/config.py`):

- `R ∈ (0, 10] K/W`, `C ∈ [1e4, 1e9] J/K`, `P_h ∈ [0, 20000] W`, `η ∈ (0, 1]`, `Q_int ∈ [0, 5000] W`, `T_i(0) ∈ [−20, 50] °C`.
- Simulation: `duration_hours ∈ [1, 168]`, `time_step_seconds ∈ [1, 3600]`, `time_step_seconds < 2·R·C` (explicit Euler stability, checked by `validate_time_step` and `ExperimentConfig`), `time_step_seconds ≤ duration`.

---

## 2. Thermal plant

### 2.1 Governing ODE

The single zone is modelled as one lumped thermal capacitance exchanging heat with the outdoor air through resistance `R`:

```text
C · dT_i/dt = (T_o − T_i)/R + Q_h + Q_int
```

with `Q_h = η · P_el,eff · u`, where `P_el,eff = min(P_h, power_limit)`. By default the power limit equals the rated power (`P_el,eff = P_h`). Implemented in `backend/app/models/thermal_room.py` (`ThermalRoom.net_thermal_power_w`, `temperature_derivative_k_per_s`).

### 2.2 Forward Euler integration

The right-hand side is evaluated with the start-of-step temperature held constant:

```text
T_i[k+1] = T_i[k] + (Δt_k / C) · [ (T_o[k] − T_i[k]) / R + Q_h[k] + Q_int ]
```

`Δt_k` is the nominal time step except for the final step, which is shortened to the remaining time when the duration is not an exact multiple of `Δt` (`Δt_k = min(Δt, t_end − t_k)`). The engine records the state at the **start** of each step together with the command applied during that step, so the logged indoor temperature `T_i[k]` is the value before the Euler update; the temperature after the last step is reported separately as `final_indoor_temperature_c`.

### 2.3 Stability

Forward Euler applied to the linear cooling equation is stable for `Δt < 2·R·C`. With the defaults `2·τ = 100 000 s`, so `Δt = 60 s` is far inside the stable region. The constraint is enforced at configuration validation time, so an unstable run cannot be requested. `ThermalRoom.step` itself rejects non-positive or non-finite steps and negative heater power.

### 2.4 Analytical solution (verification only)

For constant `T_o`, constant `Q_h` and constant `Q_int` (open loop, heater state fixed):

```text
T_eq = T_o + R · (Q_h + Q_int)
T_i(t) = T_eq + (T_i(0) − T_eq) · exp(−t / τ),    τ = R·C
```

This is implemented independently as `analytical_temperature_c` / `equilibrium_temperature_c` (module-level functions) and as `ThermalRoom.analytical_temperature_c`. The simulation loop never uses the analytical solution to advance the state.

Reference values for the default plant and `T_o = 5 °C`:

| Quantity | Value |
| --- | --- |
| `τ = R·C` | 50 000 s = 13.8889 h |
| `T_eq` heater OFF (`Q_h = 0`) | 5.000 °C |
| `T_eq` heater ON (`Q_h = η·P_h = 1900 W`) | 24.000 °C |
| `T_i(24 h)` heater OFF | 7.3093 °C |
| `T_i(24 h)` heater ON | 22.9342 °C |

### 2.5 Analytical heat-up time (used by the occupancy-aware preheater)

Inverting the analytical step response for the time to raise the temperature from `T_cur` to a target `T_tgt` under constant full heating (`Q_h = η·min(P_h, limit)`):

```text
T_eq_heat = T_o + R·(Q_h + Q_int)
if T_cur ≥ T_tgt            → 0
if T_eq_heat ≤ T_tgt        → unreachable (None)
otherwise:  t_heat = τ · ln( (T_eq_heat − T_cur) / (T_eq_heat − T_tgt) )
```

The controller calls `heating_time_to_target_s` with the **measured** temperature `T_meas`, the current outdoor temperature `T_o[k]` (held constant for the estimate), the plant `R`, `C`, `Q_int` and the maximum thermal power the heater can actually deliver (`η·P_el,eff`). The estimate is monotone and exact for the linear model with frozen weather; it is deliberately conservative about the future weather (no forecast is available to the controller).

---

## 3. Component models

The plant and its environment are separated into small modules. **No model class contains control logic, and no controller writes the room temperature.** The only way the indoor temperature changes is `ThermalRoom.step`.

### 3.1 Room — `backend/app/models/thermal_room.py`

- Holds the true indoor temperature and physical parameters (`R`, `C`, `Q_int`, `T_i(0)`).
- `step(time_step_seconds, outdoor_temperature_c, heater_thermal_power_w)` performs one Forward Euler update and returns the new temperature.
- `heat_transfer_to_outdoor_w(T_o) = (T_o − T_i)/R` (negative when losing heat).
- Rejects invalid parameters (`R ≤ 0`, `C ≤ 0`, `Q_int < 0`, negative heater power, non-finite inputs).

### 3.2 Sensor — `backend/app/models/sensor.py`

```text
T_meas = T_actual + b + ε,     ε ~ N(0, σ²)
```

- `bias_c` is a constant offset; `noise_std_c = 0` disables noise (`T_meas = T_actual + b`).
- A dedicated `random.Random(seed)` instance is created per simulation, so runs are reproducible for a given seed.
- **Common random numbers:** one standard-normal draw is consumed per measurement regardless of `σ`. Runs with different noise levels or controllers using the same seed therefore share the same underlying random sequence, which makes controller and noise-level comparisons fair.
- The sensor is the only path from the room to a controller: the engine passes `T_meas` in `ControlInput`, never the true temperature.

### 3.3 Heater — `backend/app/models/heater.py`

- Binary input `u ∈ {0, 1}`; effective electrical power `P_el,eff = min(rated_power_w, power_limit_w)` when ON, `0` when OFF.
- Delivered thermal power `Q_h = η · P_el,eff · u`.
- Step energy for a step of length `Δt`: `E_el = P_el,eff · u · Δt` (J, converted to kWh by `/3 600 000`), `E_th = Q_h · Δt`.
- The enforceable `power_limit_w` must satisfy `0 ≤ power_limit_w ≤ rated_power_w`.
- The heater **never** calculates or modifies temperature; it only converts a command into power and energy.

### 3.4 Outdoor temperature — `backend/app/models/environment.py`

Two deterministic profiles of simulation time `t` (seconds from the start):

| Profile | Formula |
| --- | --- |
| `constant` | `T_o(t) = constant_temperature_c` |
| `daily_sine` | `T_o(t) = mean_temperature_c + amplitude_c · cos( 2π · (hour_of_day − peak_hour) / 24 )`, `hour_of_day = (t / 3600) mod 24` |

The default profile has mean 5 °C, amplitude 3 K and peak at 15:00, so the minimum is 2 °C at 03:00 and the maximum is 8 °C at 15:00. The profile is periodic with 24 h and identical for both controllers in a comparison.

### 3.5 Occupancy schedule — `OccupancySchedule` (`environment.py`)

- A list of daily periods `{start: "HH:MM", end: "HH:MM"}` in 24-hour clock format. A period with `end ≤ start` wraps past midnight (e.g. `22:00 → 06:00`).
- Adjacent periods are merged; empty periods (`start == end`), overlapping periods and empty schedules are rejected with `ValueError` (and therefore HTTP 422 at the API boundary).
- `is_occupied(t)` uses half-open intervals `[start, end)` evaluated at the step start time; the default schedule is occupied 07:00–09:00 and 17:00–23:00 (8 h/day).
- `seconds_until_next_occupied(t)` returns the time to the next occupied start (0 if currently occupied, `None` if the schedule has no future start). This is the only look-ahead the controllers receive, and it is derived purely from the schedule, not from the room state.

---

## 4. Controller interface

Both controllers share `BaseController` (`backend/app/controllers/base_controller.py`) and one
validated configuration value:

- **`ControlInput`** (everything a controller may know at step `k`): `time_seconds`, `measured_temperature_c`, `outdoor_temperature_c`, `occupied`, `seconds_until_next_occupied`, `max_heater_thermal_power_w`, `thermal_resistance_k_per_w`, `thermal_capacitance_j_per_k`, `internal_heat_gains_w`. No true room temperature, no future outdoor temperature, no future occupancy state beyond the scheduled next start.
- **`ControlDecision`**: `heater_on` (bool), `target_temperature_c`, `mode` (`heating`, `maintaining`, `setback`, `preheating`, `idle`), `reason` (human-readable explanation), `preheat_target_reachable` (`True` / `False` / `None` when no preheat estimate applies), `estimated_heating_time_s`.
- Common properties: `controller_id`, `display_name`, `config`, `configuration`, `target_temperature_c`; methods `decide(inputs)`, `reset()`.
- **Shared minimum switching interval:** `controllers.minimum_switch_interval_s` is validated in `0–3600 s`, with default `300 s`. Both controller constructors receive this value and apply it in `BaseController._limit_switching()`. A requested OFF→ON or ON→OFF change is rejected until at least this many seconds have elapsed since the previous applied switch.

### 4.1 Strategy 1 — conventional thermostat with hysteresis (`thermostat.py`)

Fixed parameters: `setpoint_c = 21`, `lower_threshold_c = 20`, `upper_threshold_c = 22` (validated `lower < setpoint < upper`). The thermostat ignores occupancy and the outdoor temperature.

```text
if T_meas < lower_threshold:  heater_on = True   (mode = heating)
elif T_meas > upper_threshold: heater_on = False (mode = idle)
else:                          heater_on = previous state (mode = maintaining if ON else idle)
target = setpoint_c
```

- Hysteresis (state memory) prevents chattering inside the 20–22 °C band.
- `reset()` clears the stored heater state and decision.
- The reported `preheat_target_reachable` is always `True` for the thermostat (it performs no preheat estimation), so `unreachable_target_steps` is 0 for the thermostat in every experiment.

### 4.2 Strategy 2 — occupancy-aware rule-based controller (`occupancy_aware.py`)

Parameters: `occupied_setpoint_c = 21`, `setback_setpoint_c = 17`, `occupied_hysteresis_band_c = 1.0` (thresholds 20 / 22), `unoccupied_hysteresis_band_c = 0.5` (thresholds 16.5 / 17.5), `preheat_lead_time_minutes = 360` (validated `setback ≤ occupied`, bands in `[0.05, 5]`, lead in `[0, 720]`).

At each step:

1. **Preheat estimation (only while unoccupied, with a known future occupied start):**
   - `t_heat = heating_time_to_target_s(T_meas, 21 °C, T_o[k], R, C, η·P_el,eff, Q_int)`.
   - `target_reachable = (t_heat is not None)` is reported whenever such an estimate applies (unoccupied steps with a future occupied start); while occupied (or with no future occupied start) it is `None`. Unreachable preheat targets are therefore counted step by step in the logged `target_reachable` field.
   - If preheating is not yet latched and the remaining time until occupancy `t_rem = seconds_until_next_occupied` satisfies `t_rem ≤ lead_time`, preheating latches when `t_heat is None` (unreachable under maximum heating) **or** `t_heat ≥ t_rem` (full power must start now to reach the occupied setpoint in time).
   - Once latched, preheating stays active until occupancy starts, even if weather changes make the estimate shorter later (no chatter).
2. **Occupancy start:** when `occupied` becomes true, the preheat latch is cleared and the heater state is retained, so normal occupied control continues seamlessly.
3. **Control law:**
   - `occupied` or preheating latched: hysteresis with the occupied band `[20, 22]` around 21 °C; target = 21 °C. Mode = `preheating` while latched and still unoccupied; otherwise `heating` (ON below 20 °C), `maintaining` (ON inside the band) or `idle` (OFF).
   - unoccupied and not preheating: hysteresis with the setback band `[16.5, 17.5]` around 17 °C; target = 17 °C; mode = `setback`.
4. **`reset()`** clears both the stored heater state and the preheat latch.

The controller never writes a temperature: its only actuator output is `heater_on`.

**Behavioural consequences (verified by tests and experiments):**

- With default parameters the controller is in `setback` at night, starts `preheating` 6 h before the 07:00 occupied period (latched at 01:00 in the default scenario, when the analytical heat-up time first exceeds the remaining time), reaches the occupied band, and continues occupied hysteresis until 09:00.
- Preheating is intentionally bounded by `preheat_lead_time_minutes`: if the room cannot be heated to 21 °C within the lead window (for example a short lead of 60–240 min, or a very cold day), the controller starts as early as the rule allows rather than earlier, and comfort may degrade. This is visible honestly in the sensitivity and scenario results.
- If the heater cannot reach the occupied setpoint at all (`T_eq_heat ≤ 21 °C`), preheating latches as soon as the lead window opens and the decision is flagged unreachable (`target_reachable = False`). The controller does not pretend the target is achievable.
- In the default scenario the room cools to 16.93 °C at 01:00 (the minimum over the whole run, while unoccupied). At that moment the 360 min preheat window for the 07:00 occupancy opens and the analytical heat-up time under full heating exceeds the remaining 6 h, so preheating latches immediately. Six hours of heating still brings the room only to 18.51 °C by 07:00 (outdoor 2–3.5 °C, τ = 13.9 h); the occupied temperature stays below 20 °C throughout the 07:00–09:00 morning period and only enters the band just before 09:00. The evening preheat starts at 11:00 and reaches 20.62 °C at 17:00; the 17:00–23:00 period is maintained inside the band, giving 75.0 % overall occupied comfort (6 of 8 occupied hours). This morning shortfall is a real limitation of the fixed lead-time rule, not a logging artefact: at 360 min the rule cannot start earlier than the window allows. With leads of 480–720 min preheating already latches at t = 0; the morning period is still below 20 °C (19.37 °C at 07:00, same as the thermostat) and the evening period gains a brief overshoot above 22 °C (18:23) and a dip below 20 °C (around 20:17), so comfort ends slightly lower at 74.17 % (−0.42 pp vs baseline) while saving 7.62 %.
- In the 168 h duration run, the repeated daily cycle reaches **77.7381 % smart occupied comfort** versus **95.7440 %** for the thermostat (−18.006 pp). The 168 h series was divided into 24 h days: day 1 had 25.0 % below-band occupied time, while days 3–7 had approximately 25.21–26.25 % below-band occupied time. This is a limitation of the existing fixed 360 min setback/preheat rule: the initial first-day transient is followed by a repeated low-temperature regime, and the shipped rule is not able to maintain the 20 °C lower comfort limit as the cycle settles. No controller parameter or behaviour was changed to improve this result.

---

## 5. Simulation engine (`backend/app/simulation/engine.py`)

`run_simulation(config, controller_id)` executes exactly the following sequence for each step `k`, with `t_k` the start-of-step time and `Δt_k = min(Δt, t_end − t_k)`:

1. Current simulation time `t_k`.
2. Outdoor temperature `T_o[k]` from the deterministic profile at `t_k`.
3. Occupancy state `occupied[k]` and `seconds_until_next_occupied` at `t_k`.
4. Actual room temperature `T_i[k]` from the thermal model.
5. Sensor measurement `T_meas[k] = T_i[k] + b + ε[k]`.
6. Controller evaluation using `T_meas[k]`, occupancy, time, outdoor temperature and plant limits (never `T_i[k]`).
7. Binary heater command `u[k]` returned by the controller.
8. Command applied to the virtual heater → `P_el[k]`, `Q_h[k]`.
9. Thermal input: delivered heater power + envelope exchange + internal gains.
10. Forward Euler update of the room temperature → `T_i[k+1]`.
11. Electrical and thermal energy of the step (`E_el[k]`, `E_th[k]`).
12. Logging of every relevant variable (state at the start of the step plus the applied command, target, mode and reachability flag).
13. Clock advance `t_{k+1} = t_k + Δt_k`.

After the loop, metrics are computed from the logged series, with `final_indoor_temperature_c = T_i` after the last step (i.e. `T_i[N]`, not `T_i[N−1]`).

**Final partial step:** `number_of_steps = ceil(duration_s / Δt)`; the last step length is `duration_s − simulated_s`, so e.g. 1.5 h at Δt = 60 s yields 90 steps of 60 s and the total simulated duration is exactly 5400 s. Energy, heater ON time, comfort and mean/std are all weighted by the actual step durations.

**Logged series keys** (`SERIES_KEYS`): `time_seconds`, `time_hours`, `step_seconds`, `indoor_temperature_c`, `measured_temperature_c`, `outdoor_temperature_c`, `target_temperature_c`, `occupied`, `heater_on`, `heater_electrical_power_w`, `heater_thermal_power_w`, `step_energy_kwh`, `cumulative_energy_kwh`, `controller_mode`, `target_reachable`.

**Comparison (`run_comparison`):** runs the thermostat (baseline) and the occupancy-aware controller (alternative) sequentially on the same validated `ExperimentConfig` (fresh room, sensor, heater, controller instances), then verifies identical conditions from the logged series and returns `identical_conditions.all_identical` together with per-check booleans (`same_initial_indoor_temperature`, `same_outdoor_temperature_series`, `same_occupancy_series`, `same_time_grid`, `same_step_durations`). Because the sensor instances share the seed and draw from the same sequence, both controllers also receive identical noise realisations at each step.

---

## 6. Metrics (`backend/app/simulation/metrics.py`)

All time-based quantities are weighted by actual step durations `Δt_k`. Comfort is evaluated on the **actual** indoor temperature `T_i[k]` (not `T_meas`), on **occupied** steps only (`occupied[k] = True`), using the comfort band `[T_low, T_up]` (default `[20, 22] °C`), which is used for evaluation only and never for control.

| Metric | Definition |
| --- | --- |
| `steps`, `simulated_duration_seconds` | Number of logged steps; sum of `Δt_k` |
| `total_electrical_energy_kwh` | `Σ E_el[k]` in kWh (primary energy metric) |
| `total_thermal_energy_delivered_kwh` | `Σ (Q_h[k] · Δt_k) / 3 600 000` |
| `heater_on_seconds`, `heater_on_hours`, `heater_duty_cycle_percent` | `Σ Δt_k` over steps with `u[k] = 1`; divided by total duration for the duty cycle |
| `heater_activation_count`, `heater_activations_per_hour` | Number of transitions OFF→ON (a first step with heater ON counts as one activation); per hour |
| `average_indoor_temperature_c`, `indoor_temperature_std_c` | Duration-weighted mean and population standard deviation of `T_i[k]` over the whole run |
| `min_indoor_temperature_c`, `max_indoor_temperature_c` | Minimum / maximum of `T_i[k]` over the whole run |
| `final_indoor_temperature_c` | True room temperature after the last Euler update (`T_i[N]`) |
| `occupied_seconds`, `occupied_hours` | Total duration of occupied steps |
| `occupied_comfort_percent` | `100 · (occupied time with T_low ≤ T_i[k] ≤ T_up) / occupied time` |
| `occupied_discomfort_seconds`, `occupied_discomfort_hours` | Occupied time with `T_i[k] < T_low` or `T_i[k] > T_up` |
| `occupied_degree_hours_below` | `Σ max(0, T_low − T_i[k]) · Δt_k / 3600` over occupied steps (K·h) |
| `occupied_degree_hours_above` | `Σ max(0, T_i[k] − T_up) · Δt_k / 3600` over occupied steps (K·h) |
| `max_occupied_comfort_deviation_c` | `max` over occupied steps of `max(0, T_low − T_i[k], T_i[k] − T_up)` |
| `unreachable_target_steps` | Number of steps with `target_reachable is False` — unoccupied steps where the occupancy-aware controller's analytical preheat estimate cannot reach the occupied setpoint with the available heater power at the current outdoor temperature (`None` while occupied, so only unoccupied steps can count) |

### 6.1 Comparison, saving % and verdict

- **Energy difference** `ΔE = E_base − E_alt` (positive means the alternative uses less). **Energy saving %** `= 100 · (E_base − E_alt) / E_base`, or `null` when `E_base ≤ 0` (division by zero is reported as "not comparable", never as 0 % or infinity). Outcomes: `saving` (`ΔE > 1e-12 kWh`), `increase` (`ΔE < −1e-12`), `equal`, `not_comparable`.
- **Comfort difference** `ΔC = C_alt − C_base` in percentage points (pp). Outcomes: `improved` (`> +0.05 pp`), `degraded` (`< −0.05 pp`), `unchanged` (within ±0.05 pp).
- **Verdict** combines both dimensions:

| Energy outcome | Comfort improved | Comfort unchanged | Comfort degraded |
| --- | --- | --- | --- |
| saving | `energy_saved_comfort_improved` | `energy_saved_comfort_unchanged` | `energy_saved_comfort_degraded` (explicit trade-off wording) |
| increase / equal | `energy_not_saved_comfort_improved` / `_unchanged` / `_degraded` | | |
| not comparable | `not_comparable` | | |

When comfort is degraded and energy is saved, the overall statement explicitly says that lower energy consumption is **not** an overall performance improvement because occupied comfort became worse. Secondary comparisons returned by `compare_metrics`: average/min/max/std indoor temperature, final indoor temperature, heater ON hours, activation count, duty cycle, discomfort hours, degree-hours below/above (baseline, alternative, difference).

---

## 7. Validation methodology (`backend/app/validation/model_validation.py`)

Reference conditions are fixed independently of the submitted scenario: constant outdoor temperature 5 °C, 24 h duration, Δt = 60 s, analytical tolerance ±0.05 K. Physical parameters (`R`, `C`, `P_h`, `η`, `Q_int`, `T_i(0)`) are taken from the submitted configuration so the validation tests the plant the user actually configured. The validation is honest: checks fail when the physics is wrong (e.g. zero heater power fails the heating check), it is not hard-wired to "passed".

### 7.1 Physical checks (7)

1. **Parameter validation** — invalid `R`, `C`, `Q_int`, `η`, `P_h`, power limit, `Δt ≤ 0` and `Δt ≥ 2RC` raise `ValueError`.
2. **Heat transfer direction** — `(T_o − T_i)/R = −1000 W` for `T_o = T_i − 10 K` and `+1000 W` for `T_o = T_i + 10 K` with `R = 0.01`.
3. **Heating raises temperature** — with `T_o = T_i` and `Q_h = η·P_h = 1900 W`, one 60 s step raises `T_i` by `Δt·Q_h/C = 0.0228 K`.
4. **Cooling lowers temperature** — with `Q_h = 0` and `T_o = T_i − 10 K`, one 60 s step changes `T_i` by `−0.012 K`.
5. **Equilibrium with heater OFF** — `T_eq = T_o + R·Q_int = 5.000 °C`; a room initialised there drifts `0` K over 60 steps.
6. **Equilibrium with heater ON** — `T_eq = T_o + R·(η·P_h + Q_int) = 24.000 °C`; drift over 60 steps is `0` K.
7. **Time-constant response** — `τ = R·C = 50 000 s`; after one `τ` the analytical deviation from equilibrium is `e⁻¹ = 36.79 %` of the initial deviation.

### 7.2 Analytical comparison

Open-loop cases (heater fixed ON with `Q_h = 1900 W`, and heater OFF with `Q_h = 0`), 24 h at Δt = 60 s, constant `T_o = 5 °C`, initial `T_i = 18 °C`. The Forward Euler result is compared with the exact analytical solution; the case passes when `|T_euler − T_analytical| ≤ 0.05 K`.

### 7.3 Time-step sensitivity

Same two open-loop cases run at Δt = 60, 30 and 10 s. Requirements: each step is numerically stable; the absolute error must decrease monotonically as Δt shrinks for **both** cases; and every case must be within the ±0.05 K tolerance. The function records `errors_decrease_as_step_shrinks`, `convergence_by_case` (per-case monotonicity) and `all_within_tolerance`.

### 7.4 Actual results (default configuration)

| Check | Result |
| --- | --- |
| Overall status | `passed` |
| Physical checks | 7 / 7 |
| Analytical comparison | 2 / 2 within ±0.05 K |
| Heater ON (1900 W): analytical / Euler / error | 22.9342 °C / 22.9353 °C / 0.00111 K (0.0048 %) |
| Heater OFF (0 W): analytical / Euler / error | 7.3093 °C / 7.3069 °C / 0.00239 K (0.0328 %) |
| Δt = 60 s errors (ON / OFF) | 0.00111 K / 0.00239 K |
| Δt = 30 s errors (ON / OFF) | 0.00055 K / 0.00120 K |
| Δt = 10 s errors (ON / OFF) | 0.00018 K / 0.00040 K |
| Errors decrease monotonically | yes (both cases) |

Halving the time step approximately halves the error, consistent with the first-order accuracy of Forward Euler.

---

## 8. Robustness methodology (`backend/app/validation/robustness.py`)

### 8.1 Sensor noise

Levels applied to the submitted configuration (both controllers, identical conditions): **none** (σ = 0), **small** (σ = 0.2 °C) and **large** (σ = 0.5 °C), with the configured sensor bias (default 0 °C) and a fixed seed (42 unless the submitted configuration changes it). Because the sensor consumes one standard-normal draw per step regardless of σ, all levels and both controllers share the same noise realisations. For each level and controller the backend reports all metrics plus deltas versus the noise-free run: `energy_delta_kwh`, `comfort_delta_percentage_points`, `heater_on_hours_delta`, `switching_delta`.

### 8.2 Heater power limitation

Power levels are fractions of the configured rated heater power: **nominal 100 %**, **reduced 75 %**, **reduced 50 %**, **severely limited 35 %** (2000, 1500, 1000, 700 W for the default). For each level the reduced power is applied to the physical plant (the virtual heater's power limit), so the closed-loop simulation actually runs with the limited heater; the occupancy-aware controller receives the same limited `max_heater_thermal_power_w` in its inputs and therefore uses it in the preheat estimate. For each level the backend reports:

- `heater_power_w` (effective electrical cap), `max_electrical_power_w`, `max_thermal_power_w = η·P`;
- `mean_outdoor_temperature_c` (configured daily mean or constant value);
- `equilibrium_temperature_at_mean_outdoor_c = T_o,mean + R·(η·P + Q_int)`;
- `comfort_lower_reachable_at_mean_outdoor` (`T_eq > T_low`) and `occupied_setpoint_reachable_at_mean_outdoor` (`T_eq > T_occupied_setpoint`);
- for both controllers: all metrics, `max_observed_electrical_power_w`, `max_observed_thermal_power_w`, `power_limit_respected` (observed maxima never exceed the caps within a numerical tolerance) and `unreachable_target_steps`.

`all_power_limits_respected` aggregates the per-run checks. With the default plant, the equilibria at mean outdoor 5 °C are 24.00 °C (100 %), 19.25 °C (75 %), 14.50 °C (50 %) and 11.65 °C (35 %) — from 75 % down, even the 20 °C comfort lower limit is physically unreachable on average, and comfort collapses for both controllers. The full experiment output is in `reports/RESULTS_TABLE.md` §7 and `data/results/robustness.json`.

### 8.3 72 h heater-power recovery test

`scripts/recovery_test.py` uses `run_simulation()` from the real engine for every run; it
does not duplicate the closed-loop loop or thermal model. The script runs 72 h for both
controllers, changes the virtual-heater power limit to 50 % (1000 W electrical, 950 W
thermal) from 30 h through 42 h, and restores the 2000 W nominal limit after 42 h.

An important assumption is that the controller knows the reduced limit: `run_simulation`
passes `heater.max_thermal_power_w` to `ControlInput.max_heater_thermal_power_w`, so the
occupancy-aware preheat estimate uses the same 1000 W electrical / 950 W thermal limit
present at the physical heater. This is a simulated supervisory fault, not an
unobserved hardware fault.

Fresh outputs are:

| Controller | Healthy comfort | Fault comfort | Recovery time after restoration |
| --- | ---: | ---: | ---: |
| Thermostat | 91.1111 % | 69.5833 % | 4.0167 h |
| Occupancy-aware | 82.8472 % | 49.9306 % | 23.0000 h |

The smart controller's fault run also reports 543 unreachable preheat steps; the
thermostat reports 0. CSV and JSON outputs are in `data/results/recovery_test.csv` and
`data/results/recovery_test.json`; the plot is `reports/recovery_test.png`.

---

## 9. Assumptions, numerical notes and limitations

- **Ideal binary heater:** no start-up transient, constant efficiency, and a configurable minimum switching interval (300 s default) shared by both controllers. Extra switching caused by sensor noise is limited by this interval and otherwise not physically penalised beyond the energy it consumes.
- **Frozen-weather preheat estimate:** the analytical heat-up time holds the current `T_o[k]` constant. With the default daily cycle, the afternoon warming and evening cooling are not predicted by the controller; the fixed lead-time window is the only look-ahead. This is why the default 360 min lead is a scenario-dependent choice and why multi-day runs with the same rules show comfort degradation.
- **Single zone, single capacitance:** one temperature represents the whole room; no envelope mass separate from air, no solar gains, no humidity or latent loads, no occupancy heat gains (internal gains are a constant optional parameter, default 0).
- **Step-start sampling:** a logged record describes the interval `[t_k, t_k + Δt_k)` with temperature, occupancy and heater state sampled at `t_k`; the final state after the last step is reported by `final_indoor_temperature_c`. For small Δt the difference between start-of-step and end-of-step comfort accounting is negligible, and the metric convention is applied consistently to both controllers.
- **Comfort band `[20, 22] °C`** is a proxy metric, not a full thermal-comfort standard (no PMV/PPD, clothing, air speed). It is fixed for evaluation and is not used by either controller; the occupancy-aware controller's own targets are the configurable `occupied_setpoint_c` / `setback_setpoint_c` with hysteresis half-bands.
- **Deterministic scenario presets:** weather is a deterministic daily cosine (or constant); sensor noise is the only stochastic element and is fully seeded.
