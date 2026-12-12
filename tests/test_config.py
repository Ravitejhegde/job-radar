from pathlib import Path

import pytest
from pydantic import ValidationError

from radar.config import Config, load_config

ROOT = Path(__file__).parent.parent


def test_example_config_loads():
    cfg = load_config(ROOT / "config.example.yaml")
    assert cfg.profile.degree == "MCA"
    assert "bengaluru" in cfg.locations.preferred_cities


def test_empty_config_uses_defaults(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("")
    cfg = load_config(p)
    assert cfg == Config()


def test_unknown_key_is_rejected(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("profile:\n  degre: MCA\n")
    with pytest.raises(ValidationError):
        load_config(p)


def test_missing_file_message(tmp_path):
    with pytest.raises(FileNotFoundError, match="config.example.yaml"):
        load_config(tmp_path / "nope.yaml")
