"""ECD at downhole conditions, and deriving the data-quality floor from recorded scores."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "servers"))

from advisory_core import formulas as fm  # noqa: E402
from advisory_core import model  # noqa: E402

BASE = dict(mud_weight_ppg=12.0, tvd_ft=10000.0, annular_pressure_loss_psi=300.0)
PVT = dict(temperature_degf=200.0, thermal_expansion_per_degf=0.0003, compressibility_per_psi=3e-6)


# --- the PVT formula ------------------------------------------------------------------------


def test_pvt_density_is_the_linear_product() -> None:
    got = fm.downhole_mud_weight_ppg(12.0, 200.0, 5000.0, 0.0003, 3e-6)
    expected = 12.0 * (1.0 - 0.0003 * (200.0 - 60.0)) * (1.0 + 3e-6 * 5000.0)
    assert got == pytest.approx(expected)
    assert got < 12.0, "heating thins the fluid"
    hotter = fm.downhole_mud_weight_ppg(12.0, 300.0, 5000.0, 0.0003, 3e-6)
    assert hotter < got
    hotter_pressure = fm.downhole_mud_weight_ppg(12.0, 200.0, 9000.0, 0.0003, 3e-6)
    assert hotter_pressure > got, "pressure compresses the fluid"


def test_pvt_refuses_non_physical_inputs() -> None:
    with pytest.raises(ValueError):
        fm.downhole_mud_weight_ppg(0.0, 200.0, 5000.0, 0.0003, 3e-6)
    with pytest.raises(ValueError):
        fm.downhole_mud_weight_ppg(12.0, 200.0, 5000.0, -0.0003, 3e-6)
    with pytest.raises(ValueError):
        fm.downhole_mud_weight_ppg(12.0, 200.0, 5000.0, 0.0003, -3e-6)
    with pytest.raises(ValueError):
        fm.downhole_mud_weight_ppg(12.0, 900.0, 5000.0, 0.0003, 3e-6)
    with pytest.raises(ValueError):
        fm.downhole_mud_weight_ppg(12.0, 200.0, -1.0, 0.0003, 3e-6)
    with pytest.raises(ValueError, match="outside the physical range"):
        fm.downhole_mud_weight_ppg(20.0, 700.0, 0.0, 0.0014, 1e-7)


def test_ecd_from_downhole_density_adds_only_the_annular_loss() -> None:
    got = fm.ecd_from_downhole_density_ppg(13.5, 300.0, 10000.0)
    assert got == pytest.approx(13.5 + 300.0 / (10000.0 * 0.052))
    with pytest.raises(ValueError):
        fm.ecd_from_downhole_density_ppg(13.5, 300.0, 0.0)
    with pytest.raises(ValueError):
        fm.ecd_from_downhole_density_ppg(0.0, 300.0, 10000.0)
    with pytest.raises(ValueError):
        fm.ecd_from_downhole_density_ppg(13.5, -1.0, 10000.0)


# --- ecd_assess: the three bases, and what it says is missing -------------------------------


def test_without_terms_the_margin_says_unverified_and_names_both_paths() -> None:
    out = model.ecd_assess(**BASE, fracture_gradient_ppg=15.0)
    assert out["density_basis"] == "surface_reference"
    assert out["density_basis_verified"] is False
    assert out["margin_verified"] is False
    assert out["ecd_ppg"] == round(12.0 + 300.0 / (10000.0 * 0.052), 2)
    mi = out["missing_inputs"]
    assert mi["either"] == ["downhole_density_ppg"]
    assert set(mi["or_all_of"]) == {"temperature_degf", "thermal_expansion_per_degf", "compressibility_per_psi"}
    assert "pvt_thermal_expansion_per_degf" in mi["site_intake_ids"]
    assert "surface" in out["ask_user"] and "not verified" in out["ask_user"]
    assert any("unverified" in w for w in out["warnings"])


def test_a_supplied_downhole_density_is_used_as_given_and_verifies_the_margin() -> None:
    out = model.ecd_assess(**BASE, fracture_gradient_ppg=15.0, downhole_density_ppg=13.4)
    assert out["density_basis"] == "supplied_downhole_density"
    assert out["static_downhole_density_ppg"] == 13.4
    assert out["ecd_ppg"] == round(13.4 + 300.0 / (10000.0 * 0.052), 2)
    assert out["density_basis_verified"] is True and out["margin_verified"] is True
    assert out["fg_margin_ppg"] == round(15.0 - out["ecd_ppg"], 2)
    assert out["missing_inputs"] == {}
    assert not any("unverified" in w for w in out["warnings"])


def test_pvt_terms_correct_the_density_downhole_and_disclose_their_source() -> None:
    out = model.ecd_assess(**BASE, fracture_gradient_ppg=15.0, **PVT)
    assert out["density_basis"] == "pvt_corrected"
    assert out["density_basis_verified"] is True
    assert out["pvt"]["terms_source"] == "supplied"
    assert out["pvt"]["pressure_basis"] == "fixed_point_from_hydrostatic_plus_apl"
    assert out["static_downhole_density_ppg"] < 12.0, "a 200 degF fluid is lighter than at 60 degF"
    assert out["pvt"]["pressure_used_psi"] > 5000.0
    assert out["fg_margin_ppg"] > round(15.0 - (12.0 + 300.0 / (10000.0 * 0.052)), 2), (
        "a 200 degF fluid is lighter than the surface weight, so the margin is larger than the uncorrected one"
    )


def test_pvt_pressure_can_be_supplied_instead_of_iterated() -> None:
    a = model.ecd_assess(**BASE, **PVT, annular_pressure_psi=6200.0)
    assert a["pvt"]["pressure_basis"] == "supplied"
    assert a["pvt"]["pressure_used_psi"] == 6200.0
    b = model.ecd_assess(**BASE, **PVT)
    assert abs(a["pvt"]["pressure_used_psi"] - b["pvt"]["pressure_used_psi"]) < 200.0


def test_partial_pvt_names_only_what_is_still_missing() -> None:
    out = model.ecd_assess(**BASE, temperature_degf=200.0)
    assert out["density_basis"] == "surface_reference"
    assert out["missing_inputs"]["or_all_of"] == ["thermal_expansion_per_degf", "compressibility_per_psi"]


def test_pvt_terms_recorded_once_through_site_intake_are_used_and_disclosed() -> None:
    model.submit_site_answers({
        "pvt_thermal_expansion_per_degf": 0.0003,
        "pvt_compressibility_per_psi": 3e-6,
    })
    out = model.ecd_assess(**BASE, temperature_degf=200.0)
    assert out["density_basis"] == "pvt_corrected"
    assert out["pvt"]["terms_source"] == "site_intake"
    supplied = model.ecd_assess(**BASE, **PVT)
    assert abs(out["ecd_ppg"] - supplied["ecd_ppg"]) < 0.01


def test_an_out_of_range_pvt_coefficient_is_refused_by_site_intake() -> None:
    with pytest.raises(ValueError, match="outside the accepted range"):
        model.submit_site_answers({"pvt_thermal_expansion_per_degf": 0.5})


def test_the_two_margin_thresholds_come_from_the_contracts() -> None:
    out = model.ecd_assess(**BASE, downhole_density_ppg=13.0, fracture_gradient_ppg=13.2)
    # ecd = 13.0 + 0.5769 = 13.5769; margin 13.2 - 13.5769 = -0.38 < 0.3 minimum
    assert out["below_min_fg_margin"] is True
    assert out["thresholds_used"] == {"ecd_fg_min_margin_ppg": 0.3, "ecd_warn_fraction_of_fg": 0.9}
    assert "minimum margin is 0.30 ppg" in " ".join(out["warnings"])
    warn = model.ecd_assess(**BASE, downhole_density_ppg=13.0, fracture_gradient_ppg=14.8)
    # ecd 13.5769 / 14.8 = 0.917 -> above the 90% warning, margin 1.22 ppg so not below minimum
    assert warn["above_warn_fraction_of_fg"] is True and warn["below_min_fg_margin"] is False
    assert "90%" in " ".join(warn["warnings"])


def test_ecd_assess_refuses_degenerate_inputs() -> None:
    with pytest.raises(ValueError):
        model.ecd_assess(0.0, 10000.0, 300.0)
    with pytest.raises(ValueError):
        model.ecd_assess(12.0, 0.0, 300.0)
    with pytest.raises(ValueError):
        model.ecd_assess(12.0, 10000.0, -5.0)
    with pytest.raises(ValueError):
        model.ecd_assess(**BASE, fracture_gradient_ppg=0.0)
    with pytest.raises(ValueError):
        model.ecd_assess(**BASE, downhole_density_ppg=-1.0)


# --- quality floor from recorded scores ------------------------------------------------------


SCORES = [0.90, 0.95, 0.96, 0.97, 0.98, 0.99, 0.99, 1.0, 0.94, 0.93]


def test_floor_is_the_chosen_percentile_rounded_down_and_it_reports_the_rejection_share() -> None:
    out = model.quality_floor_assess(SCORES, percentile=5.0)
    # sorted: 0.90 0.93 0.94 0.95 0.96 0.97 0.98 0.99 0.99 1.00 ; k = 9*0.05 = 0.45 -> 0.90 + 0.03*0.45 = 0.9135
    assert out["percentile_value"] == pytest.approx(0.9135)
    assert out["recommended_floor"] == 0.91
    assert out["samples"] == 10
    assert out["current_floor"] == 0.95
    assert out["share_below_current_floor"] == 0.3
    assert out["share_below_recommended_floor"] == 0.1
    assert out["written"] is False
    assert "site_intake" in out["how_to_record"] and "0.91" in out["how_to_record"]


def test_a_floor_is_never_rounded_up() -> None:
    out = model.quality_floor_assess([0.989] * 10, percentile=5.0)
    assert out["percentile_value"] == 0.989
    assert out["recommended_floor"] == 0.98, "rounding up would accept samples below the percentile"


def test_quality_floor_refuses_an_unusable_sample() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        model.quality_floor_assess([])
    with pytest.raises(ValueError, match="at least 10"):
        model.quality_floor_assess([0.99] * 9)
    with pytest.raises(ValueError, match="outside"):
        model.quality_floor_assess([0.99] * 9 + [1.2])
    with pytest.raises(ValueError, match="percentile"):
        model.quality_floor_assess(SCORES, percentile=0.0)
    with pytest.raises(ValueError, match="percentile"):
        model.quality_floor_assess(SCORES, percentile=75.0)
    with pytest.raises(ValueError, match="current_floor"):
        model.quality_floor_assess(SCORES, current_floor=0.0)


def test_the_derivation_writes_nothing_until_recorded() -> None:
    model.quality_floor_assess(SCORES)
    assert not model.site_data_path().exists()
    assert model.safety_limits()["probabilistic"]["min_data_quality_to_act"] == 0.95


def test_recording_the_floor_makes_it_the_floor_the_gate_uses() -> None:
    # 0.92 quality against mud_weight: rejected at 0.95, accepted once the floor is the derived 0.91
    before = model.check_envelope({"wob": 25.0}, quality={"wob": 0.92})
    assert any("data quality" in v for v in before["violations"])
    rec = model.quality_floor_assess(SCORES)
    model.submit_site_answers({"min_data_quality_to_act": rec["recommended_floor"]})
    after = model.check_envelope({"wob": 25.0}, quality={"wob": 0.92})
    assert not any("data quality" in v for v in after["violations"])
    assert "min_data_quality_to_act" not in model.defaults_in_use()
    assert model.safety_limits()["probabilistic"]["min_data_quality_to_act"] == 0.91
