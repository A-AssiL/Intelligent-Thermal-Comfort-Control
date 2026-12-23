# Requirements checklist

| Requirement | Status | Evidence |
| --- | --- | --- |
| One thermal zone model with outdoor exchange | Complete | `backend/app/models/thermal_room.py`, `backend/app/models/environment.py` |
| Heater and sensor | Complete | `backend/app/models/heater.py`, `backend/app/models/sensor.py` |
| Thermostat with hysteresis | Complete | `backend/app/controllers/thermostat.py` |
| Occupancy-aware controller | Complete | `backend/app/controllers/occupancy_aware.py` |
| Heating operating range and minimum switching interval | Complete | Heater power limits and validated shared `controllers.minimum_switch_interval_s = 300 s` default |
| Closed loop | Complete | `backend/app/simulation/engine.py` |
| Temperature, setpoint, heater, energy and occupancy logs | Complete | `SERIES_KEYS` and per-step CSV exports |
| Measured temperature separate from setpoint | Complete | `measured_temperature_c` and `target_temperature_c` are separate series |
| Adjustable parameters and saved experiment logs | Complete | Dashboard configuration form, JSON and CSV outputs |
| Model check and numerical consistency | Complete | 7/7 physical checks, analytical comparison and time-step sensitivity |
| Same cold-day comparison | Complete | Identical-condition comparison includes comfort, energy, ON time and switches |
| Sensor noise or power-limit test with response and recovery | Complete | Sensor-noise and power-limit robustness plus 72 h recovery test |
| CSV logs for recovery test | Complete | `data/results/recovery_test.csv` |
| JSON summary for recovery test | Complete | `data/results/recovery_test.json` |
| Real-engine recovery implementation | Complete | `scripts/recovery_test.py` calls `run_simulation()` |
| Recovery displayed in dashboard | Complete | Robustness/recovery card and API/download links |
| Matplotlib dependency | Complete | `backend/requirements.txt` |
| README Windows instructions | Complete | Exact manual and `run_project.bat` instructions |
| Concise report | Complete | `reports/REPORT_TEMPLATE.md` |
| Short demo script | Complete | `reports/DEMO_SCRIPT.md` |

## Current missing items

No engineering requirement in the list above is missing.

The project has no physical-hardware experiment; all tests are deterministic simulation
and offline robustness studies. This is a model limitation, not an omitted software
requirement. The 168 h fixed-rule comfort loss is documented as 77.74% smart comfort
versus 95.74% baseline, with roughly 25–26% below-band occupied time on later repeated
days. A future earlier/adaptive preheat policy is explicitly outside the delivered
controller behavior.
