"""Test-wide isolation: no test may read or write the operator's real site data."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolated_site_data(tmp_path, monkeypatch):
    monkeypatch.setenv("ADVISORY_DATA_DIR", str(tmp_path / "adv-data"))
    yield
