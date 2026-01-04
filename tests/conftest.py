"""
Pytest fixtures for DPP Freshness Notary tests.
"""

import json
import shutil
import tempfile
from collections.abc import Generator
from pathlib import Path

import pytest


@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    """Create a temporary directory for test artifacts."""
    temp_path = Path(tempfile.mkdtemp())
    yield temp_path
    shutil.rmtree(temp_path)


@pytest.fixture
def sample_dpp() -> dict:
    """Sample DPP data for testing."""
    return {
        "product": {
            "name": "Test Battery",
            "model": "TEST-001",
            "manufacturer": "Test Corp",
        },
        "battery": {"chemistry": "LFP", "capacity_wh": 1000, "voltage_nominal": 12},
    }


@pytest.fixture
def sample_dpp_file(temp_dir: Path, sample_dpp: dict) -> Path:
    """Create a sample DPP file."""
    dpp_path = temp_dir / "sample.json"
    with dpp_path.open("w") as f:
        json.dump(sample_dpp, f)
    return dpp_path


@pytest.fixture
def sample_dpp_alt() -> dict:
    """Alternative DPP data (different content)."""
    return {
        "product": {
            "name": "Test Battery",
            "model": "TEST-001",
            "manufacturer": "Test Corp",
        },
        "battery": {
            "chemistry": "LFP",
            "capacity_wh": 1200,  # Different value
            "voltage_nominal": 12,
        },
    }
