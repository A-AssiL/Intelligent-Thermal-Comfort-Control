# Live Demo Script — Intelligent Thermal Comfort Control (MP01)

**Format:** live walkthrough of the running dashboard at `http://127.0.0.1:8000/`.
**Project:** Intelligent Thermal Comfort Control  
**Project ID:** MP01 — Smart-Building Control  
**Team Members:** Assil Anoune and Ahmed Aziz
**Duration:** ~7 minutes (can be cut to ~4 minutes by skipping steps 4 and 8).
**Golden rule:** every number you say out loud comes from the screen or from the cheat sheet at the end of this file. If something does not load, switch to the fallback for that step — do not improvise numbers.

---

## 0. Before the demo (do this 5–10 minutes early)

### Start the server

**Option A — one click (recommended):** double-click `run_project.bat` in the project root. A console window opens, creates/uses `.venv`, installs requirements if needed, starts uvicorn on `127.0.0.1:8000`, and opens the browser after ~2 seconds. Keep the console window open.

**Option B — manual (PowerShell, from the project root):**

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

(If `.venv` does not exist yet, run `python -m venv .venv` then `.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt` first.)

### Pre-flight checklist

| Check | How | Expected |
| --- | --- | --- |
| Server is up | open <http://127.0.0.1:8000/api/health> | JSON with `"status":"ok"`, `"version":"1.0.0"` |
| Dashboard loads | open <http://127.0.0.1:8000/> | Sidebar pill: green dot **Backend online · v1.0.0 · 4 scenarios · local FastAPI** |
| Default experiment is loaded | look at Overview | 43.73 / 40.00 kWh, 8.5 %, 74.6 % / 75.0 %, +0.4 pp, green verdict card |
| Clean starting state | **Configuration** → click **Default winter day (24 h)** once if unsure, wait for the run to finish | Active badge on *Default winter day (24 h)*; preheat lead 360 |
| Browser window | 1440 × 1000 or maximised, zoom 100 %, one tab only | Nine dashboard sections, eight sidebar entries |
| Tabs to keep open in background | `/docs` (Swagger), `reports/RESULTS_TABLE.md` (optional) | — |
| Do not disturb | no code edits while the server runs; do not close the console window | — |

**Timing note:** the very first request after server start can take a moment longer while the default comparison, validation and robustness run. Wait for all KPI tiles before starting. After that, scenario runs and single simulations complete quickly (well under a second on this machine); still give the UI a second before clicking again.

### If the demo must survive a failure

Offline fallback kit (all in the repo, real captured outputs):

- `reports/screenshots/01-overview.png` … `10-mobile-overview.png` — the exact screens you would have shown live.
- `reports/RESULTS_TABLE.md` and `data/results/report_data.json` — every number.
- `data/exports/` — the nine exported files (CSVs + `experiment_summary.md`).
- A second terminal already in the project root so you can show `pytest` output and restart the server quickly.

---

## 1. Opening (0:00–0:30)

**Show:** browser on **Overview**, sidebar and status pill visible.

**Say:**
> "This is the running application: a local FastAPI backend serving a vanilla JavaScript dashboard. On load it already ran the default 24-hour experiment — a comparison of a conventional thermostat and an occupancy-aware controller on the same simulated building. Everything on screen comes from the backend; nothing is hard-coded."

**Point at:** pill `Backend online · v1.0.0 · 4 scenarios · local FastAPI`; the nine-page sidebar.

---

## 2. Overview — the headline, including the caveat (0:30–1:15)

**Do:** stay on **Overview**. Point at the 6 KPI tiles and the verdict card in order.

**Say:**
> "Baseline thermostat: 43.73 kilowatt-hours. Occupancy-aware: 40.00 — a saving of 3.73 kilowatt-hours, 8.5 %. Comfort: 74.6 % versus 75.0 %, a small improvement of 0.4 percentage points. The verdict from the backend is 'energy saved and comfort improved'."

**Scroll slightly** to the two overview charts and the verdict notes.

**Say:**
> "But look at the small print in the verdict card: comfort is evaluated on the actual indoor temperature only while occupied, and lower energy alone is never reported as an overall improvement — the verdict has a separate degraded case, which I'll show you in a minute."

**Do not:** say "the smart controller is better in general".

---

## 3. Configuration — scenario switch and the honest counter-example (1:15–2:30)

**Do:** click **Configuration** in the sidebar. Pause 2 seconds on the four scenario cards and the form.

**Say:**
> "Four scenario presets — default winter day, constant outdoor 5 degrees, cold snap, mild day. The form exposes the physical plant, horizon, outdoor profile, sensor noise and bias, comfort band, both controllers' parameters, and the occupancy schedule. The seven tiles below the form show derived quantities live — time constant 50 000 seconds, Euler stability, steps, equilibria, preheat capability."

**Do:** click the **Constant outdoor 5 °C (24 h)** card. Wait for the spinner/run to finish (card shows **Active**).

**Say:**
> "Same controller, same parameters, only the weather is a constant 5 degrees instead of a daily cycle."

**Do:** click **Overview** in the sidebar. Point at the KPI tiles and the amber verdict card.

**Say:**
> "Baseline 44.50 kilowatt-hours, smart 40.00 — saving 10.1 %. But comfort drops from 99.4 % to 80.2 %: minus 19 percentage points. The verdict is amber: 'Energy saved, comfort degraded — trade-off'. Under constant 5 degrees the 360-minute pre-heat only reaches 19.5 degrees by 07:00, so all 95 out-of-band occupied steps are in the early morning. That is the honest counter-example, and it is one click away in the actual product."

**Do:** back to **Configuration** → click **Default winter day (24 h)** to restore the reference experiment (wait for **Active**). Then demonstrate local editing quickly:

1. In **Strategy 2 · Occupancy-aware controller**, change **Preheat lead time** from `360` to `120`. Point at the **Preheat capability** tile updating live: it shows `11.8 h full heat-up` (17 °C → 21 °C at the 5 °C outdoor mean) and now says the lead window `2.0 h` is shorter than the heat-up time (it said `6.0 h` before).
2. Point at the scenario card label: it changed to **Modified · rerun →** and the **Active** badge disappeared.
3. Click **Revert unsaved edits** — lead time returns to 360 and the Active badge comes back. No request was needed for the revert.

**Say (optional if short on time):**
> "Edits are validated locally first; applying runs compare, validate and robustness in parallel and refreshes every section. Reverting restores the last applied configuration."

> **If the scenario click did not register** (e.g. accidental double-click while busy): scenario cards are disabled during a run — wait for the run to finish, then click again.

---

## 4. Live simulation — inside the run (2:30–3:45)

**Do:** click **Live simulation** in the sidebar. Then:

1. Drag the **timeline slider** to roughly the middle (12:00). Read the readout: **12:00** and **Step 721 of 1,440**.
2. Point at the 8 stat tiles: at 12:00 the smart controller is already **Preheating** for the 17:00 occupancy — target 21.0 °C, heater ON (1900 W heat), indoor 17.94 °C (2.06 K below the comfort band), outdoor 7.12 °C, cumulative energy 18.03 kWh. This step is a good moment to note that evening preheat starts at 11:00 under the 360-minute lead.
3. **Hover** over the first chart *Indoor vs outdoor temperature* around 12:42 until the tooltip appears: e.g. `12:42 · Indoor temperature (actual) 18.35 °C · Outdoor temperature 7.47 °C`. (Exact hovered minute and values depend on where the pointer lands.)
4. Point at the second chart *Indoor temperature vs controller target*: the orange step line jumps to 21 °C for the 07:00–09:00 and 17:00–23:00 occupancy blocks; the green band is the 20–22 °C comfort range; the shaded vertical areas are occupied periods.
5. Optionally drag to **17:00** (step 1021): operating mode becomes **Maintaining**, heater ON, indoor ≈ 20.6 °C — the evening gain visible live.
6. Click **Conventional thermostat** in the live toggle: the scene and charts swap instantly to the thermostat run (no request). Click **Occupancy-aware controller** to switch back.
7. Press Play, use 5× or 20× speed, and point at the animated room: room colour changes with indoor temperature, heater glows and pulses while ON, the person appears inside during occupied periods, heat-loss arrows leave the house, the thermometer advances and the chart cursor stays synchronized.

**Say:**
> "The live view is driven by the same series arrays used everywhere else. Switching controllers needs no request because both runs of the comparison are already in memory. The target chart shows exactly what the controller was aiming for at each minute; the tooltip gives exact values."

---

## 5. Comparison — the full table and fair-comparison proof (3:45–4:30)

**Do:** click **Comparison**.

**Say:**
> "Four KPI tiles, the same verdict card, five charts, and a 16-row table: electrical and delivered thermal energy, comfort, discomfort, degree-hours below and above, max deviation, ON time, duty cycle, activations, unreachable preheat steps, and indoor temperature statistics."

**Point at:** the degree-hours and max deviation rows (0.77 → 2.37 K·h; 0.63 → 1.49 K).

**Say:**
> "These two rows are worse for the smart controller even though its comfort percentage is slightly higher. Both controllers miss the whole morning occupancy period: the thermostat reaches 20 degrees only at 09:23, the smart controller gets to 18.5 by 07:00. The smart comfort gain comes from the evening — 20.6 versus 20.0 at 17:00. So the headline is a modest gain with a trade-off, which is why these secondary metrics are on screen."

**Scroll to the bottom** of Comparison: the **Identical-conditions verification card**.

**Say:**
> "Every comparison verifies that both runs had the same initial temperature, weather series, occupancy series, time grid and step durations. The engine builds fresh components for each controller and uses common random numbers for sensor noise."

---

## 6. Validation — the model is checked, not assumed (4:30–5:05)

**Do:** click **Validation**.

**Say:**
> "Status passed: seven of seven physical checks, two of two analytical cases within plus or minus 0.05 kelvin, largest error 0.0024 kelvin. Reference card: time constant 50 000 seconds, equilibria 5 and 24 degrees at 5 degrees outdoor."

**Point at:** the physical checks list (evidence text is generated by the run), then scroll to the analytical comparison table and the time-step sensitivity chart.

**Say:**
> "With the heater on, the analytical final temperature is 22.9342 and Forward Euler gives 22.9353, an error of 0.0011 kelvin. As the timestep shrinks from 60 to 30 to 10 seconds, the error drops roughly by half each time — first-order convergence. Validation takes the plant parameters from the form, so an invalid plant fails honestly."

---

## 7. Robustness — noise and power limits (5:05–5:45)

**Do:** click **Robustness**.

**Point at the four KPI tiles, then the sensor-noise charts.**

**Say:**
> "Four robustness KPIs: all 14 power-limit runs respected the cap; at large sensor noise the smart controller still gets 75 % comfort, unchanged from noise-free; lowest equilibrium is 11.65 degrees at 35 % power; and there are 960 unreachable preheat steps at 35 %."

> "Noise is added only to the measured temperature the controller sees — comfort is still judged on the actual temperature, and both controllers get the same noise draws. Comfort holds up, but switching activity jumps: thermostat from 2 to 11 activations at 0.5 degrees noise, smart from 2 to 8."

**Scroll to the power-limitation section** (equilibrium chart + table).

**Say:**
> "At 75 % heater power, 1500 watts, the equilibrium at 5 degrees outdoor is 19.25 degrees — already below the 20-degree comfort limit. Comfort is 0 % for both controllers from 75 % down. That is physics, not a controller bug. The smart controller detects the 21-degree preheat target is unreachable and flags 623 steps at 75 % and 960 at 50 % and 35 %, instead of pretending it can reach it."

**Add:** point to the recovery card or open `/api/recovery`.

**Say:**
> "The separate 72-hour recovery run reduces heater power to 50% from hour 30 to 42. Thermostat comfort falls from 91.11% to 69.58% and reaches the comfort lower limit 4.0 hours after restoration. Smart comfort falls from 82.85% to 49.93%; it first reaches 20 degrees after 21.6 hours and first reaches that level while occupied after 23.0 hours. The CSV, JSON and PNG are generated by the real simulation engine."

---

## 8. Results & export + API & tests (5:45–6:45)

**Do:** click **Results & export**.

**Say:**
> "The current dataset card shows exactly what the exports were built from: 1440 steps by two controllers, validation passed 7/7 and 2/2, robustness 7 levels and 14 runs, live view from the last comparison."

**Do:** click **Download summary (Markdown)** (or **Download comparison CSV**). The browser downloads the file; the preview card on screen already shows the summary content.

**Say:**
> "Exports are generated in the browser from the real backend responses: per-step simulation CSVs, comparison CSV, validation CSV, robustness CSV and a concise Markdown summary. The same files are also generated offline in `data/exports/` by the report script. UTF-8 with BOM so Excel opens the degree signs properly."

**Do (optional, 20 s):** switch to the pre-opened **Swagger tab** (`http://127.0.0.1:8000/docs`), show the seven endpoints grouped: health/config/scenarios GETs and simulate/compare/validate/robustness POSTs. Optionally point at `/api/health`.

**Say:**
> "The API is documented automatically by FastAPI at `/docs`. Pydantic validates requests; invalid input returns a structured 422 with no traceback."

**Do (optional, if a terminal is visible):** show `146 passed` from a previous pytest run or run:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest
```

**Say:**
> "146 automated tests: thermal model, components, controllers, metrics, simulation, validation and API. Two scripts regenerate all results and exports."

---

## 9. Close (6:45–7:00)

**Say:**
> "To summarise: in a validated single-zone model, occupancy-aware preheating saved 8.5 % electricity with a small comfort gain in the default day — but it loses comfort under constant cold weather, longer horizons, short preheat leads and reduced heater power. At 168 hours it delivers 77.74% smart occupied comfort versus 95.74% baseline, with roughly 25–26% below-band occupied time on later repeated days. The dashboard shows all of that with real data, and every number can be regenerated from the repository. Happy to take questions or dig into any section."

---

## Exact-values cheat sheet (default experiment unless stated)

| Where | What | Value |
| --- | --- | --- |
| Overview / Comparison | Thermostat electrical energy | 43.733 kWh (43.73) |
| Overview / Comparison | Occupancy-aware electrical energy | 40.000 kWh (40.00) |
| Overview / Comparison | Saving | 3.733 kWh, 8.5366 % (shown 8.5 %) |
| Overview / Comparison | Occupied comfort thermostat → smart | 74.583 % → 75.000 % (74.6 → 75.0) |
| Overview / Comparison | Comfort change | +0.4167 pp (shown +0.4 pp) |
| Overview / Comparison | Verdict | `energy_saved_comfort_improved`, green |
| Comparison table | Degree-hours below band | 0.77 → 2.37 K·h |
| Comparison table | Max occupied deviation | 0.63 → 1.49 K |
| Comparison table | Heater ON time | 21.87 → 20.00 h |
| Comparison table | Activations | 2 → 2 |
| Comparison table | Unreachable preheat steps | 0 → 1 |
| Overview after `constant_outdoor_5c` | Energy / comfort / verdict | 44.500 → 40.000 kWh (10.11 %); 99.38 % → 80.21 % (−19.17 pp); amber `energy_saved_comfort_degraded` |
| Live at 12:00 | Readout and stat tiles (smart) | `12:00`, `Step 721 of 1,440`; mode Preheating, target 21.0 °C, heater ON (2000 W electrical → 1900 W heat), indoor 17.94 °C, outdoor 7.12 °C, cumulative 18.03 kWh |
| Live at 17:00 | Smart (slider index 1020 → `Step 1021 of 1,440`) | mode Maintaining, indoor 20.61 °C, heater ON, cumulative 28.03 kWh |
| Live, smart run around 12:42 | Tooltip example from audit | `12:42 · Indoor temperature (actual) 18.35 °C · Outdoor temperature 7.47 °C` (depends on pointer position) |
| Validation | KPIs | Passed; 7 / 7; 2 / 2; largest error 0.0024 K |
| Validation | Analytical finals | ON: 22.9342 vs 22.9353 (err 0.001105 K); OFF: 7.3093 vs 7.3069 (err 0.002395 K) |
| Validation | Time-step errors ON / OFF | 60 s: 0.001105 / 0.002395 K; 30 s: 0.000553 / 0.001197 K; 10 s: 0.000184 / 0.000399 K |
| Robustness KPIs | Limits respected / noise comfort / eq. 35 % / unreachable 35 % | Yes / 75.0 % (+0.00 pp smart, +0.42 pp thermostat) / 11.65 °C / 960 |
| Robustness noise | Activations thermostat / smart | 2 → 3 → 11 / 2 → 3 → 8 |
| Robustness noise | Smart comfort all levels | 75.00 % |
| Robustness power | Comfort at 75 / 50 / 35 % | 0 % for both controllers; equilibrium 19.25 / 14.50 / 11.65 °C |
| Robustness power | Unreachable preheat steps smart | 1 (100 %) / 623 (75 %) / 960 (50 %) / 960 (35 %) |
| Robustness power | Energy at 35 % | thermostat 16.8 kWh, smart 16.1 kWh (both 0 % comfort) |
| Results & export | Dataset card | 1440 steps × 2 controllers; PASSED 7/7, 2/2; 7 levels · 14 runs; 7 export buttons |
| Tests | Result | `146 passed, 1 warning` |
| Tests | Per-file breakdown | 24 thermal model · 18 components · 24 controllers · 11 metrics · 15 simulation · 13 validation · 41 API |

---

## Contingencies

| Problem | What to do |
| --- | --- |
| Page shows pill **Backend offline** and "Backend not reachable" cards | Server is not running or wrong port. Start uvicorn / `run_project.bat` in a terminal, then click **Retry connection** in any offline card (or reload). No need to reopen the browser. |
| Port 8000 already in use | Another instance is running — just use it, or stop it and restart. Check <http://127.0.0.1:8000/api/health> first. |
| Backend dies mid-demo | The UI shows the global alert and disables run buttons; **existing results stay visible**. Restart the server; the 30 s health poll or **Retry connection** recovers. Do not reload while the server is down unless you intend to show the offline state. |
| Scenario click seems ignored | A run is in progress (cards disabled, spinners). Wait 1–2 s and click again. |
| A run is slow / spinner longer than ~3 s | First run after server start includes warm-up; wait. If it persists, check the uvicorn console for errors. |
| Tooltip does not appear on hover | Move the pointer into the middle of the chart's plot area (not the bottom edge). If still absent, skip the tooltip and describe the legend and axes. |
| Download does not start | Check browser download settings/pop-up blocking; the preview pane already shows the summary, and `data/exports/` contains the same nine files. |
| Projector resolution lower than 1440 wide | Browser zoom to 80–90 % or use F11; layout is responsive down to 420 px, so nothing should overflow. Many demo sections are also in `reports/screenshots/`. |
| Total failure of the live environment | Switch to the screenshots 01–10 and `reports/RESULTS_TABLE.md`; walk the same script on static images. |

---

## Reset for a second run

1. Open **Configuration** and click **Default winter day (24 h)** (wait for the **Active** badge and fresh KPIs).
2. If you edited fields without applying, click **Revert unsaved edits** first (the preset click reloads the configuration anyway).
3. Reload the page if you want a completely clean state — it re-runs the default experiment on boot with three GET + three POST requests and no duplicates.

**Estimated reset time:** 2–4 seconds.
