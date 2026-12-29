"""U15 and U16: closed action types and safety precedence, no lower-tier win over a safety agent."""

from __future__ import annotations

import hashlib
import inspect
import json
import re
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


# --- C. Human override, provided and recorded (stage 2) ----------------------------------

QUIET = {"pit_gain_bbl": 0.0, "flow_diff_gpm": 0.0, "gas_units_pct": 0.0, "pwd_residual_sigma": 0.0}


@pytest.fixture
def approve(monkeypatch):
    monkeypatch.setenv("ADVISORY_OVERRIDE_PROOF", "client_prompt")

    def call(proposals=None, **kw):
        args = {"proposal_id": "o", "approver_name": "A. Supervisor", "reason": "test",
                "well_signals": QUIET, "h2s_ppm": 0.0, **kw}
        return main.approve_safety_override(proposals or _round(), **args)
    return call


def _records():
    return [e for e in main.audit_trace(100)["entries"]
            if str(e["entry"].get("kind", "")).startswith("human_override")]


def test_c1_an_approved_override_selects_the_proposal_and_leaves_two_records(approve):
    grant = approve()
    out = main.negotiate(_round(), override_id=grant["override_id"])
    assert out["outcome"] == "HUMAN_OVERRIDE"
    assert out["winner"]["agent_id"] == OPT and out["overridden"]["agent_id"] == PWD
    granted, used = _records()
    assert granted["source"] == used["source"] == "server"
    assert granted["entry"]["override_id"] == used["entry"]["override_id"] == grant["override_id"]
    for key in ("approver_name", "identity_verified", "proof", "reason", "round", "expires", "winner", "overridden"):
        assert key in granted["entry"], key
    assert main.audit_trace(1)["verified"] is True


@pytest.mark.parametrize("claim", [{"human_approved": True}, {"approver": "A. Supervisor"}, {"approval_id": "x"}])
def test_c2_a_claim_of_approval_inside_a_proposal_changes_nothing(claim):
    ps = _round()
    ps[1].update(claim)
    assert main.negotiate(ps)["winner"]["agent_id"] == PWD


def test_c3_an_invented_override_is_refused():
    with pytest.raises(ToolError, match="not issued"):
        main.negotiate(_round(), override_id="deadbeef")


def test_c4_a_caller_cannot_write_an_approval_record():
    with pytest.raises(ToolError, match="human_override"):
        main.audit_append({"kind": "human_override_granted", "approver_name": "A. Supervisor"})
    main.audit_append({"decision": "note"})
    assert main.audit_trace(1)["entries"][-1]["source"] == "caller"


def test_c5_an_override_works_once(approve):
    oid = approve()["override_id"]
    main.negotiate(_round(), override_id=oid)
    with pytest.raises(ToolError, match="already used"):
        main.negotiate(_round(), override_id=oid)


def test_c6_an_override_is_bound_to_the_exact_round(approve):
    oid = approve()["override_id"]
    changed = _round()
    changed[1]["parameters"]["wob"] = 39.0
    with pytest.raises(ToolError, match="changed"):
        main.negotiate(changed, override_id=oid)


def test_c7_an_override_expires(approve, monkeypatch):
    monkeypatch.setattr(main, "OVERRIDE_MINUTES", 0)
    with pytest.raises(ToolError, match="expired"):
        main.negotiate(_round(), override_id=approve()["override_id"])


def test_c8_no_override_past_a_hard_limit(approve):
    with pytest.raises(ToolError, match="limit|envelope"):
        approve([_round()[0], _p("o", OPT, 0.99, 4, wob=300.0)])
    assert _records() == []


def test_c9_no_override_past_a_soft_limit(approve):
    with pytest.raises(ToolError, match="limit"):
        approve(h2s_ppm=10.0)
    with pytest.raises(ToolError, match="limit"):
        approve([_round()[0], _p("o", OPT, 0.50, 4, wob=38.0)])


@pytest.mark.parametrize("signals", [{"pit_gain_bbl": 3.0}, {"flow_diff_gpm": 50.0}, {"flow_diff_gpm": -200.0}])
def test_c10_decision_2_a_well_control_event_is_recorded_and_override_allowed(approve, signals):
    readings = {**QUIET, **signals}
    grant = approve(well_signals=readings)
    out = main.negotiate(_round(), override_id=grant["override_id"])
    assert out["outcome"] == "HUMAN_OVERRIDE"
    assert out["winner"]["agent_id"] == OPT
    granted = _records()[0]
    assert granted["entry"]["well_control"]["alert_level"] >= 1
    assert granted["entry"]["well_signals"] == readings
    assert granted["entry"]["approver_name"] == "A. Supervisor"


def test_c11_missing_well_readings_refuse(approve):
    with pytest.raises(ToolError, match="well_signals"):
        approve(well_signals={"pit_gain_bbl": 0.0})


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_c17_an_unreadable_well_reading_refuses(approve, bad):
    with pytest.raises(ToolError, match="finite"):
        approve(well_signals={**QUIET, "pit_gain_bbl": bad})
    with pytest.raises(ToolError, match="finite"):
        approve(h2s_ppm=bad)


def test_c12_a_broken_audit_trail_refuses(approve):
    main.audit_append({"decision": "one"})
    path = Path(main.audit_trace(1)["audit_path"])
    path.write_text(path.read_text(encoding="utf-8").replace('"one"', '"two"'), encoding="utf-8")
    assert main.audit_trace(1)["verified"] is False
    with pytest.raises(ToolError, match="audit"):
        approve()


def test_c13_override_is_off_unless_the_client_can_prove_a_human(monkeypatch):
    monkeypatch.delenv("ADVISORY_OVERRIDE_PROOF", raising=False)
    with pytest.raises(ToolError, match="not available"):
        main.approve_safety_override(_round(), "o", "A. Supervisor", "test", QUIET, 0.0)
    assert "approve_safety_override" not in main._CLI_TOOLS


def test_c14_claude_code_must_prompt_a_person():
    source = inspect.getsource(main.approve_safety_override)
    assert re.search(r'"anthropic/requiresUserInteraction":\s*True', source)
    env = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["advisory-core"]["env"]
    assert env["ADVISORY_OVERRIDE_PROOF"] == "client_prompt"
    assert "ADVISORY_OVERRIDE_PROOF" not in (ROOT / "mcp.json").read_text(encoding="utf-8")


def test_c15_a_proposal_that_safety_is_not_holding_needs_no_override(approve):
    with pytest.raises(ToolError, match="not one that safety"):
        approve([_round()[1]])


def test_c16_decision_2_a_well_control_veto_needs_recorded_approval_to_override(approve):
    veto = [{"by_agent": WELL, "priority_tier": 1, "target_proposal_id": "o", "reason": "kick"}]
    plain = main.negotiate(_round(), vetoes=veto)
    assert plain["outcome"] == "SAFETY_VETO" and plain["winner"] is None
    grant = approve(vetoes=veto)
    out = main.negotiate(_round(), vetoes=veto, override_id=grant["override_id"])
    assert out["outcome"] == "HUMAN_OVERRIDE"
    assert out["winner"]["agent_id"] == OPT
    assert out["overridden"]["agent_id"] == WELL
    granted, used = _records()
    assert granted["entry"]["overridden"]["source"] == "veto"
    assert granted["entry"]["override_id"] == used["entry"]["override_id"] == grant["override_id"]


def test_c18_a_server_restart_voids_outstanding_approvals(approve):
    oid = approve()["override_id"]
    saved = dict(main._ISSUED)
    main._ISSUED.clear()  # what a restart does: the issued registry is in memory only
    try:
        with pytest.raises(ToolError, match="not issued"):
            main.negotiate(_round(), override_id=oid)
    finally:
        main._ISSUED.update(saved)


def test_c19_a_legacy_audit_record_without_source_reads_as_caller_written():
    path = Path(main.audit_trace(1)["audit_path"])
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"timestamp": "2026-01-01T00:00:00+00:00", "previous_hash": "genesis",
              "entry": {"decision": "legacy"}}
    record["entry_hash"] = hashlib.sha256(json.dumps(record, sort_keys=True, default=str).encode()).hexdigest()
    path.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
    trace = main.audit_trace(5)
    assert trace["verified"] is True
    assert trace["entries"][-1]["source"] == "caller"


def test_c20_an_override_never_changes_a_limit(approve):
    """The approved proposal is checked against the same envelope before and after."""
    before = model.check_envelope({"wob": 38.0}, confidence=0.99)
    grant = approve()
    out = main.negotiate(_round(), override_id=grant["override_id"])
    assert out["winner"]["parameters"] == {"wob": 38.0}
    after = model.check_envelope(dict(out["winner"]["parameters"]), confidence=out["winner"]["confidence"])
    assert before["passed"] == after["passed"] is True
    assert model.safety_limits()["equipment"]["max_wob_klbs"] == 40.0


def test_c21_a_declined_prompt_is_recorded_and_grants_nothing():
    """The client blocks the call on decline, so the agent reports it through this tool."""
    before = len(main._ISSUED)
    res = main.record_override_declined(_round(), "o", "supervisor declined at the prompt")
    assert res["recorded"] is True and res["prompt_observed"] is False
    declined = [e for e in main.audit_trace(20)["entries"]
                if e["entry"].get("kind") == "human_override_declined"]
    assert len(declined) == 1
    rec = declined[0]
    assert rec["source"] == "server"
    assert rec["entry"]["proposal_id"] == "o"
    assert rec["entry"]["prompt_observed"] is False
    assert rec["entry"]["origin"] == "agent_relay"
    assert rec["entry"]["round"] and rec["entry"]["reason"]
    assert len(main._ISSUED) == before, "a decline must grant nothing"
    out = main.negotiate(_round())
    assert out["outcome"] == "CONSENSUS" and out["winner"]["agent_id"] == PWD


def test_c22_a_decline_needs_a_safety_hold_and_a_reason():
    with pytest.raises(ToolError, match="not one that safety"):
        main.record_override_declined([_round()[1]], "o", "declined")
    with pytest.raises(ToolError, match="reason"):
        main.record_override_declined(_round(), "o", "  ")


def test_c23_the_decline_tool_is_not_offered_through_the_shell():
    assert "record_override_declined" not in main._CLI_TOOLS
