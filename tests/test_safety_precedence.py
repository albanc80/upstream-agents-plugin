"""U15 and U16: closed action types and safety precedence, no lower-tier win over a safety agent."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "servers"))

from advisory_core import main, model  # noqa: E402
from mcp.server.mcpserver.exceptions import ToolError  # noqa: E402

OPT, HYD = "drilling-optimization-agent", "hydraulics-optimization-agent"  # tiers 4 and 2
PWD, WELL, STUCK = "pwd-agent", "well-control-monitoring-agent", "stuck-pipe-prevention-agent"
SAFETY = [PWD, "mwd-agent", WELL]


def _p(pid, agent, confidence, tier=None, action="parameter_change", **parameters):
    out = {"proposal_id": pid, "agent_id": agent, "confidence": confidence,
           "action_type": action, "parameters": parameters}
    return out if tier is None else {**out, "priority_tier": tier}


def _round():
    return [_p("s", PWD, 0.80, 1, flow_rate=400.0), _p("o", OPT, 0.99, 4, wob=38.0)]


# --- A. U15: the safety check ------------------------------------------------------------


@pytest.mark.parametrize("bad", ["setpoint_change", "Parameter_Change", "parameter_change ", "", "bop_command"])
def test_a1_unknown_action_type_is_refused(bad):
    with pytest.raises(ValueError, match="action_type"):
        model.check_envelope({"wob": 300.0}, action_type=bad)


def test_a2_tool_reports_the_refusal_as_a_tool_error():
    with pytest.raises(ToolError, match="action_type"):
        main.check_safety_envelope({"wob": 300.0}, action_type="setpoint_change")


@pytest.mark.parametrize("kind", ["alert", "advisory"])
def test_a3_alert_passes_but_does_not_certify_parameters(kind):
    out = model.check_envelope({"wob": 300.0}, action_type=kind)
    assert out["passed"] is True
    assert out["parameters_checked"] is False
    assert "wob" in out["unverified_parameters"]


def test_a4_negotiation_refuses_an_unknown_action_type():
    with pytest.raises(ValueError, match="action_type"):
        model.negotiate([_p("s", PWD, 0.8, 1, "Parameter_Change", flow_rate=400.0), _round()[1]])


# --- B. U16: no lower-tier win over a safety agent ----------------------------------------


@pytest.mark.parametrize("safety", SAFETY)
@pytest.mark.parametrize("claimed", [1, 2, 3])
def test_b1_a_claimed_tier_that_differs_from_the_contract_is_refused(safety, claimed):
    with pytest.raises(ValueError, match="priority_tier"):
        model.negotiate([_p("s", safety, 0.80, 1, flow_rate=400.0), _p("o", OPT, 0.99, claimed, wob=38.0)])


def test_b2_a_safety_agent_cannot_be_understated():
    with pytest.raises(ValueError, match="priority_tier"):
        model.negotiate([_p("s", PWD, 0.80, 4, flow_rate=400.0), _round()[1]])


@pytest.mark.parametrize("agent", [OPT, HYD])
@pytest.mark.parametrize("safety", SAFETY)
def test_b3_an_omitted_tier_comes_from_the_contract(agent, safety):
    out = model.negotiate([_p("s", safety, 0.10, flow_rate=400.0), _p("o", agent, 1.0, wob=38.0)])
    assert out["winner"]["agent_id"] == safety
    assert out["winner"]["priority_tier"] == 1


@pytest.mark.parametrize("extra", [{}, {"suggested_parameters": {"wob": 38.0}}])
def test_b4_an_agent_with_no_veto_power_cannot_veto(extra):
    with pytest.raises(ValueError, match="veto"):
        model.negotiate(_round(), [{"by_agent": OPT, "target_proposal_id": "s", "reason": "rop", **extra}])


def test_b5_a_duplicate_proposal_id_is_refused():
    with pytest.raises(ValueError, match="proposal_id"):
        model.negotiate([_p("s", PWD, 0.8, 1, flow_rate=400.0), _p("s", OPT, 0.99, 4, wob=38.0)])


def test_b6_the_result_says_that_safety_is_holding_a_proposal():
    out = model.negotiate(_round())
    assert out["winner"]["agent_id"] == PWD
    assert out["safety_precedence"]["held_proposal_ids"] == ["o"]


def test_b7_contract_tiers_match_the_veto_matrix():
    ranked = {a: t for t, row in model.tier_table().items() for a in row["ranked_members"]}
    assert ranked == {a: model.agent_tier(a) for a in model.agent_ids()}


def test_b8_decision_3_a_lower_tier_veto_does_not_remove_a_safety_proposal():
    out = model.negotiate([_round()[0]], [{"by_agent": STUCK, "target_proposal_id": "s", "reason": "drag",
                                           "suggested_parameters": {"rpm": 100.0}}])
    assert out["winner"]["agent_id"] == PWD


def test_b9_a_well_control_veto_freezes_every_other_parameter_change():
    out = model.negotiate([_p("o1", OPT, 0.95, 4, wob=38.0), _p("o2", OPT, 0.90, 4, wob=37.0)],
                          [{"by_agent": WELL, "priority_tier": 1, "target_proposal_id": "o1", "reason": "kick"}])
    assert out["outcome"] == "SAFETY_VETO" and out["winner"] is None
    assert {r["proposal_id"] for r in out["rejections"]} == {"o1", "o2"}


# --- D4: a tier-1 alert holds lower-tier parameter changes --------------------------------


def test_d4_a_safety_alert_holds_a_lower_tier_change():
    out = model.negotiate([_p("s", WELL, 0.99, 1, "alert"), _p("o", OPT, 0.95, 4, wob=38.0)])
    assert (out["winner"] or {}).get("agent_id") != OPT
    assert out["outcome"] == "SAFETY_HOLD"
    assert out["winner"] is None
    assert out["safety_precedence"] == {"by": WELL, "held_proposal_ids": ["o"]}


def test_d4_an_advisory_does_not_hold_a_parameter_change():
    out = model.negotiate([_p("s", WELL, 0.99, 1, "advisory"), _p("o", OPT, 0.95, 4, wob=38.0)])
    assert out["outcome"] == "CONSENSUS"
    assert out["winner"]["agent_id"] == OPT


def test_d4_a_safety_parameter_change_still_wins_beside_its_own_alert():
    out = model.negotiate([
        _p("s", WELL, 0.99, 1, "alert"),
        _p("w", PWD, 0.80, 1, flow_rate=400.0),
        _p("o", OPT, 0.95, 4, wob=38.0),
    ])
    assert out["outcome"] == "CONSENSUS"
    assert out["winner"]["agent_id"] == PWD
