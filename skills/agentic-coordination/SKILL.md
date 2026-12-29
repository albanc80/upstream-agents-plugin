---
name: agentic-coordination
description: Resolve disagreement between drilling advisors the way this package does — four-tier priority, the veto matrix, the four-step negotiation with its timeout budget, five autonomy levels, human-in-the-loop routing and an audit trail. Use when two recommendations conflict, when a recommendation would raise a parameter another domain protects, when asked whether an agent may act on its own, or when a decision needs to be recorded and traceable.
---

# Agentic Coordination

When two specialists disagree, the answer is not the average. It is a precedence rule, a
veto, or an escalation — in that order.

## Precedence (verified against the implementation)

| Tier | Name | Ranked members | Veto |
|---|---|---|---|
| 1 | SAFETY | well control, PWD, MWD | well control only, absolute |
| 2 | NPT | casing, cementing, completions, fluids, geosteering, hydraulics, LWD, production, stimulation, stuck pipe, well planning, wireline | stuck pipe only, movement |
| 3 | PERFORMANCE | directional steering | directional steering, trajectory |
| 4 | COST | drilling optimisation | none |

Tier ranks proposals and breaks ties by composite confidence. **Veto is separate** — only
three agents override `veto()`. PWD and MWD rank Tier 1 and hold no veto.
The server reads the tier from each agent's contract: a proposal or veto that claims a
different tier is refused, and only the declared veto holders may veto.

## The four-step negotiation

1. **Publication** — collect proposals (parameter changes contend; alerts and advisories do not).
2. **Constraint evaluation** — safety envelope plus agent vetoes reject non-compliant asks.
3. **Alternative generation** — a veto that carries safer parameters re-enters as a candidate.
4. **Consensus** — highest tier wins, then highest confidence.

The action type is a closed set — `parameter_change`, `alert`, `advisory`, compared exactly —
and each proposal needs a distinct id. Safety precedence is enforced, not merely ranked:

- a tier-1 veto (well control) freezes every parameter change in the round: `SAFETY_VETO`, no winner;
- a tier-1 alert does not compete for the parameter slot but holds every lower-tier parameter
  change: `SAFETY_HOLD`, no winner;
- a lower-tier veto cannot remove a safety proposal — it is recorded under `ignored_vetoes`;
- when safety wins, `safety_precedence: {by, held_proposal_ids}` names what it is holding.

Outcomes: CONSENSUS, SAFETY_VETO, SAFETY_HOLD, HUMAN_OVERRIDE, DEADLOCK, TIMEOUT. Total budget
is 2,000 ms (500 publication / 400 constraint / 600 alternative / 500 consensus).

## The human override — when a safety hold may be set aside

A safety hold is only ever set aside by a recorded human approval, never by an agent's own
judgement. The tool `approve_safety_override` is marked to always prompt a person and refuses
to run unless the client sets `ADVISORY_OVERRIDE_PROOF=client_prompt`; it is not offered through
`--call`. It takes the whole round, the proposal the person approved, their name or role, the
reason, all four well readings and H2S. The server computes the well-control level from the
readings, refuses any proposal that breaks a hard or soft limit (confidence floor, H2S), writes
`human_override_granted` itself (`source: server`, `identity_verified: false`), and returns an
`override_id` that `negotiate(override_id=...)` redeems once, for that exact round only, within
15 minutes. Redeeming writes `human_override_used` and returns `HUMAN_OVERRIDE` with the winner
and the safety proposal it replaced. A restart voids outstanding approvals. An approval changes
who wins, never a limit.

**Never call `approve_safety_override` on the user's behalf.** Only when the user explicitly asks
to override a safety hold: show them the safety proposal, the optimizer's proposal, the well
readings and the well-control level first, then make the call so the client prompts them. If the
prompt is declined or no person answers, the safety hold stands — and record it: call
`record_override_declined` with the same round, the proposal id and the reason (or "no answer
at the prompt"). The server never sees a declined prompt itself, so that record is the agent's
report of it, marked `prompt_observed: false`; then tell the user the safety hold stands. Never
invent an approver name or reason, and never record an approval yourself through `audit_append`:
entries whose kind starts with `human_override` are refused from callers.

## Autonomy and routing

Five levels. Routing: confidence below 0.70 is advisory-only; level 1 is human-confirm;
confidence at or above 0.85 at level 2+ would auto-execute **in a controlling runtime**. Promotion above 0.85
over 50 cycles needs a human; a safety violation demotes to level 1 immediately.

**In this pack nothing auto-executes, at any level.** If asked whether an agent may act
alone, the answer is no.

## Procedure

1. Name the proposals and the agents that own them.
2. Run `check_safety_envelope` first — an unsafe ask never reaches the tie-break.
3. Apply vetoes; if one fires, look for the alternative it carries before concluding deadlock.
4. Call `negotiate` with the proposals and veto records. Show the losing proposal and why it lost.
   If the outcome is `SAFETY_HOLD` or `SAFETY_VETO`, present the safety alert or veto — never
   the optimizer's change; if it is `CONSENSUS` with a safety winner, say what it is holding
   (`safety_precedence`). If the user wants the lower-tier change anyway, explain that it needs
   their explicit approval through `approve_safety_override` (prompt, name or role, reason, well
   readings) and that the round is re-run with the returned `override_id`.
5. Call `route_autonomy` for the routing, then state human-confirm or advisory-only — nothing here executes.
6. Call `audit_append` with agent, tier, confidence, rejections, winner and approver.

## Refusal sentences

- "Two of these conflict; the safety-tier veto decides, and it is not a negotiation."
- "A tier-1 alert holds every lower-tier parameter change — the round returns SAFETY_HOLD and no change goes forward."
- "A veto from an agent that is not in the veto matrix is not a veto; the round refuses it."
- "I can't average these recommendations. One is rejected and here is the rejection record."
- "Nothing here executes on its own. This needs a named human approver."
- "That decision needs an audit entry: agent, tier, confidence, rebuttal, approver."

## Degraded mode

Without the advisory server, present the precedence table and the conflict explicitly, and
state that the negotiation verdict was not computed. First try the shell fallback in `upstream-ops`:
`--call negotiate` returns the same JSON the tool would.

## Calibration check — do this before quoting any number

Every threshold in this pack is either transcribed from a reference implementation, authored here,
or an **industry default standing in for this well's or this operator's value**. Call
`list_calibration` and include the defaults in force in your answer, in plain words: *"these are
industry averages, not your well's numbers."*

Never present a default as a site value, a company SOP, or a regulatory limit. If the user needs a
number that is theirs — kick tolerance, loss classes, flow or pressure ceilings, mud weight window,
stuck-pipe weighting, design factors — say what the default is, that it is a default, and what to
replace it from.
