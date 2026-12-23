"""Site intake: the pack asks for the values it cannot know, and only accepts what its catalogue declares."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "servers"))

from advisory_core import model  # noqa: E402

BLOCKING = ["mud_weight_window_min_ppg", "mud_weight_window_max_ppg", "downhole_density_basis"]


def _window(lo: float = 12.9, hi: float = 14.1) -> dict:
    return {"mud_weight_window_min_ppg": lo, "mud_weight_window_max_ppg": hi}


def test_request_lists_blocking_questions_first_and_names_what_each_replaces() -> None:
    ready = model.site_readiness()
    assert ready["missing_blocking"] == BLOCKING
    assert ready["blocking_complete"] is False
    assert len(ready["items"]) == 12
    first = ready["items"][0]
    assert first["priority"] == "blocking"
    assert first["question"] and first["unit"] and first["range"]
    assert "mud_weight_window" in ready["defaults_in_use"]
    assert ready["per_call_inputs"], "per-call inputs must be listed"


def test_an_unknown_id_is_refused_and_writes_nothing() -> None:
    with pytest.raises(ValueError, match="unknown request id"):
        model.submit_site_answers({"mud_weight_window_min": 12.9})
    assert not model.site_data_path().exists()


def test_out_of_range_is_refused() -> None:
    with pytest.raises(ValueError, match="outside the accepted range"):
        model.submit_site_answers({"mud_weight_window_min_ppg": 99})
    assert not model.site_data_path().exists()


def test_an_inverted_window_is_refused() -> None:
    with pytest.raises(ValueError, match="must be below"):
        model.submit_site_answers(_window(lo=14.9, hi=14.1))
    assert not model.site_data_path().exists()


def test_a_bad_choice_is_refused() -> None:
    with pytest.raises(ValueError, match="must be one of"):
        model.submit_site_answers({"downhole_density_basis": "guess"})


def test_a_supplied_window_replaces_the_fixed_one_in_the_envelope() -> None:
    before = model.check_envelope({"mud_weight": 10.0})
    assert before["passed"] is True, "10.0 ppg is inside the shipped 9.0-14.5 window"
    model.submit_site_answers(_window(12.9, 14.1), well="NW-7")
    after = model.check_envelope({"mud_weight": 10.0})
    assert after["passed"] is False
    assert "[12.9, 14.1]" in " ".join(after["violations"])
    assert model.check_envelope({"mud_weight": 13.5})["passed"] is True


def test_answering_only_the_window_clears_that_default_but_not_the_others() -> None:
    model.submit_site_answers(_window())
    remaining = model.defaults_in_use()
    assert "mud_weight_window" not in remaining
    assert "max_flow_rate_gpm" in remaining and "min_data_quality_to_act" in remaining
    assert model.envelope_site_validated() is False, "one group answered is not a validated envelope"


def test_blocking_complete_is_not_the_same_as_site_validated() -> None:
    model.submit_site_answers({**_window(), "downhole_density_basis": "supplied_downhole_density"})
    ready = model.site_readiness()
    assert ready["blocking_complete"] is True
    assert ready["ready_for_deepwater_hpht_use"] is True
    assert ready["site_validated"] is False


def test_every_policy_override_answered_validates_the_envelope() -> None:
    answers = {i["id"]: (i["choices"][0] if i.get("choices") else i["example"])
               for i in model.site_request_items()}
    model.submit_site_answers(answers)
    assert model.envelope_site_validated() is True
    assert "min_data_quality_to_act" in model.defaults_in_use()  # no intake item exists for it


def test_a_second_submission_merges_and_checks_the_pair_against_what_is_stored() -> None:
    model.submit_site_answers({"mud_weight_window_min_ppg": 12.9})
    with pytest.raises(ValueError, match="must be below"):
        model.submit_site_answers({"mud_weight_window_max_ppg": 12.0})
    # a valid pair completes the window
    model.submit_site_answers({"mud_weight_window_max_ppg": 14.1})
    assert "mud_weight_window" not in model.defaults_in_use()


def test_answers_survive_a_corrupt_file_without_taking_the_gate_down() -> None:
    path = model.site_data_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{{{ not yaml", encoding="utf-8")
    assert model.site_answers() == {}
    assert model.safety_limits()["mud_weight_window"]["min_ppg"] == 9.0
