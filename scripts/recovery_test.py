import csv
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import apply_overrides, load_default_config
from app.simulation.engine import run_simulation

START_H, END_H, TOTAL_H, FACTOR = 30, 42, 72, 0.5


def _write_csv(path: Path, runs: dict[str, dict[str, object]]) -> None:
    fieldnames = [
        "controller",
        "phase",
        "time_seconds",
        "time_hours",
        "indoor_temperature_c",
        "measured_temperature_c",
        "outdoor_temperature_c",
        "target_temperature_c",
        "heater_on",
        "heater_electrical_power_w",
        "heater_thermal_power_w",
        "occupied",
        "controller_mode",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for controller_id, phases in runs.items():
            for phase, result in phases.items():
                series = result.series
                for index, time_h in enumerate(series["time_hours"]):
                    if START_H <= time_h < END_H:
                        row_phase = "fault"
                    else:
                        row_phase = "healthy"
                    writer.writerow(
                        {
                            "controller": controller_id,
                            "phase": row_phase if phase == "faulty" else "healthy",
                            "time_seconds": series["time_seconds"][index],
                            "time_hours": time_h,
                            "indoor_temperature_c": series["indoor_temperature_c"][index],
                            "measured_temperature_c": series["measured_temperature_c"][index],
                            "outdoor_temperature_c": series["outdoor_temperature_c"][index],
                            "target_temperature_c": series["target_temperature_c"][index],
                            "heater_on": series["heater_on"][index],
                            "heater_electrical_power_w": series["heater_electrical_power_w"][index],
                            "heater_thermal_power_w": series["heater_thermal_power_w"][index],
                            "occupied": series["occupied"][index],
                            "controller_mode": series["controller_mode"][index],
                        }
                    )


def main() -> int:
    cfg = apply_overrides(
        load_default_config(),
        {"simulation": {"duration_hours": TOTAL_H}},
    )
    nominal_power = cfg.physical.heater_power_w
    nominal = run_simulation(cfg, "thermostat")
    runs: dict[str, dict[str, object]] = {}
    summary = {
        "fault_start_h": START_H,
        "fault_end_h": END_H,
        "duration_h": TOTAL_H,
        "power_fraction_during_fault": FACTOR,
        "nominal_heater_power_w": nominal_power,
        "fault_heater_power_w": nominal_power * FACTOR,
        "controllers": {},
    }

    for controller_id in ("thermostat", "occupancy_aware"):
        healthy = run_simulation(cfg, controller_id)
        faulty = run_simulation(
            cfg,
            controller_id,
            heater_power_limit_w=lambda time_s, nominal_power=nominal_power: (
                nominal_power * FACTOR
                if START_H * 3600 <= time_s < END_H * 3600
                else nominal_power
            ),
        )
        runs[controller_id] = {"healthy": healthy, "faulty": faulty}

        low = cfg.comfort.lower_c
        faulty_series = faulty.series
        first_lower_steps = [
            index
            for index, time_h in enumerate(faulty_series["time_hours"])
            if time_h >= END_H
            and faulty_series["indoor_temperature_c"][index] >= low
        ]
        recovery_steps = [
            index
            for index, time_h in enumerate(faulty_series["time_hours"])
            if time_h >= END_H
            and faulty_series["occupied"][index]
            and faulty_series["indoor_temperature_c"][index] >= low
        ]
        first_lower_h = (
            faulty_series["time_hours"][first_lower_steps[0]] - END_H
            if first_lower_steps
            else None
        )
        recovery_h = (
            faulty_series["time_hours"][recovery_steps[0]] - END_H
            if recovery_steps
            else None
        )
        summary["controllers"][controller_id] = {
            "healthy": healthy.metrics,
            "faulty": faulty.metrics,
            "first_reaches_lower_limit_h_after_restore": first_lower_h,
            "recovery_time_h_after_restore": recovery_h,
        }

    reports_dir = ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    data_dir = ROOT / "data" / "results"
    data_dir.mkdir(parents=True, exist_ok=True)

    csv_path = data_dir / "recovery_test.csv"
    _write_csv(csv_path, runs)
    json_path = data_dir / "recovery_test.json"
    json_path.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    for ax, controller_id in zip(axes, ("thermostat", "occupancy_aware")):
        healthy = runs[controller_id]["healthy"]
        faulty = runs[controller_id]["faulty"]
        low = cfg.comfort.lower_c
        ax.plot(
            healthy.series["time_hours"],
            healthy.series["indoor_temperature_c"],
            label="healthy",
        )
        ax.plot(
            faulty.series["time_hours"],
            faulty.series["indoor_temperature_c"],
            label="fault",
        )
        ax.axvspan(START_H, END_H, alpha=0.15, color="red")
        ax.axhline(low, linestyle="--", color="gray", label=f"comfort lower {low:.0f} C")
        ax.set_title(controller_id)
        ax.set_ylabel("Temperature (C)")
        ax.legend()
    axes[-1].set_xlabel("Time (h)")
    plt.tight_layout()
    plot_path = reports_dir / "recovery_test.png"
    plt.savefig(plot_path, dpi=150)

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"CSV: {csv_path}")
    print(f"JSON: {json_path}")
    print(f"Plot: {plot_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
