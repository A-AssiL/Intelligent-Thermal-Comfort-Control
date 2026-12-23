"""Shared fixtures for the backend test-suite."""
from __future__ import annotations

import pytest

from app.config import ExperimentConfig, apply_overrides, load_default_config


@pytest.fixture
def default_config() -> ExperimentConfig:
    """Fresh copy of the validated default configuration."""
    return load_default_config()


@pytest.fixture
def config_factory():
    """Return a helper that applies nested overrides to the default configuration."""

    def _make(overrides: dict) -> ExperimentConfig:
        return apply_overrides(load_default_config(), overrides)

    return _make
