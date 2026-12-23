"""Run the model validation, robustness and sensitivity experiments.

Usage (from the project root)::

    python scripts/run_validation.py
    python scripts/run_validation.py --out-dir data/results

The script calls the real backend modules (no separate re-implementation) and
writes JSON reports into ``data/results``:

* ``model_validation.json``        physical checks, analytical comparison, time-step sensitivity
* ``robustness.json``              sensor-noise and heater-power limitation experiments
* ``default_comparison.json``      headline comparison of the default configuration
* ``scenario_comparison.json``     both controllers under every scenario preset
* ``preheat_lead_sensitivity.json`` preheat lead time swept from 60 to 720 min
* ``duration_sensitivity.json``    24 h, 48 h, 72 h and 168 h horizons
* ``validation_summary.json``      compact summary of the run
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from report_common import (  # noqa: E402
    PROJECT_ROOT,
    RESULTS_DIR,
    collect_duration_sensitivity,
    collect_preheat_lead_sensitivity,
    collect_scenario_comparisons,
    compact_comparison,
    num,
    signed,
    utc_now_iso,
    write_text,
)
from app.config import load_default_config  # noqa: E402
from app.simulation.engine import run_comparison  # noqa: E402
from app.simulation.scenarios import describe_experiment  # noqa: E402
from app.validation.model_validation import run_model_validation  # noqa: E402
from app.validation.robustness import run_robustness_experiments  # noqa: E402


def _write_json(path: Path, payload: Any) -> Path:
    return write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run validation, robustness and sensitivity experiments.")
    parser.add_argument(
        "--out-dir",
        default=str(RESULTS_DIR),
        help="Directory for JSON results (default: data/results).",
    )
    parser.add_argument("--skip-sensitivity", action="store_true", help="Skip scenario, lead-time and duration sweeps.")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = PROJECT_ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    generated_at = utc_now_iso()
    cfg = load_default_config()

    print("Running model validation (physical checks, analytical comparison, time-step sensitivity) ...")
    validation = run_model_validation(cfg)
    _write_json(out_dir / "model_validation.json", validation)

    print("Running robustness experiments (sensor noise, heater power limitation) ...")
    robustness = run_robustness_experiments(cfg)
    _write_json(out_dir / "robustness.json", robustness)

    print("Running default comparison ...")
    comparison = run_comparison(cfg)
    default_payload = compact_comparison(comparison)
    default_payload["generated_at"] = generated_at
    default_payload["conditions"] = describe_experiment(cfg)
    _write_json(out_dir / "default_comparison.json", default_payload)

    scenarios: list[dict[str, Any]] = []
    lead_rows: list[dict[str, Any]] = []
    duration_rows: list[dict[str, Any]] = []
    if not args.skip_sensitivity:
        print("Running scenario preset comparisons ...")
        scenarios = collect_scenario_comparisons()
        _write_json(out_dir / "scenario_comparison.json", {"generated_at": generated_at, "scenarios": scenarios})
        print("Running preheat lead-time sensitivity (60 ... 720 min) ...")
        lead_rows = collect_preheat_lead_sensitivity(cfg)
        _write_json(out_dir / "preheat_lead_sensitivity.json", {"generated_at": generated_at, "rows": lead_rows})
        print("Running duration sensitivity (24, 48, 72, 168 h) ...")
        duration_rows = collect_duration_sensitivity(cfg)
        _write_json(out_dir / "duration_sensitivity.json", {"generated_at": generated_at, "rows": duration_rows})

    summary = {
        "generated_at": generated_at,
        "validation_status": validation["status"],
        "validation_counts": validation["summary_counts"],
        "analytical_max_abs_error_c": max(
            case["absolute_error_c"] for case in validation["analytical_comparison"]["cases"]
        ),
        "time_step_errors_decrease": validation["time_step_sensitivity"]["errors_decrease_as_step_shrinks"],
        "power_limits_respected": robustness["power_limitation"]["all_power_limits_respected"],
        "default_comparison": {
            "energy_saving_percent": default_payload["energy_comparison"]["energy_saving_percent"],
            "comfort_difference_percentage_points": default_payload["comfort_comparison"]["comfort_difference_percentage_points"],
            "verdict": default_payload["summary"]["verdict"],
        },
        "files": sorted(path.name for path in out_dir.glob("*.json")),
    }
    _write_json(out_dir / "validation_summary.json", summary)

    # ------------------------------------------------------------- console report
    print("")
    print("=" * 78)
    print("MODEL VALIDATION")
    print("=" * 78)
    counts = validation["summary_counts"]
    print(f"Status: {validation['status']}")
    print(f"Physical checks: {counts['physical_checks_passed']}/{counts['physical_checks_total']}")
    analytical = validation["analytical_comparison"]
    print(
        f"Analytical comparison: {counts['analytical_cases_passed']}/{counts['analytical_cases_total']} "
        f"(tolerance ±{analytical['tolerance_c']} K, dt = {analytical['time_step_seconds']} s, "
        f"tau = {analytical['time_constant_s']:.0f} s)"
    )
    for case in analytical["cases"]:
        print(
            f"  {case['case']:>9}: analytical {case['analytical_final_temperature_c']:.4f} °C, "
            f"numerical {case['numerical_final_temperature_c']:.4f} °C, |error| {case['absolute_error_c']:.5f} K, "
            f"within tolerance: {case['within_tolerance']}"
        )
    print("Time-step sensitivity:")
    for entry in validation["time_step_sensitivity"]["steps"]:
        on = entry["cases"]["heater_on"]
        off = entry["cases"]["heater_off"]
        print(
            f"  dt = {entry['time_step_seconds']:>4.0f} s: |err| ON {on['absolute_error_c']:.5f} K, "
            f"OFF {off['absolute_error_c']:.5f} K, stable: {entry['stable']}"
        )
    print(f"Errors decrease as step shrinks: {validation['time_step_sensitivity']['errors_decrease_as_step_shrinks']}")

    print("")
    print("=" * 78)
    print("ROBUSTNESS: SENSOR NOISE (seed {})".format(robustness["sensor_noise"]["seed"]))
    print("=" * 78)
    for level in robustness["sensor_noise"]["levels"]:
        t = level["controllers"]["thermostat"]
        s = level["controllers"]["occupancy_aware"]
        tc = level["change_vs_no_noise"]["thermostat"]
        sc = level["change_vs_no_noise"]["occupancy_aware"]
        print(
            f"{level['label']:<28} thermostat: {t['occupied_comfort_percent']:6.2f} % comfort "
            f"({signed(tc['comfort_delta_percentage_points'], 2)} pp), {t['total_electrical_energy_kwh']:.3f} kWh, "
            f"{t['heater_activation_count']} activations ({signed(tc['switching_delta'], 0)}) | "
            f"smart: {s['occupied_comfort_percent']:6.2f} % comfort ({signed(sc['comfort_delta_percentage_points'], 2)} pp), "
            f"{s['total_electrical_energy_kwh']:.3f} kWh, {s['heater_activation_count']} activations ({signed(sc['switching_delta'], 0)})"
        )

    print("")
    print("=" * 78)
    print("ROBUSTNESS: HEATER POWER LIMITATION")
    print("=" * 78)
    power = robustness["power_limitation"]
    print(f"All power limits respected: {power['all_power_limits_respected']}")
    for level in power["levels"]:
        t = level["controllers"]["thermostat"]
        s = level["controllers"]["occupancy_aware"]
        print(
            f"{level['label']:<28} P = {level['heater_power_w']:6.1f} W, equilibrium {level['equilibrium_temperature_at_mean_outdoor_c']:5.2f} °C, "
            f"lower reachable: {level['comfort_lower_reachable_at_mean_outdoor']}, setpoint reachable: {level['occupied_setpoint_reachable_at_mean_outdoor']} | "
            f"thermostat {t['occupied_comfort_percent']:5.1f} % / {t['total_electrical_energy_kwh']:.2f} kWh | "
            f"smart {s['occupied_comfort_percent']:5.1f} % / {s['total_electrical_energy_kwh']:.2f} kWh | "
            f"unreachable steps {s['unreachable_target_steps']}"
        )

    if scenarios:
        print("")
        print("=" * 78)
        print("SCENARIO PRESETS")
        print("=" * 78)
        for row in scenarios:
            print(
                f"{row['name']:<30} saving {row['energy_saving_percent']:6.2f} %, comfort "
                f"{row['baseline_comfort_percent']:5.1f} % -> {row['alternative_comfort_percent']:5.1f} % "
                f"({signed(row['comfort_difference_pp'], 2)} pp), verdict: {row['verdict']}"
            )
        print("")
        print("PREHEAT LEAD-TIME SENSITIVITY (default scenario)")
        for row in lead_rows:
            print(
                f"  lead {row['preheat_lead_time_minutes']:>5.0f} min: saving {row['energy_saving_percent']:6.2f} %, "
                f"comfort {row['baseline_comfort_percent']:5.1f} % -> {row['alternative_comfort_percent']:5.1f} % "
                f"({signed(row['comfort_difference_pp'], 2)} pp), {row['verdict']}"
            )
        print("")
        print("DURATION SENSITIVITY (default parameters, repeated daily patterns)")
        for row in duration_rows:
            print(
                f"  {row['duration_hours']:>5.0f} h: saving {row['energy_saving_percent']:6.2f} %, "
                f"comfort {row['baseline_comfort_percent']:5.1f} % -> {row['alternative_comfort_percent']:5.1f} % "
                f"({signed(row['comfort_difference_pp'], 2)} pp), {row['verdict']}"
            )

    print("")
    print(f"Default comparison: saving {num(default_payload['energy_comparison']['energy_saving_percent'], 2)} %, "
          f"comfort change {signed(default_payload['comfort_comparison']['comfort_difference_percentage_points'], 2)} pp, "
          f"verdict {default_payload['summary']['verdict']}")
    print(f"JSON results written to: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
