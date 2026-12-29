"""U22 and U23: site answers stay with their well, and a not-a-number limit or reading can never pass."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "servers"))

from advisory_core import model  # noqa: E402

A1 = {"mud_weight_window_min_ppg": 13.0, "mud_weight_window_max_ppg": 18.0,
      "downhole_density_basis": "supplied_downhole_density"}


def test_a_new_well_does_not_inherit_limits():
    model.submit_site_answers(A1, well="A-1")
    out = model.submit_site_answers({"max_rpm": 150.0}, well="B-2")
    assert set(out["answered"]) == {"max_rpm"}
    assert out["ready_for_deepwater_hpht_use"] is False
    assert model.check_envelope({"mud_weight": 17.0})["passed"] is False


def test_the_readiness_result_names_the_well_it_describes():
    model.submit_site_answers(A1, well="A-1")
    assert model.site_readiness()["well"] == "A-1"
    out = model.submit_site_answers({"max_rpm": 150.0}, well="B-2")
    assert out["well"] == "B-2"


def test_an_earlier_well_keeps_its_answers_and_uses_them_again():
    model.submit_site_answers(A1, well="A-1")
    model.submit_site_answers({"max_rpm": 150.0}, well="B-2")
    again = model.submit_site_answers({"max_rpm": 160.0}, well="A-1")
    assert {"mud_weight_window_min_ppg", "mud_weight_window_max_ppg", "downhole_density_basis",
            "max_rpm"} <= set(again["answered"])
    assert again["ready_for_deepwater_hpht_use"] is True
    assert model.check_envelope({"mud_weight": 17.0})["passed"] is True


@pytest.mark.parametrize("bad", ["nan", float("nan")])
@pytest.mark.parametrize("item,key,asked", [("max_flow_rate_gpm", "flow_rate", 5000.0), ("max_wob_klbs", "wob", 300.0)])
def test_a_limit_must_be_a_finite_number(item, key, asked, bad):
    with pytest.raises(ValueError):
        model.submit_site_answers({item: bad})
    assert model.check_envelope({key: asked})["passed"] is False


def test_a_stored_not_a_number_limit_is_ignored():
    path = model.site_data_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("answers:\n  max_flow_rate_gpm:\n    value: .nan\n", encoding="utf-8")
    assert model.check_envelope({"flow_rate": 5000.0})["passed"] is False


@pytest.mark.parametrize("name,parameters", [("flow_rate", {"flow_rate": float("nan")}), ("rpm", {"rpm": float("nan")})])
def test_a_not_a_number_reading_never_passes(name, parameters):
    try:
        passed = model.check_envelope(parameters)["passed"]
    except ValueError:
        return
    assert passed is False


def test_a_not_a_number_kick_signal_is_refused():
    with pytest.raises(ValueError):
        model.well_control_assess(pit_gain_bbl=float("nan"))


def test_a_not_a_number_confidence_is_refused():
    with pytest.raises(ValueError):
        model.route(2, float("nan"))
    with pytest.raises(ValueError):
        model.check_envelope({"wob": 30.0}, confidence=float("nan"))


def test_a_not_a_number_sample_is_refused():
    with pytest.raises(ValueError):
        model.score_sample("flow_rate", float("nan"))
    with pytest.raises(ValueError):
        model.ecd_assess(mud_weight_ppg=float("nan"), tvd_ft=10000.0, annular_pressure_loss_psi=200.0)
    with pytest.raises(ValueError):
        model.quality_floor_assess([0.9] * 12 + [float("nan")])
