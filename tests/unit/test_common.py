"""Unit tests for common configuration and constants."""

from fraud_platform.common.config import Settings, load_yaml_config
from fraud_platform.common.constants import Decision, RiskCategory, SourceDataset


def test_settings_defaults():
    s = Settings(_env_file=None)
    assert s.api_port == 8000
    assert s.risk_review_threshold == 0.5
    assert s.random_seed == 42


def test_settings_env_override(monkeypatch):
    monkeypatch.setenv("FRAUD_API_PORT", "9999")
    s = Settings(_env_file=None)
    assert s.api_port == 9999


def test_yaml_config_missing_returns_empty(tmp_path):
    assert load_yaml_config(tmp_path / "nope.yaml") == {}


def test_yaml_config_loads(tmp_path):
    f = tmp_path / "c.yaml"
    f.write_text("a: 1\nb:\n  c: 2\n", encoding="utf-8")
    assert load_yaml_config(f) == {"a": 1, "b": {"c": 2}}


def test_enums():
    assert SourceDataset.PAYSIM == "paysim"
    assert RiskCategory.HIGH == "HIGH"
    assert Decision.SIMULATED_HOLD == "SIMULATED_HOLD"
