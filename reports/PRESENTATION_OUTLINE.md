# Presentation Outline — Intelligent Thermal Comfort Control (MP01)

**Target format:** 12-minute talk + 3-minute Q&A (14 slides + backup slides).
**Project:** Intelligent Thermal Comfort Control
**Project ID:** MP01 — Smart-Building Control
**Team Members:** Assil Anoune and Ahmed Aziz
**Audience assumption:** engineering lecturer(s) and classmates who have not seen the code.
**Core message (say it twice, at the start and the end):** *An occupancy-aware heating controller saved 8.5 % electricity and slightly improved comfort in the tested 24 h winter day — but the same fixed-lead rule loses comfort under constant cold weather, longer horizons, shorter pre-heat leads and reduced heater power, and the project reports all of it.*

**One-line honesty rule for the whole talk:** never show "8.5 % saving" without showing the comfort number next to it, and never present the default scenario as proof of general superiority.

Screenshots referenced below are in `reports/screenshots/` (see `reports/SCREENSHOTS.md`); numbers are in `reports/RESULTS_TABLE.md` and `data/results/report_data.json`.

---

## Timing overview

| # | Slide | Time | Cumulative | Visual |
| ---: | --- | ---: | ---: | --- |
| 1 | Title | 0:30 | 0:30 | `10-mobile-overview.png` or title-only slide |
| 2 | The problem & the engineering question | 0:45 | 1:15 | Bullet slide |
| 3 | What was built (architecture) | 1:00 | 2:15 | Diagram (text or redrawn from `docs/PROJECT_DOCUMENTATION.md` §2) + `02-configuration.png` |
| 4 | Thermal model & why we can trust it | 1:15 | 3:30 | Equations + `06-validation.png` |
| 5 | Two controllers, one interface | 1:15 | 4:45 | `03-controls.png` |
| 6 | How the comparison stays fair and honest | 0:45 | 5:30 | Bullet slide (identical conditions, metrics, verdicts) |
| 7 | Headline result (default 24 h winter day) | 1:30 | 7:00 | `01-overview.png` + `05-comparison.png` |
| 8 | Inside the result: the trade-off | 1:00 | 8:00 | `04-live.png` + `09-chart-tooltip.png` or a redrawn evening/morning zoom |
| 9 | The honest counter-example | 1:00 | 9:00 | `constant_outdoor_5c` numbers, amber verdict crop from dashboard |
| 10 | Sensitivity & robustness | 1:30 | 10:30 | `07-robustness.png` + lead-time and horizon tables |
| 11 | Validation, tests & the delivered software | 0:45 | 11:15 | `06-validation.png` (or `08-results.png`) + test counts |
| 12 | Limitations & what would make it deployable | 0:30 | 11:45 | Bullet slide |
| 13 | Conclusion & takeaways | 0:15 | 12:00 | Three bullets |
| B1–B4 | Backup slides | — | — | Scenario table, robustness table, API reference, lead/horizon tables |

If you must cut to **8 minutes**: drop slides 3 and 8, shorten 10 to the lead-time + power-limit rows, keep 7 and 9 intact.

---

## Slide-by-slide script

### Slide 1 — Title (0:30)

- **On the slide:** project title, MP01, team members Assil Anoune and Ahmed Aziz, module name, academic year 2026–2027, submission date 23 December 2026; a small screenshot is optional.
- **Say:** "We built a complete test bench for occupancy-aware heating control: a validated single-zone thermal model, two controllers compared under identical conditions, robustness studies, and a local web dashboard that shows the real results. The short version: the smart controller saved 8.5 % electricity with a small comfort gain in the default day — and we can show you four situations where it does not."
- **Do not:** open with "the smart controller is better". Open with the qualified claim.

### Slide 2 — The problem and the engineering question (0:45)

- **On the slide:**
  - Conventional thermostat: fixed 21 °C setpoint, 20/22 °C hysteresis, blind to occupancy.
  - Occupancy-aware idea: 21 °C occupied, 17 °C setback, pre-heat before people return.
  - Question: *how much electrical energy does it save, what happens to occupied comfort, and when does the answer change?*
- **Say:** "The risk with occupancy-aware heating is that it looks great on one mild day. So the project was designed from the start around fairness and failure cases: identical conditions, comfort measured on the real temperature, and explicit verdicts when energy saving comes at the cost of comfort."
- **Transition:** "First, what was actually built."

### Slide 3 — What was built (1:00)

- **On the slide:** a simple layered diagram: `Browser (vanilla JS + SVG, 9 pages, live SVG scene)` → `FastAPI on 127.0.0.1:8000` → `Simulation engine: room · sensor · heater · outdoor/occupancy · controllers · metrics · validation/robustness`. Add `02-configuration.png` as a small inset.
- **Say:** "The backend is Python with FastAPI and Pydantic. The plant, sensor, heater, weather, occupancy and controllers are separate modules — controllers only ever receive the measured temperature and only return a binary heater command. The dashboard is pure HTML, CSS and JavaScript with hand-built SVG charts, no frameworks and no external CDNs, and it runs entirely from the same local server. The whole result set is reproducible with scripts and 146 automated tests."
- **If asked about no-framework choice:** "The project brief required vanilla JS and SVG; it also removes build tooling and any CDN dependency, and the audit confirmed zero console errors and zero duplicate requests."

### Slide 4 — Thermal model and validation (1:15)

- **On the slide:**
  - `C·dTᵢ/dt = (Tₒ − Tᵢ)/R + η·P_h·u + Q_int`, Forward Euler, Δt = 60 s.
  - `T_eq = Tₒ + R(η·P_h·u + Q_int)`, `Tᵢ(t) = T_eq + (Tᵢ(0) − T_eq)·e^(−t/τ)`, τ = R·C = 50 000 s ≈ 13.89 h.
  - Reference: ON ≈ 22.93 °C / OFF ≈ 7.31 °C after 24 h at 5 °C; equilibria 24 / 5 °C.
  - Validation: **7/7** physical checks, **2/2** analytical cases within ±0.05 K (errors 0.0011 K and 0.0024 K), errors shrink 0.0011 → 0.00055 → 0.00018 K as Δt goes 60 → 30 → 10 s.
- **Visual:** `reports/screenshots/06-validation.png`.
- **Say:** "The simulation advances the room with Forward Euler. The analytical solution is implemented separately and used only to check it — never inside the simulation loop. The open-loop check at constant 5 °C agrees to a few thousandths of a kelvin, and the error falls monotonically as the timestep shrinks, which is what a first-order integrator should do. Validation runs live from the submitted parameters, so if I send an invalid plant — say zero heater power — it reports failure instead of hiding it; there is a test for that."
- **Likely question — why not use the analytical solution directly?** "Because the closed loop switches the heater on and off, so there is no single closed-form trajectory; the analytical solution is the reference for verification and for the controller's pre-heat estimate."

### Slide 5 — Two controllers, one interface (1:15)

- **On the slide:** two columns.
  - **Strategy 1 — Conventional thermostat:** target 21 °C, ON ≤ 20 °C, OFF ≥ 22 °C, memory inside the band, ignores occupancy.
  - **Strategy 2 — Occupancy-aware:** occupied 21 °C (ON ≤ 20, OFF ≥ 22), setback 17 °C (ON ≤ 16.5, OFF ≥ 17.5); within the pre-heat lead time it computes the analytical full-power heat-up time to the occupied threshold, latches pre-heating if it fits, flags `target_reachable = False` if it does not; modes `heating / maintaining / setback / preheating / idle`.
- **Visual:** `reports/screenshots/03-controls.png`.
- **Say:** "Both implement the same interface: they receive only the measured temperature plus the clock and occupancy, and return a heater command, a target, a mode and a reason. The thermostat deliberately ignores occupancy. The smart controller's only intelligence is the pre-heat decision; it is rule-based, not a black box, and every decision is explainable."
- **Be precise:** "The pre-heat time uses the analytical model with the current outdoor temperature, assuming weather stays constant — remember that assumption, it is the cause of the counter-example later."

### Slide 6 — Fair and honest comparison (0:45)

- **On the slide:**
  - Same initial state, weather series, occupancy series, timestep and sensor settings; engine verifies five identical-condition checks on every comparison.
  - Electrical energy is the primary metric; thermal energy shown separately.
  - Occupied comfort is evaluated on the **actual** temperature, only when occupied, band 20–22 °C.
  - Verdict must say when saving accompanies worse comfort (`energy_saved_comfort_degraded`); zero baseline handled as `null`.
- **Say:** "Two details matter. First, the sensor is part of the loop: controllers see `T_actual + bias + noise`, and comfort is judged on the true temperature, not what the controller believes. Second, energy saving alone is never an overall improvement — the backend has a four-way verdict and the wording for the degraded case is explicit. Both are covered by tests."
- **Optional line:** "Even the comfort percentage has a known blind spot — it counts a near miss the same as a deep miss — so I also report degree-hours and maximum deviation."

### Slide 7 — Headline result, default 24 h winter day (1:30)

- **On the slide:** the compact table and one sentence of conditions.

  | Metric | Thermostat | Occupancy-aware | Change |
  | --- | ---: | ---: | ---: |
  | Electrical energy (kWh) | 43.733 | 40.000 | −3.733 (−8.54 %) |
  | Occupied comfort (%) | 74.58 | 75.00 | +0.42 pp |
  | Discomfort (h) | 2.03 | 2.00 | −0.03 |
  | Degree-hours below band (K·h) | 0.772 | 2.369 | +1.597 |
  | Max deviation (K) | 0.632 | 1.489 | +0.857 |
  | Heater ON (h) | 21.87 | 20.00 | −1.87 |
  | Activations | 2 | 2 | 0 |

  Conditions line: daily cosine 5 ± 3 °C (peak 15:00), 24 h, Δt = 60 s, occupancy 07:00–09:00 & 17:00–23:00 (8 h), preheat lead 360 min, ideal sensor, identical conditions verified.
- **Visual:** `reports/screenshots/01-overview.png` and `reports/screenshots/05-comparison.png`.
- **Say:** "The headline is 8.5 % less electricity, about 3.7 kilowatt-hours, with comfort rising from 74.6 to 75.0 % — both inside the 20–22 degree band for about three quarters of occupied time. The saving comes from holding the room at 17 degrees instead of 18–20 while unoccupied: heater ON time drops by nearly two hours."
- **Pause, then the twist:** "But look at the last two rows: degree-hours below the band and maximum deviation are *worse* for the smart controller. Why? Both controllers miss the entire morning occupancy period because the room is still cold at 07:00. The thermostat's miss is shallow — it is at 19.37 at 07:00 and only crosses 20 degrees at 09:23, after the morning occupancy has ended. The smart controller's miss is deeper — 18.51 at 07:00 — because its pre-heat estimate assumes the milder daily mean, not the cold early-morning air. Its entire comfort gain comes from the evening: 20.62 versus 20.02 at 17:00, and the thermostat briefly dips below 20 twice at 17:02–17:03. So the +0.42 points is a modest, distributional gain, not a uniform improvement."
- **If low on time:** say the headline numbers, the morning explanation in one sentence, and move to Slide 9.

### Slide 8 — Inside the result: live explorer (1:00, optional if demo is separate)

- **On the slide:** `04-live.png` and `09-chart-tooltip.png`. Mention: 8 stat tiles, 4 live charts, timeline slider, controller toggle, hover tooltips.
- **Say:** "The dashboard lets you step through the same run: at 12:00 the smart controller is already **preheating** for the 17:00 occupancy — 17.9 °C indoors, target stepped to 21 °C, heater ON, 18.0 kWh consumed so far; the target line shows the 21-degree occupancy blocks; the tooltip gives exact values at any minute. Everything on screen is computed by the backend from the last experiment — there are no hard-coded results in the front-end."
- **If doing a live demo after the talk:** do not duplicate this here; say "I'll show this live in a moment."

### Slide 9 — The honest counter-example: constant outdoor 5 °C (1:00)

- **On the slide:**
  - Scenario `constant_outdoor_5c`: thermostat 44.50 kWh, 99.38 % comfort → smart 40.00 kWh, 80.21 % comfort. Saving **10.11 %**, comfort **−19.17 pp** → verdict **`energy_saved_comfort_degraded`**.
  - Why: pre-heat starts at 01:00 but the room only reaches 19.52 °C at 07:00; 95 out-of-band steps, all 07:00–08:34; band reached at 08:35; evening is fine (20.17 at 17:00, 21.51 at 23:00).
- **Visual:** a screenshot crop of the amber verdict card after switching scenario (or the table from `reports/RESULTS_TABLE.md` §2).
- **Say:** "This is the same controller, same parameters, only the weather is constant 5 degrees instead of a daily cycle. It saves a little more energy, 10.1 %, but comfort drops from 99.4 % to 80.2 %. Under constant 5 degrees, the setback room is cold and heating is slower; the 360-minute lead, sized with the mean outdoor temperature, only gets the room to 19.5 by 07:00. If I were selling this controller I would hide this scenario. It is on the Overview as one click, the verdict is amber, and it says energy saved, comfort degraded, trade-off."
- **Key point to land:** "So the default 360-minute lead is tuned to the default 24 h scenario. That is a parameter-sensitivity finding, not a universal controller."

### Slide 10 — Sensitivity and robustness (1:30)

- **On the slide:** four compact blocks.
  1. **Lead time (60–720 min):** 60 → 23.9 % saving but 2.7 % comfort (−71.9 pp); 120 → −52.7 pp; 240 → −7.5 pp; **360 → +0.42 pp (the only improving lead)**; 480/600/720 identical plateau at 7.62 % saving, −0.42 pp.
  2. **Horizon:** 48 h saving 9.0 %, comfort equal (87.08 both); 72 h −8.26 pp; 168 h −18.01 pp. "The ≈9 % saving is stable, the comfort gain is not."
  3. **Sensor noise (seed 42):** comfort unaffected at σ = 0.2 / 0.5 °C, switching rises 2 → 3 → 11 (thermostat) and 2 → 3 → 8 (smart).
  4. **Power limit (100/75/50/35 %):** all limits respected; equilibrium 24.0 / 19.25 / 14.50 / 11.65 °C; from 75 % down comfort is 0 % for both — physical, not a bug; smart flags 623 / 960 / 960 unreachable pre-heat steps.
- **Visual:** `reports/screenshots/07-robustness.png`.
- **Say:** "Four stress tests. Lead time: 360 is the only tested lead that improves comfort; longer is not better either because at 480 minutes the 07:00 occupancy is already inside the pre-heat window at midnight, so pre-heating latches at t = 0 and the runs become identical. Horizon: the roughly 9 % saving persists across days but the comfort benefit reverses from 72 hours. Noise: comfort is robust, but switching activity jumps — a practical concern for a real relay or heat pump. Power: below 75 % the heater cannot physically reach the comfort band at 5 degrees mean outdoor; the controller correctly recognises the target as unreachable and reports it rather than pretending."
- **If asked "why 360 as default if it's tuned?":** "Because it is the best value in this 24 h scenario and it is documented as scenario-dependent; the project's point is to expose that tuning, not to hide it."

### Slide 11 — Validation, tests and delivered software (0:45)

- **On the slide:** 146 tests passed; 7/7 physical; 2/2 analytical; live server checks (all endpoints 200, 422 without tracebacks, CORS local-only, Swagger at `/docs`); dashboard audit (nine sections, real-series live scene, exports, no duplicate boot runs, browser console 0 errors in the tested run, mobile layout).
- **Visual:** `06-validation.png` or `08-results.png`.
- **Say:** "Everything in the talk is backed by automated tests and reproducible scripts: two commands regenerate all JSON results, nine export files and the results tables. The dashboard exports the same data from the browser, including UTF-8 CSVs and a Markdown summary. Failure paths are tested too: zero heater power fails validation, a coarse timestep fails the analytical tolerance, zero baseline gives no saving percentage, and invalid requests never leak a traceback."

### Slide 12 — Limitations and what would make it deployable (0:30)

- **On the slide:**
  - Fixed pre-heat lead assumes constant weather → use a forecast or online heat-up estimate.
  - Rule set tuned to one day → adaptive lead, re-check during pre-heat, learned building time constant.
  - Ideal heater: no cycling losses or valve/heat-pump dynamics; controllers enforce the shared 300 s minimum switching interval.
  - Comfort band is a proxy (no humidity, clothing, radiant temperature, air movement).
  - Comfort % ignores severity → always read with degree-hours and max deviation.
  - Validation is open-loop at 5 °C; no physical test rig.
- **Say:** "The main engineering gap is not the simulation — it is that the pre-heat lead is open-loop and tuned. A deployable version would estimate the heat-up time online from observed temperatures and re-evaluate it during pre-heating. The model already applies the shared 300-second minimum switching interval, and comfort is represented as a temperature band."

### Slide 13 — Conclusion (0:15)

- **On the slide:** three bullets:
  1. Validated single-zone model + two controllers + honest comparison: **8.54 % saving, +0.42 pp comfort** in the default 24 h day.
  2. The advantage is conditional: −19.17 pp comfort at constant 5 °C; worse comfort at 72–168 h, short leads, and power ≤ 75 %.
  3. Reproducible by design: 146 tests, report scripts and exports — every number in this talk can be regenerated.
- **Say:** "Energy-aware pre-heating is promising, but a fixed-lead rule is not a general solution. The test bench makes that easy to see and hard to hide." Then invite questions / hand over to the demo.

---

## Backup slides (keep hidden, use in Q&A)

**B1 — All four scenario presets**

| Scenario | Outdoor | Thermostat kWh | Smart kWh | Saving % | Thermostat comfort % | Smart comfort % | Δ comfort pp | Verdict |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Default winter day | 5 ± 3 °C cosine | 43.733 | 40.000 | 8.54 | 74.58 | 75.00 | +0.42 | improved |
| Constant 5 °C | constant 5 °C | 44.500 | 40.000 | 10.11 | 99.38 | 80.21 | −19.17 | degraded |
| Cold snap | 0 ± 4 °C cosine | 48.000 | 44.000 | 8.33 | 0.00 | 0.00 | 0.00 | unchanged (both 0 %) |
| Mild day | 9 ± 3 °C cosine | 32.500 | 30.000 | 7.69 | 99.58 | 99.58 | 0.00 | unchanged |

Extra facts: cold snap max occupied temperature 19.70 °C thermostat / 19.38 °C smart, 601 unreachable pre-heat steps; mild day activations 4 → 3.

**B2 — Lead-time and horizon tables:** copy from `reports/RESULTS_TABLE.md` §3–4.

**B3 — Robustness tables:** copy from `reports/RESULTS_TABLE.md` §6–7 (sensor noise and power limitation).

**B4 — API and test breakdown:** endpoints table from `README.md` §6; tests by module from `docs/TESTING_AND_VALIDATION.md` §1.1.

**B5 — Default full 16-row metric table:** from `reports/RESULTS_TABLE.md` §1, for "what about duty cycle / final temperature / standard deviation?" questions.

---

## Q&A preparation

| Likely question | Short answer with evidence |
| --- | --- |
| "Isn't 0.4 percentage points comfort gain negligible?" | "In the default day, yes — effectively neutral, and the backend says the gain comes from one evening period. The headline is the energy saving; comfort is roughly preserved, not dramatically improved, and the deeper morning miss is visible in max deviation 1.49 K vs 0.63 K." |
| "Why is occupied comfort only 75 % for both controllers?" | "Both miss the entire 07:00–09:00 morning period. Thermostat reaches 20.00 °C only at 09:23; smart pre-heats from 01:00 but gets to 18.51 °C at 07:00. The room is a 50 000 s time-constant plant with 2000 W. So 120 of 480 occupied steps are out of band." |
| "Why does the smart controller do better in the evening but worse in the morning?" | "Evening pre-heat starts at 11:00 for 17:00 and reaches 20.62 °C, in band at occupancy start. Morning pre-heat is fighting a colder outdoor temperature near 03:00–05:00 while its estimate uses the daily mean 5 °C, and it starts from a deeper setback." |
| "Why not just use a lower setback or a smarter controller?" | "Those are the natural next steps — adaptive lead / online heat-up estimation, weather forecast. The project deliberately fixes a simple rule so the comparison isolates the occupancy-aware concept and its failure modes; parameter sensitivity is quantified in the lead sweep." |
| "Why does the thermostat save money at lower power limits too?" | "At 75 % power the equilibrium is 19.25 °C, below the 20 °C band, so both controllers are physically capped; energy use then only reflects how hard each controller tries. Comfort is 0 % for both, and the verdict ignores the small energy difference." |
| "What does 'unreachable preheat steps' mean exactly?" | "Count of simulation steps during unoccupied pre-heat windows where the controller's analytical estimate says the occupied setpoint cannot be reached even at full power. Default run: 1 step. 75 % power: 623. 50 % and 35 %: 960. Cold snap: 601. The field is only emitted while the unoccupied estimate applies; `None` while occupied." |
| "How do you know the comparison is fair?" | "The engine rebuilds fresh room, sensor, heater and controller objects for each controller, shares the same weather, occupancy and timestep series, and verifies five identical-condition checks on every `/api/compare` response. Sensor noise uses common random numbers. Tests assert `all_identical` is true and that runs are deterministic for a fixed seed." |
| "How do you know the model is right?" | "Independent analytical solution vs Euler at 5 °C: errors 0.0011 K (ON) and 0.0024 K (OFF) vs tolerance 0.05 K, and errors shrink 60 → 30 → 10 s. Plus 7 physical sanity checks run live against the real classes, and tests that deliberately invalid plants fail validation." |
| "What about the 30 s warm-up noise / sensor bias?" | "Bias is supported in the configuration and sensor model; the robustness study fixes bias at 0 and tests σ = 0.2 and 0.5 °C. Bias would shift the controller's threshold permanently, which is qualitatively different from noise averaging out." |
| "What if the duration isn't a multiple of the time step?" | "The engine adds a final partial step with the remaining seconds; energies and time-weighted metrics use the actual step duration. There is a dedicated test." |
| "Why FastAPI and not Flask/Django?" | "Pydantic request/response validation out of the box, automatic OpenAPI/Swagger at `/docs`, and structured error handling; it is lightweight and local-only. The front-end is framework-free by design." |
| "Is there a git history / how do I run it?" | "No repository was initialized in this workspace. Run `run_project.bat` or the three PowerShell commands in the README; tests via `.venv\\Scripts\\python.exe -X utf8 -m pytest`." |
| "Why does the exported CSV start with odd characters in Excel?" | "It is a UTF-8 byte-order mark, added on purpose so Excel opens the degree signs and units correctly; the browser export and the offline script both add it." |

---

## Delivery tips

1. **Lead with the qualified claim.** "Saved 8.5 % with a small comfort gain, but not universally" is more credible than a pure win and pre-empts the counter-example question.
2. **Say the conditions before the numbers** on Slides 7 and 9 (24 h, Δt 60 s, daily cosine vs constant 5 °C, 360 min lead).
3. **Show one chart per claim:** overview KPIs (Slide 7), validation bars (Slide 4), robustness bars (Slide 10). Do not read tables row by row.
4. **Rehearse the two numbers you will be asked for:** 43.733 vs 40.000 kWh (8.54 %) and 74.58 % vs 75.00 % comfort (+0.42 pp); and the counter-example 99.38 % → 80.21 % (−19.17 pp).
5. **Have `/docs` and `reports/RESULTS_TABLE.md` open in background tabs** for Q&A and demos.
6. **If time runs out:** skip Slide 8 and compress Slide 10 to "lead 360 is the only improving lead; 72 h and 168 h lose comfort; noise raises switching; below 75 % power comfort is physically 0 %". Never skip Slide 9.
