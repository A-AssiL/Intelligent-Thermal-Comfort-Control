# User Guide — Intelligent Thermal Comfort Control Dashboard

This guide walks through every part of the dashboard and the common workflows. Startup commands are in the [README](../README.md#1-quick-start-windows).

**Project:** Intelligent Thermal Comfort Control  
**Project ID:** MP01 — Smart-Building Control  
**Team Members:** Assil Anoune and Ahmed Aziz

---

## 1. Before you start

1. Start the backend (see README):

   ```powershell
   Open PowerShell in the project folder.
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
   ```

2. Open <http://127.0.0.1:8000/> in a modern browser.

On load the dashboard:

- calls `GET /api/health`, `GET /api/config` and `GET /api/scenarios` in parallel;
- fills the configuration form with the default configuration and the `default_24h` scenario;
- runs the full experiment once (`POST /api/compare`, `POST /api/validate`, `POST /api/robustness` in parallel) and renders the eight page views.

You will see a loading card in each section during the first run (normally under a second). The sidebar pill shows **Backend online** with the version, scenario count and "local FastAPI".

### Sidebar and top bar

| Element | What it does |
| --- | --- |
| Sidebar navigation (8 links) | Switches among Home, How it works, Configuration, Live visualization, Comparison, Validation, Robustness, and Results & export |
| Backend status pill | Online/offline state and service version; updates every 30 s via `/api/health` |
| **Swagger UI**, **ReDoc**, **Health JSON** | Open `/docs`, `/redoc` and `/api/health` in a new tab |
| **Run full experiment** (top right) | Re-runs comparison, validation and robustness with the form's current values (same as *Apply & run full experiment*). Disabled while a request is running or the backend is offline |
| Global alert | Appears when a request fails or the backend is lost while the page is open; carries a **Retry connection** button when retrying can help |

### If the backend is offline

- **Not running when the page loads:** the status pill reads **Backend offline — Start the server, then retry**; data pages show a **Backend not reachable** card with a **Retry connection** button; the scenario list and configuration area explain that they load from the backend.
- **Lost while the page is open:** run buttons are disabled while offline and the health check (every 30 s) or the failed action shows a global alert explaining that the local backend cannot be reached. Results already on screen stay visible; once `/api/health` responds again the pill returns to **Backend online** and the alert clears (click **Retry connection** when the alert offers it).

---

## 2. Section-by-section tour

### 2.1 Home — Experiment at a glance

Shows the headline of the **last full experiment**:

- **6 KPI tiles:** Baseline energy · thermostat (kWh), Smart controller energy (kWh), Electrical energy saving (%, with the kWh difference), Baseline occupied comfort (%), Smart occupied comfort (%), Comfort change (pp, smart minus baseline).
- **Verdict card:** one of seven honest verdicts with a coloured badge, the verdict code, the overall statement and separate energy/comfort statements plus notes. Verdict titles:
  - Energy saved & comfort improved
  - Energy saved, comfort unchanged
  - Energy saved, comfort degraded — trade-off
  - No energy saved, comfort improved / unchanged / degraded
  - Not comparable
- **Two charts:** electrical energy and occupied comfort, baseline vs occupancy-aware.
- **Active experiment card:** chips summarising the parameters applied to every result on the page (scenario label, outdoor profile, duration, Δt, occupancy, comfort band, plant, sensor, preheat lead).
- **Three info cards:** physical model, controllers, verification status (validation/robustness one-liners).

> A saving combined with a comfort loss is shown in amber as a **trade-off**, never as an overall improvement. The wording and the verdict come from the backend (`summary.verdict`), the UI only colours them.

### 2.2 How it works

The page shows an animated SVG feedback loop for the environment, thermal zone,
sensor, controller and heater. It is explanatory only; all numerical state is
produced by the backend, not animated with sample values.

### 2.3 Configuration — Scenario and parameters

**Scenario presets** (from `config/scenarios.json`): four cards — *Default winter day (24 h)*, *Constant outdoor 5 °C (24 h)*, *Cold snap (24 h)*, *Mild day (24 h)*, each showing its description and key meta (duration/Δt, weather, preheat lead). Clicking a card loads its configuration into the form and immediately runs the full experiment with it. The applied card carries an **Active** badge; after you edit a field the badge disappears and the card shows **Modified · rerun →**; other cards show **Load & run →**. Scenario cards are disabled while a run is in progress or the backend is offline.

**Experiment configuration form** — 7 grouped cards / 27 parameter controls with labels, units and hints (26 numeric controls plus 1 profile select). The separate occupancy-schedule editor adds 4 time inputs for the default two periods, so there are 31 field inputs in the full form:

| Group | Fields |
| --- | --- |
| Thermal plant | Initial indoor temperature (°C), Thermal resistance R (K/W), Thermal capacitance C (J/K), Heater rated power P (W), Heater efficiency η, Internal heat gains Q (W) |
| Simulation horizon | Duration (h, 1–168), Time step Δt (s) |
| Outdoor temperature | Profile (select: *Daily cycle (cosine)* or *Constant*), then profile-specific fields: Constant outdoor temperature (°C), or Daily mean temperature (°C) / Daily amplitude (K) / Peak hour (h) |
| Sensor model | Noise standard deviation σ (°C), Constant bias b (°C), Random seed |
| Comfort band | Lower comfort limit (°C), Upper comfort limit (°C) — used for evaluation only |
| Shared controller setting | Minimum switching interval (s), default 300 s, applied to both controllers |
| Strategy 1 · Conventional thermostat | Setpoint (°C), Lower threshold (switch ON) (°C), Upper threshold (switch OFF) (°C) |
| Strategy 2 · Occupancy-aware controller | Occupied setpoint (°C), Setback setpoint (°C), Occupied hysteresis half-band (K), Setback hysteresis half-band (K), Preheat lead time (min) |

Profile-specific outdoor fields appear only for the selected profile (the hidden fields keep their values).

**Occupancy schedule editor** (below the form groups): a list of daily periods with `start` and `end` time inputs, a remove button per row and **+ Add period**. A period such as `22:00 → 06:00` wraps past midnight; adjacent periods are merged by the backend; empty or overlapping periods are rejected. Default: `07:00–09:00` and `17:00–23:00`.

**Derived quantities (live preview)** — 7 tiles that update as you type: thermal time constant τ = R·C, explicit Euler stability (Δt vs 2τ = 2·R·C), number of simulation steps (including a final partial step when the duration is not a multiple of Δt), equilibrium temperatures (heater OFF / ON at the configured outdoor mean or constant), occupancy schedule (hours per day and number of periods, or *Invalid* with the reason), preheat capability (full-power heat-up time from the setback setpoint to the occupied setpoint at the outdoor mean vs the lead window — *Target unreachable* if the maximum equilibrium is at or below the occupied setpoint, *No heating needed* if setback ≥ occupied), and the sensor setting (σ, bias, seed and the measurement formula; flagged when noise or bias is non-zero).

**Actions:**

- **Load backend defaults** — resets the form to `config/default.json`.
- **Revert unsaved edits** — restores the last applied configuration.
- **Apply & run full experiment** — validates locally, then sends `POST /api/compare`, `/api/validate`, `/api/robustness` in parallel and refreshes every section.

**Validation:**

- Local checks run before any request (same ranges as the backend): invalid fields get a red message and the summary *"Fix the highlighted field before running the experiment."*; nothing is sent.
- If the backend rejects a request (HTTP 422), the app switches to Configuration, highlights the reported fields with the backend's message (e.g. `Must be at least 0.`), and shows the detail in the form error area. Previous results remain visible.

### 2.4 Live visualization — Time-series explorer

- **Controller toggle** (*Occupancy-aware controller* / *Conventional thermostat*): switches the displayed run instantly without a request — both runs of the last full comparison are already in memory. If the live view currently shows a single-controller run, switching first returns to the comparison data for that controller.
- **Timeline slider** and **Play/Pause**: drag to any step, or play through the run (~90 ms per tick). The time label shows the clock (`HH:MM`) and the step label shows `Step 721 of 1,440`.
- **Speed controls**: 1×, 5× and 20× change the number of timeline steps advanced per tick.
- **Animated SVG room**: the room colour changes with `indoor_temperature_c`, the
  heater glows and pulses while `heater_on` is true, the person appears inside when
  `occupied` is true, three outward arrows animate heat loss, and the external
  thermometer follows the same indoor-temperature series.
- **Current-step stats (8 tiles):** indoor temperature (actual) with comfort status and deviation from the band, measured temperature (with the sensor residual when noise/bias is active), outdoor temperature (with the daily profile description), controller target (occupied / unoccupied regime), heater state (ON/OFF with electrical → thermal power), operating mode with colour dot, cumulative electrical energy (with the energy of the current step), and occupancy state with the comfort band.
- **Source note:** states whether the live view mirrors the last full comparison or a single-controller run, and whether the form changed since then.
- **4 charts:**
  1. *Indoor vs outdoor temperature* — actual indoor temperature, outdoor temperature, and (only when noise or bias is non-zero) the dashed measured-temperature line; occupancy periods shaded; legend includes the occupied-period band.
  2. *Indoor temperature vs controller target* — actual indoor temperature, step line of the controller target temperature, shaded comfort band and occupancy periods.
  3. *Heater ON/OFF state* — digital heater command per step (ON = 1, OFF = 0, step line with light fill) and occupancy periods.
  4. *Cumulative electrical energy* — cumulative electrical energy of the controller currently displayed, with occupancy periods.

Hover (or touch) any chart to show a pointer tooltip with the time and the exact values of every series at that point.

### 2.5 Comparison — Conventional thermostat vs occupancy-aware control

Rendered from the last full comparison:

- **4 KPI cards:** electrical energy saving (%, with kWh difference), occupied comfort change (pp, with both percentages), discomfort duration change (h), max comfort deviation change (K, with baseline and smart values).
- **Verdict card:** the same honest verdict and statements as on Overview.
- **5 charts:** electrical energy (bars), occupied comfort (bars), indoor temperature of both controllers over time (with comfort band and occupancy bands), occupied discomfort duration (bars, hours), and cumulative electrical energy of both controllers.
- **Metric table:** 16 comparison rows with units, baseline, occupancy-aware and change (smart minus baseline) — electrical and delivered thermal energy, occupied comfort/discomfort, degree-hours below/above, max deviation, heater ON time, duty cycle, activations, unreachable preheat steps, average/min/max/std indoor temperature and final indoor temperature.
- **Identical-conditions verification card:** confirms both runs had the same initial temperature, outdoor series, occupancy series, time grid and step durations, plus a footnote with horizon, Δt and sensor settings.

The default run shows: 43.73 kWh vs 40.00 kWh (−8.54 %), comfort 74.6 % vs 75.0 % (+0.42 pp), verdict **Energy saved & comfort improved** — but note that degree-hours below the band rose from 0.77 to 2.37 K·h and maximum deviation from 0.63 to 1.49 K, because the occupancy-aware run allows a deeper dip during the morning preheat. Those secondary metrics are shown precisely so that trade-offs are not hidden by the headline percentage.

For the 168 h repeated-day sensitivity run, the smart controller is 77.7381 %
occupied comfort versus 95.7440 % for the thermostat (−18.006 pp). The first day
includes the initial transient; days 3–7 retain roughly 25–26 % below-band occupied
time. This is a limitation of the existing fixed 360 min setback/preheat rule,
which was not changed for this result.

### 2.6 Validation — Model verification and numerical checks

- **4 KPI tiles:** Validation status (*Passed* / *Failed*), Physical checks (e.g. `7 / 7`), Analytical comparison (e.g. `2 / 2`, within ±0.05 K at Δt = 60 s), Largest analytical error (e.g. `0.0024 K`) with the monotonic error-decrease flag. If any check fails, a red failure banner appears below them.
- **Reference conditions and derived quantities card:** thermal time constant τ = R·C (50 000 s = 13.89 h), equilibrium with heater OFF (5.0000 °C), equilibrium with heater ON (24.0000 °C), initial indoor temperature, reference outdoor temperature, duration, comparison time step, tolerance, plus a footnote listing the time-step levels and the plant parameters used.
- **Executable physical checks card:** all seven checks with pass/fail badge, name and the actual measured evidence text produced by the run.
- **Analytical solution comparison card:** a grouped bar chart comparing the analytical and Forward Euler final temperatures for the heater ON (1900 W) and heater OFF (0 W) open-loop cases at constant 5 °C for 24 h, followed by the table: delivered heat, analytical final (°C), numerical final (°C), |error| (K), relative error, result (within ±0.05 K).
- **Time-step sensitivity card:** a callout with the monotonic-convergence verdict, a grouped bar chart of absolute final-temperature error for Δt = 60 / 30 / 10 s (heater ON and heater OFF) with a horizontal tolerance line at ±0.05 K, and the table with numerical/analytical finals, errors, relative errors and result per case. Unstable steps (if a configuration ever produces one) are marked *Unstable* / *Integration rejected*.

Validation always uses constant outdoor 5 °C and 24 h as reference conditions, but takes the plant parameters (R, C, P_h, η, Q_int, T_i(0)) from your current configuration — so an invalid plant (e.g. zero heater power) is shown as failed rather than hidden.

### 2.7 Robustness — Sensor noise and heater-power limitations

At the top: **4 KPI tiles** (Heater power limits respected — Yes/No across the 14 robustness runs; Smart comfort at large noise with its change vs noise-free and the thermostat's change; Lowest equilibrium temperature at 35 % power; Unreachable preheat steps at 35 % power) and an info callout *How the robustness tests work* explaining that noise is added only to the measured temperature seen by the controllers and that power limitation changes the physical heater and the controller's estimate.

**Sensor noise** (none, small σ = 0.2 °C, large σ = 0.5 °C; fixed seed 42, bias from the configuration):

- Badges: fixed seed, bias, noise levels × controllers.
- **3 charts:** occupied comfort vs sensor noise, heater switching (activations) vs sensor noise, electrical energy vs sensor noise — each with both controllers as grouped bars, tooltips showing bias/seed and the exact values.
- **Detailed table** (both controllers, all levels): energy (kWh), Δ energy, comfort (%), Δ comfort, activations, Δ activations, ON time (h), Δ ON time, degree-hours below the band, unreachable steps. Δ values are relative to the noise-free run for the same controller.
- Note explaining that comfort is evaluated on the actual indoor temperature, not on the noisy measurement.

**Heater power limitation** (100 %, 75 %, 50 %, 35 % of the configured rated power):

- Badges: **All power limits respected** (or *Power limit exceeded*), nominal power · η, mean outdoor temperature.
- **3 charts + explainer card:** comfort vs power limit, energy vs power limit, and equilibrium temperature vs power limit with dashed reference lines at the lower comfort limit (20 °C) and occupied setpoint (21 °C); an adjacent card *Reading the equilibrium chart* explains `T_eq = T_o,mean + R·(η·P_h,limit + Q_int)` and what happens when it falls below the band.
- **Detailed table** (one row per power level, both controllers side by side): power level (fraction · W electrical · W heat), equilibrium temperature, comfort-lower reachability, occupied-setpoint reachability, thermostat comfort %, smart comfort %, thermostat energy, smart energy, **smart unreachable preheat steps**, maximum observed electrical power, power-limit badge (Respected / Exceeded).
- In the default plant the unreachable-target counts for the occupancy-aware controller are 623 steps at 75 % and 960 steps at 50 % and 35 %, and comfort is 0 % for both controllers from 75 % downward because the equilibrium is below 20 °C. The full per-run detail (discomfort hours, degree-hours, ON time, activations, thermal power) is included in the exported robustness CSV.

**Recovery card and downloads**

The page also reports the saved 72 h power-fault run. The 50 % fault lasts from
30 h to 42 h. Fresh results are thermostat comfort 91.1111 % → 69.5833 % with
4.0 h recovery and smart comfort 82.8472 % → 49.9306 %. The smart controller first reaches
20 °C after 21.6 h and first reaches 20 °C while occupied after 23.0 h.
The smart fault run has 543 unreachable preheat steps. Links open the JSON summary,
CSV series and PNG plot. The controller assumes it knows the reduced power limit.

The smart controller also first reaches at least 20.0 °C at 63.6333 h, or
21.6333 h after restoration. The CSV-verified occupied-comfort recovery value is
**23.0 h after restoration**: the first faulty-run CSV row that is both occupied
and at least 20.0 °C occurs at 65.0 h, so `65.0 - 42.0 = 23.0 h`.

### 2.8 Results & export — Downloadable results and summary

- **Dataset overview card** (what data the exports are built from, scenario label, generation time).
- **7 exports:** Thermostat series, Occupancy-aware series, Current live view, Comparison CSV, Validation CSV, Robustness CSV, Summary (Markdown). Each button shows the file name that will be saved.
- **Preview card:** shows exactly what the Markdown summary will contain right now (conditions, headline table, validation, robustness, notes).
- **Export notes:** files are generated in your browser from the real backend responses currently displayed (UTF-8, CSV with BOM and CRLF); the script `scripts/generate_report_data.py` produces the same files offline into `data/exports/`.

If a single-controller run is in the live view, the "Current live view" export contains that run; the comparison/validation/robustness/summary exports still reflect the last full experiment.

---

## 3. Common workflows

### Workflow A — Reproduce the default result

1. Start the backend and open <http://127.0.0.1:8000/>.
2. Wait for the first full experiment to finish (Overview KPIs appear).
3. Check Overview: 43.73 kWh vs 40.00 kWh, saving 8.54 %, comfort 74.58 % vs 75.00 %, verdict *Energy saved & comfort improved*.

### Workflow B — Run a scenario preset

1. Go to **Configuration**.
2. Click **Constant outdoor 5 °C (24 h)**.
3. The card becomes active; Overview updates to 44.50 vs 40.00 kWh (10.11 % saving) and comfort 99.4 % vs 80.2 % (−19.2 pp); the verdict becomes **Energy saved, comfort degraded — trade-off** (amber).
4. Inspect **Live visualization** and **Comparison** to see the morning temperature dip below the comfort band.
5. Click **Default winter day (24 h)** to return to the reference experiment.

### Workflow C — Test your own parameters

1. In **Configuration**, change a value, e.g. set *Preheat lead time* to `120` or *Heater rated power P* to `1000`.
2. Watch the derived quantities update (equilibrium temperatures, stability, preheat capability).
3. Click **Apply & run full experiment**. All sections refresh with the new configuration; the active scenario card shows *Modified · rerun* until you revert or pick a preset.
4. Use **Revert unsaved edits** to go back to the last applied configuration, or **Load backend defaults** to restore `config/default.json`.

> With 1000 W the equilibrium at mean outdoor 5 °C is 14.5 °C, so expect 0 % comfort and unreachable preheat steps in Robustness — that is the physically correct answer, not an error.

### Workflow D — Change the occupancy schedule

1. In **Configuration → Occupancy schedule**, edit a time field (e.g. `07:00` → `06:30`) or click **+ Add period** / the remove button.
2. Overlaps or empty periods produce a red schedule error and block the run.
3. Click **Apply & run full experiment** — preheat timing, comfort and robustness all use the new schedule.

### Workflow E — Preview the current form with a single controller

1. Pick an existing full-experiment result you want to keep on screen.
2. Edit parameters and choose the controller in the **Live visualization** segmented toggle.
3. Use the live comparison data already stored in the dashboard; no single-run API button is required by the current page.

### Workflow F — Explore the timeline and tooltips

1. Open **Live visualization**.
2. Drag the slider to 12:00 (step 721) or press **Play**.
3. Hover over the temperature charts to read exact indoor/outdoor/target values at any time.
4. Switch the controller toggle and replay the same run.

### Workflow G — Export and report

1. Open **Results & export** and download the files you need (simulation CSVs, comparison, validation, robustness, Markdown summary).
2. For identical files generated offline (and the full results tables), run:

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 scripts\run_validation.py
   .\.venv\Scripts\python.exe -X utf8 scripts\generate_report_data.py
   ```

   Outputs: `data/results/*.json`, `data/exports/*`, `reports/RESULTS_TABLE.md`.

### Workflow H — Use the API directly

Open <http://127.0.0.1:8000/docs> and use **Try it out** on any endpoint, or call the API from PowerShell:

```powershell
# Compare with defaults
$cmp = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/compare -ContentType 'application/json' -Body '{}'
$cmp.energy_comparison
$cmp.summary.verdict

# Single run, saved to a file
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/simulate -ContentType 'application/json' -Body '{"controller":"thermostat"}' | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 sim.json
```

---

## 4. Reading the numbers

| Term | Meaning |
| --- | --- |
| Electrical energy (kWh) | Primary energy metric: electrical input energy of the heater. Delivered thermal energy is η × electrical energy and is shown separately |
| Occupied comfort (%) | Share of **occupied** time in which the **actual** indoor temperature is inside the comfort band (default 20–22 °C). Only occupied steps count; measurement noise and sensor bias do not affect it |
| Comfort change (pp) | Alternative comfort minus baseline comfort in percentage points. More than +0.05 pp = improved, below −0.05 pp = degraded, otherwise unchanged |
| Electrical energy saving (%) | (Baseline energy − alternative energy) / baseline energy × 100. Shows "n/a" if the baseline uses zero energy |
| Discomfort (h) | Occupied hours outside the comfort band |
| Degree-hours below/above (K·h) | Integral of the temperature shortfall/excess outside the band over occupied time — captures how far outside, not just how long |
| Max comfort deviation (K) | Largest occupied excursion outside the band |
| Heater ON time / duty cycle | Time the heater was ON and its share of the simulated duration |
| Heater activations | Number of OFF→ON transitions; rises with sensor noise |
| Unreachable preheat target steps | Steps where the occupancy-aware controller's analytical estimate says the occupied setpoint cannot be reached with the available heater power at the current outdoor temperature |
| Equilibrium temperature (robustness) | Steady-state indoor temperature `T_o,mean + R·(η·P + Q_int)` at the mean outdoor temperature with the heater fully ON. If it is below 20 °C, comfort is physically unreachable on average |

---

## 5. Troubleshooting the UI

| Message / symptom | Cause and fix |
| --- | --- |
| **Backend offline** pill / **Backend not reachable** cards / lost-connection alert | Server not running or wrong port. Start uvicorn on `127.0.0.1:8000` and click **Retry connection** (or wait for the 30 s health check to recover automatically) |
| Field message *"Must be at least 0."* next to *Heater rated power P* | Value outside the allowed range; correct it and submit again. Nothing was sent to the backend |
| *"Fix the highlighted field before running the experiment."* | Local validation found one or more invalid fields (scroll up to the red messages) |
| Schedule error *"Periods must not overlap"* or *"A period must have different start and end times"* | Adjust the occupancy periods; adjacent periods (e.g. 07:00–09:00 and 09:00–11:00) are merged automatically |
| **Single simulation failed…** callout | A single `/api/simulate` request returned an error (e.g. offline or invalid input). The previous live result stays visible; fix the form and retry |
| Scenario card shows **Modified · rerun →** | The form differs from the applied experiment. Use **Apply & run full experiment** or **Revert unsaved edits** |
| Buttons disabled | A request is in progress, the backend is offline, or the action would duplicate the active scenario |
| Validation shows **failed** for your parameters | The checks are real: e.g. zero heater power fails heating checks, or a too-coarse Δt exceeds tolerance. Adjust parameters and rerun |
| Old version still shown after updating files | Hard-refresh the browser (`Ctrl+F5`) |

---

## 6. Keyboard and accessibility tips

- `Tab` / `Shift+Tab` move through navigation, scenario cards, form fields, buttons and charts; `Enter`/`Space` activate buttons.
- The timeline slider supports arrow keys, `Home`/`End`, `Page Up`/`Page Down` when focused.
- Charts expose a descriptive `role="img"` label; exact values are also available in the tables below each chart and in the tooltips.
- The skip link at the top of the page jumps straight to the main content.
- At narrow widths (mobile) the sidebar turns into a horizontally scrollable navigation strip and all sections stack in one column.
