"""API tests using FastAPI's TestClient against the real application."""
from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from app.config import load_default_config
from app.main import create_app
from app.simulation.engine import run_simulation


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.fixture
def default_raw() -> dict:
    return load_default_config().model_dump(mode="json")


def patched(default_raw: dict, section: str, **changes) -> dict:
    raw = copy.deepcopy(default_raw)
    raw[section].update(changes)
    return raw


# ------------------------------------------------------------------- health/config
def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "Intelligent Thermal Comfort Control API"
    assert [controller["id"] for controller in body["controllers"]] == ["thermostat", "occupancy_aware"]
    assert body["scenario_count"] >= 4
    assert body["default_scenario_id"] == "default_24h"


def test_config_endpoint_returns_validated_defaults(client, default_raw):
    response = client.get("/api/config")
    assert response.status_code == 200
    body = response.json()
    assert body == default_raw
    assert body["physical"]["thermal_resistance_k_per_w"] == 0.01
    assert body["physical"]["thermal_capacitance_j_per_k"] == 5_000_000.0
    assert body["simulation"]["outdoor_temperature"]["profile"] == "daily_sine"
    assert body["controllers"]["thermostat"]["setpoint_c"] == 21.0
    assert body["controllers"]["occupancy_aware"]["setback_setpoint_c"] == 17.0


def test_scenarios_endpoint(client, default_raw):
    response = client.get("/api/scenarios")
    assert response.status_code == 200
    scenarios = response.json()["scenarios"]
    ids = [scenario["id"] for scenario in scenarios]
    assert ids[0] == "default_24h"
    assert {"default_24h", "constant_outdoor_5c", "cold_snap", "mild_day"} <= set(ids)
    for scenario in scenarios:
        assert scenario["name"] and scenario["description"]
        assert scenario["config"]["physical"] == default_raw["physical"]
    default = next(scenario for scenario in scenarios if scenario["id"] == "default_24h")
    assert default["config"] == default_raw
    cold = next(scenario for scenario in scenarios if scenario["id"] == "cold_snap")
    assert cold["config"]["simulation"]["outdoor_temperature"]["mean_temperature_c"] == 0.0


# ----------------------------------------------------------------------- simulate
def test_simulate_thermostat_with_default_config(client, default_raw):
    response = client.post("/api/simulate", json={"controller": "thermostat"})
    assert response.status_code == 200
    body = response.json()
    expected = run_simulation(load_default_config(), "thermostat")
    assert body["controller"] == "thermostat"
    assert body["controller_name"] == "Conventional thermostat with hysteresis"
    assert body["steps"] == 1440
    assert body["config"] == default_raw
    assert body["controller_parameters"]["setpoint_c"] == 21.0
    series = body["series"]
    for key in (
        "time_seconds",
        "time_hours",
        "indoor_temperature_c",
        "measured_temperature_c",
        "outdoor_temperature_c",
        "target_temperature_c",
        "occupied",
        "heater_on",
        "heater_electrical_power_w",
        "heater_thermal_power_w",
        "step_energy_kwh",
        "cumulative_energy_kwh",
        "controller_mode",
    ):
        assert len(series[key]) == 1440, key
    assert series["indoor_temperature_c"][0] == 18.0
    metrics = body["metrics"]
    assert metrics["total_electrical_energy_kwh"] == pytest.approx(expected.metrics["total_electrical_energy_kwh"])
    assert metrics["occupied_comfort_percent"] == pytest.approx(expected.metrics["occupied_comfort_percent"])
    assert metrics["heater_activation_count"] == expected.metrics["heater_activation_count"]
    assert metrics["comfort_lower_c"] == 20.0 and metrics["comfort_upper_c"] == 22.0
    assert body["final_indoor_temperature_c"] == pytest.approx(expected.final_indoor_temperature_c)


def test_simulate_occupancy_aware_with_explicit_config(client, default_raw):
    raw = copy.deepcopy(default_raw)
    raw["controllers"]["occupancy_aware"]["preheat_lead_time_minutes"] = 120.0
    raw["simulation"]["sensor"]["noise_std_c"] = 0.2
    response = client.post("/api/simulate", json={"controller": "occupancy_aware", "config": raw})
    assert response.status_code == 200
    body = response.json()
    assert body["controller"] == "occupancy_aware"
    assert body["controller_parameters"]["preheat_lead_time_minutes"] == 120.0
    assert "preheating" in set(body["series"]["controller_mode"])
    # With sensor noise the measured temperature differs from the actual temperature.
    residuals = [
        measured - actual
        for measured, actual in zip(body["series"]["measured_temperature_c"], body["series"]["indoor_temperature_c"])
    ]
    assert any(abs(residual) > 1e-9 for residual in residuals)
    assert body["metrics"]["total_electrical_energy_kwh"] > 0.0


def test_simulate_with_empty_body_uses_defaults(client):
    response = client.post("/api/simulate", json={})
    assert response.status_code == 200
    body = response.json()
    assert body["controller"] == "occupancy_aware"
    assert body["steps"] == 1440


@pytest.mark.parametrize(
    "payload",
    [
        {"controller": "fuzzy"},
        {"controller": "thermostat", "unexpected": 1},
        {"controller": "thermostat", "config": "not-an-object"},
        {"controller": "thermostat", "config": {"physical": {}}},
    ],
)
def test_simulate_rejects_malformed_requests(client, payload):
    response = client.post("/api/simulate", json=payload)
    assert response.status_code == 422
    body = response.json()
    assert isinstance(body["detail"], str) and body["detail"]
    assert isinstance(body["errors"], list) and body["errors"]
    assert "Traceback" not in response.text


@pytest.mark.parametrize(
    ("section", "changes"),
    [
        ("physical", {"thermal_resistance_k_per_w": -0.01}),
        ("physical", {"thermal_resistance_k_per_w": 0.0}),
        ("physical", {"thermal_capacitance_j_per_k": 0.0}),
        ("physical", {"heater_efficiency": 1.2}),
        ("physical", {"heater_efficiency": 0.0}),
        ("physical", {"heater_power_w": -100.0}),
        ("physical", {"internal_heat_gains_w": -50.0}),
        ("physical", {"initial_indoor_temperature_c": 200.0}),
        ("simulation", {"time_step_seconds": 0.0}),
        ("simulation", {"time_step_seconds": 3600.0, "duration_hours": 1.0}),  # dt == duration is allowed -> not an error
        ("simulation", {"duration_hours": -1.0}),
        ("simulation", {"occupancy_schedule": []}),
        ("simulation", {"occupancy_schedule": [{"start": "25:00", "end": "09:00"}]}),
        ("simulation", {"occupancy_schedule": [{"start": "07:00", "end": "09:00"}, {"start": "08:00", "end": "10:00"}]}),
        ("simulation", {"outdoor_temperature": {"profile": "linear"}}),
        ("comfort", {"lower_c": 23.0}),
        ("controllers", {"thermostat": {"setpoint_c": 21.0, "lower_threshold_c": 22.0, "upper_threshold_c": 20.0}}),
        ("controllers", {"occupancy_aware": {"setback_setpoint_c": 25.0}}),
        ("controllers", {"occupancy_aware": {"preheat_lead_time_minutes": -5.0}}),
    ],
)
def test_invalid_configurations_are_rejected(client, default_raw, section, changes):
    if section == "simulation" and changes == {"time_step_seconds": 3600.0, "duration_hours": 1.0}:
        # A single full step is valid and must be accepted.
        response = client.post("/api/simulate", json={"controller": "thermostat", "config": patched(default_raw, section, **changes)})
        assert response.status_code == 200
        assert response.json()["steps"] == 1
        return
    payload = {"controller": "thermostat", "config": patched(default_raw, section, **changes)}
    if section == "controllers" and "thermostat" in changes:
        payload["config"]["controllers"] = {**default_raw["controllers"], **changes}
    if section == "controllers" and "occupancy_aware" in changes:
        payload["config"]["controllers"] = {
            **default_raw["controllers"],
            "occupancy_aware": {**default_raw["controllers"]["occupancy_aware"], **changes["occupancy_aware"]},
        }
    if section == "comfort":
        payload["config"]["comfort"] = {**default_raw["comfort"], **changes}
    if section == "simulation" and "outdoor_temperature" in changes:
        payload["config"]["simulation"]["outdoor_temperature"] = {
            **default_raw["simulation"]["outdoor_temperature"],
            **changes["outdoor_temperature"],
        }
    response = client.post("/api/simulate", json=payload)
    assert response.status_code == 422, response.text
    body = response.json()
    assert body["detail"].startswith("Invalid request")
    assert body["errors"]
    assert "Traceback" not in response.text


def test_unstable_time_step_is_rejected(client, default_raw):
    raw = copy.deepcopy(default_raw)
    raw["physical"]["thermal_capacitance_j_per_k"] = 10_000.0  # R*C = 100 s -> 2*R*C = 200 s
    raw["simulation"]["time_step_seconds"] = 600.0
    response = client.post("/api/simulate", json={"controller": "thermostat", "config": raw})
    assert response.status_code == 422
    assert "numerically unstable" in response.json()["detail"]


# ------------------------------------------------------------------------ compare
def test_compare_endpoint(client, default_raw):
    response = client.post("/api/compare", json={})
    assert response.status_code == 200
    body = response.json()
    assert body["config"] == default_raw
    assert body["identical_conditions"]["all_identical"] is True
    baseline, alternative = body["baseline"], body["alternative"]
    assert baseline["controller"] == "thermostat"
    assert alternative["controller"] == "occupancy_aware"
    assert len(baseline["series"]["indoor_temperature_c"]) == len(alternative["series"]["indoor_temperature_c"]) == 1440
    assert baseline["series"]["outdoor_temperature_c"] == alternative["series"]["outdoor_temperature_c"]
    assert baseline["series"]["occupied"] == alternative["series"]["occupied"]
    energy = body["energy_comparison"]
    assert energy["baseline_energy_kwh"] == pytest.approx(baseline["metrics"]["total_electrical_energy_kwh"])
    assert energy["alternative_energy_kwh"] == pytest.approx(alternative["metrics"]["total_electrical_energy_kwh"])
    assert energy["energy_saving_percent"] == pytest.approx(
        (energy["baseline_energy_kwh"] - energy["alternative_energy_kwh"]) / energy["baseline_energy_kwh"] * 100.0
    )
    comfort = body["comfort_comparison"]
    assert comfort["baseline_occupied_comfort_percent"] == pytest.approx(
        baseline["metrics"]["occupied_comfort_percent"]
    )
    assert comfort["alternative_occupied_comfort_percent"] == pytest.approx(
        alternative["metrics"]["occupied_comfort_percent"]
    )
    assert set(body["other_comparisons"]) >= {"heater_on_hours", "heater_activation_count", "indoor_temperature_std_c"}
    summary = body["summary"]
    assert summary["verdict"] in {
        "energy_saved_comfort_improved",
        "energy_saved_comfort_unchanged",
        "energy_saved_comfort_degraded",
        "energy_not_saved_comfort_improved",
        "energy_not_saved_comfort_unchanged",
        "energy_not_saved_comfort_degraded",
    }
    assert summary["overall_statement"] and summary["notes"]
    if energy["outcome"] == "saving" and comfort["outcome"] == "degraded":
        assert "trade-off" in summary["overall_statement"]


def test_compare_endpoint_accepts_custom_config(client, default_raw):
    raw = copy.deepcopy(default_raw)
    raw["controllers"]["occupancy_aware"]["preheat_lead_time_minutes"] = 120.0
    response = client.post("/api/compare", json={"config": raw})
    assert response.status_code == 200
    body = response.json()
    assert body["alternative"]["controller_parameters"]["preheat_lead_time_minutes"] == 120.0
    assert body["comfort_comparison"]["outcome"] == "degraded"
    assert body["energy_comparison"]["outcome"] == "saving"
    assert body["summary"]["verdict"] == "energy_saved_comfort_degraded"


# ----------------------------------------------------------------------- validate
def test_validate_endpoint(client):
    response = client.post("/api/validate", json={})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "passed"
    assert body["summary_counts"]["physical_checks_passed"] == 7
    assert len(body["physical_checks"]) == 7
    assert body["analytical_comparison"]["passed"] is True
    assert [case["case"] for case in body["analytical_comparison"]["cases"]] == ["heater_on", "heater_off"]
    assert [entry["time_step_seconds"] for entry in body["time_step_sensitivity"]["steps"]] == [60.0, 30.0, 10.0]
    assert body["time_step_sensitivity"]["errors_decrease_as_step_shrinks"] is True
    assert body["physical"]["thermal_resistance_k_per_w"] == 0.01


def test_validate_endpoint_without_body(client):
    response = client.post("/api/validate")
    assert response.status_code == 200
    assert response.json()["status"] == "passed"


# ---------------------------------------------------------------------- robustness
def test_robustness_endpoint(client):
    response = client.post("/api/robustness", json={})
    assert response.status_code == 200
    body = response.json()
    noise = body["sensor_noise"]
    assert [level["noise_std_c"] for level in noise["levels"]] == [0.0, 0.2, 0.5]
    for level in noise["levels"]:
        assert set(level["controllers"]) == {"thermostat", "occupancy_aware"}
    power = body["power_limitation"]
    assert power["all_power_limits_respected"] is True
    assert [level["heater_power_w"] for level in power["levels"]] == [2000.0, 1500.0, 1000.0, 700.0]
    for level in power["levels"]:
        for controller in level["controllers"].values():
            assert controller["power_limit_respected"] is True
    assert power["levels"][-1]["controllers"]["occupancy_aware"]["occupied_comfort_percent"] == 0.0
    assert power["levels"][-1]["controllers"]["occupancy_aware"]["unreachable_target_steps"] > 0


# ------------------------------------------------------------- errors, docs, static
def test_unknown_endpoint_returns_json_404(client):
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.json()["detail"] == "Not Found"


def test_malformed_json_is_rejected_without_traceback(client):
    response = client.post("/api/compare", content="{not valid json", headers={"Content-Type": "application/json"})
    assert response.status_code == 422
    assert "Traceback" not in response.text


def test_unhandled_errors_return_safe_500(monkeypatch):
    from app import main
    from app.api import simulation as simulation_api

    def boom(*args, **kwargs):
        raise RuntimeError("sensitive internal detail that must not leak")

    monkeypatch.setattr(simulation_api, "run_simulation", boom)
    client = TestClient(main.create_app(), raise_server_exceptions=False)
    response = client.post("/api/simulate", json={"controller": "thermostat"})
    assert response.status_code == 500
    assert response.json()["detail"].startswith("Internal server error")
    assert "sensitive internal detail" not in response.text
    assert "Traceback" not in response.text


def test_openapi_and_swagger_docs(client):
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    paths = schema.json()["paths"]
    for path in ("/api/health", "/api/config", "/api/simulate", "/api/compare", "/api/validate", "/api/robustness", "/api/scenarios"):
        assert path in paths, path
    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "swagger" in docs.text.lower()


def test_cors_allows_local_frontend_origins_only(client):
    allowed = client.options(
        "/api/health",
        headers={"Origin": "http://localhost:5500", "Access-Control-Request-Method": "GET"},
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5500"
    disallowed = client.options(
        "/api/health",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert disallowed.headers.get("access-control-allow-origin") is None


def test_frontend_static_files_are_served(client):
    index = client.get("/")
    assert index.status_code == 200
    assert "text/html" in index.headers["content-type"]
    assert "Intelligent Thermal Comfort Control" in index.text
    css = client.get("/css/style.css")
    assert css.status_code == 200
    assert "text/css" in css.headers["content-type"]
    script = client.get("/js/app.js")
    assert script.status_code == 200
    assert "javascript" in script.headers["content-type"]
