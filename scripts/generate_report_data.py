"""Generate reproducible exports and report data from the real backend.

Usage (from the project root)::

    python scripts/generate_report_data.py

Outputs
-------
``data/exports/``
    simulation_thermostat.csv, simulation_occupancy_aware.csv, comparison_metrics.csv,
    validation_results.csv, robustness_results.csv, scenario_comparison.csv,
    preheat_lead_sensitivity.csv, duration_sensitivity.csv, experiment_summary.md

``data/results/report_data.json``
    One JSON document with every headline number used in the project report.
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
    EXPORTS_DIR,
    PROJECT_ROOT,
    RESULTS_DIR,
    build_comparison_csv,
    build_results_tables_markdown,
    build_robustness_csv,
    build_scenario_csv,
    build_simulation_csv,
    build_summary_markdown,
    build_validation_csv,
    collect_duration_sensitivity,
    collect_preheat_lead_sensitivity,
    collect_scenario_comparisons,
    compact_comparison,
    comparison_rows,
    csv_number,
    num,
    signed,
    to_csv,
    utc_now_iso,
    write_text,
)
from app.config import load_default_config  # noqa: E402
from app.simulation.engine import run_comparison  # noqa: E402
from app.validation.model_validation import run_model_validation  # noqa: E402
from app.validation.robustness import run_robustness_experiments  # noqa: E402


def _write_json(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return path


def build_sensitivity_csv(rows: list[dict[str, Any]]) -> str:
    header = [
        "id", "name", "duration_hours", "preheat_lead_time_minutes",
        "baseline_energy_kwh", "alternative_energy_kwh", "energy_saving_percent",
        "baseline_comfort_percent", "alternative_comfort_percent", "comfort_difference_pp",
        "baseline_heater_on_hours", "alternative_heater_on_hours",
        "baseline_activations", "alternative_activations", "alternative_unreachable_steps", "verdict",
    ]
    out: list[list[Any]] = [header]
    for row in rows:
        out.append([
            row["id"], row["name"], csv_number(row["duration_hours"], 6), csv_number(row["preheat_lead_time_minutes"], 6),
            csv_number(row["baseline_energy_kwh"], 6), csv_number(row["alternative_energy_kwh"], 6),
            csv_number(row["energy_saving_percent"], 6), csv_number(row["baseline_comfort_percent"], 6),
            csv_number(row["alternative_comfort_percent"], 6), csv_number(row["comfort_difference_pp"], 6),
            csv_number(row["baseline_heater_on_hours"], 6), csv_number(row["alternative_heater_on_hours"], 6),
            csv_number(row["baseline_activations"], 6), csv_number(row["alternative_activations"], 6),
            csv_number(row["alternative_unreachable_steps"], 6), row["verdict"],
        ])
    return to_csv(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate CSV/Markdown exports and report_data.json from the backend.")
    parser.add_argument("--exports-dir", default=str(EXPORTS_DIR), help="Directory for CSV/Markdown exports.")
    parser.add_argument("--results-dir", default=str(RESULTS_DIR), help="Directory for report_data.json.")
    parser.add_argument("--skip-sensitivity", action="store_true", help="Skip scenario, lead-time and duration sweeps.")
    args = parser.parse_args(argv)

    exports_dir = Path(args.exports_dir)
    results_dir = Path(args.results_dir)
    if not exports_dir.is_absolute():
        exports_dir = PROJECT_ROOT / exports_dir
    if not results_dir.is_absolute():
        results_dir = PROJECT_ROOT / results_dir
    exports_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    generated_at = utc_now_iso()
    cfg = load_default_config()

    print("Running default experiment ...")
    comparison = run_comparison(cfg)
    validation = run_model_validation(cfg)
    robustness = run_robustness_experiments(cfg)

    written: list[str] = []

    def export(name: str, content: str) -> None:
        # CSV exports carry a UTF-8 BOM so Excel opens the degree signs and
        # Greek letters correctly on Windows; mirrors the browser download.
        write_text(exports_dir / name, ("\ufeff" + content) if name.endswith(".csv") else content)
        written.append(name)

    export("simulation_thermostat.csv", build_simulation_csv(comparison["baseline"]))
    export("simulation_occupancy_aware.csv", build_simulation_csv(comparison["alternative"]))
    export("comparison_metrics.csv", build_comparison_csv(comparison))
    export("validation_results.csv", build_validation_csv(validation))
    export("robustness_results.csv", build_robustness_csv(robustness))

    scenarios: list[dict[str, Any]] = []
    lead_rows: list[dict[str, Any]] = []
    duration_rows: list[dict[str, Any]] = []
    if not args.skip_sensitivity:
        print("Running scenario presets and sensitivity sweeps ...")
        scenarios = collect_scenario_comparisons()
        lead_rows = collect_preheat_lead_sensitivity(cfg)
        duration_rows = collect_duration_sensitivity(cfg)
        export("scenario_comparison.csv", build_scenario_csv(scenarios))
        export("preheat_lead_sensitivity.csv", build_sensitivity_csv(lead_rows))
        export("duration_sensitivity.csv", build_sensitivity_csv(duration_rows))

    summary_md = build_summary_markdown(
        comparison,
        validation,
        robustness,
        scenario_label="Default winter day (24 h)",
        generated_at=generated_at,
    )
    export("experiment_summary.md", summary_md)

    report_data = {
        "generated_at": generated_at,
        "config": cfg.model_dump(mode="json"),
        "comparison": compact_comparison(comparison),
        "comparison_rows": comparison_rows(comparison),
        "validation": validation,
        "robustness": robustness,
        "scenarios": scenarios,
        "preheat_lead_sensitivity": lead_rows,
        "duration_sensitivity": duration_rows,
        "exports": sorted(written),
    }
    _write_json(results_dir / "report_data.json", report_data)

    tables_path = PROJECT_ROOT / "reports" / "RESULTS_TABLE.md"
    tables_path.parent.mkdir(parents=True, exist_ok=True)
    tables_path.write_text(build_results_tables_markdown(report_data), encoding="utf-8", newline="\n")

    print("")
    print("=" * 78)
    print("DEFAULT EXPERIMENT (24 h, daily outdoor profile, lead 360 min)")
    print("=" * 78)
    e = comparison["energy_comparison"]
    cmf = comparison["comfort_comparison"]
    b = comparison["baseline"]["metrics"]
    a = comparison["alternative"]["metrics"]
    print(f"Energy: thermostat {num(e['baseline_energy_kwh'], 3)} kWh, occupancy-aware {num(e['alternative_energy_kwh'], 3)} kWh, "
          f"saving {num(e['energy_saving_percent'], 2)} %")
    print(f"Comfort: thermostat {num(b['occupied_comfort_percent'], 2)} %, occupancy-aware {num(a['occupied_comfort_percent'], 2)} %, "
          f"change {signed(cmf['comfort_difference_percentage_points'], 2)} pp")
    print(f"Verdict: {comparison['summary']['verdict']} — {comparison['summary']['overall_statement']}")
    print("")
    print("Exports written to", exports_dir)
    for name in sorted(written):
        print("  -", name)
    print("Report data written to", results_dir / "report_data.json")
    print("Results tables written to", tables_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
