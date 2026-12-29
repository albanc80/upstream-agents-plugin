# Boundaries

What this package refuses to do, and why. These are non-goals, not configuration.

## No actuation

No tool writes a setpoint, commands a BOP or choke, or executes an approved recommendation. The
advisory server has eighteen tools and none of them has that capability. `route_autonomy` can
return `auto_execute` because the engine would, and it then says plainly that this pack never executes.

## No safety verdict from prose

The safety envelope, the quality gate, the veto matrix and the alert ladder are enforced by
tools. A skill that reasons about them without calling the tool is a defect, not a shortcut. If
the server is unavailable the skills are written to say "no deterministic verdict is
available" — never to produce a plausible number.

## No invented thresholds

Every number in `src/agents/` and `src/policies/` is transcribed from the engine with
`file:line` provenance in `docs/THRESHOLDS-TRACE.md`, and `tools/validate.py` fails if a
contract threshold has no trace entry. Where the implementation and its own specification
disagree — the tier table, the gas signal, the unreachable alert level 5 — the disagreement is
recorded rather than resolved silently.

## Site values are requested, not assumed

`site_data_request` asks the operator for the well and policy values a shipped default stands in
for, and `site_intake` records them. It can only write the ids the catalogue in
`src/policies/site-data-request.yaml` declares, each at its declared path, and refuses an
unknown id, an out-of-range number or an inverted mud-weight window without writing anything.
Nothing it writes can raise an autonomy ceiling, add a tool, disable a check or change the
alert ladder: it replaces limit values only. `site_validated` becomes true only when every
policy-level limit has been supplied this way, and the remaining defaults stay named in
`defaults_in_use`. Answers are kept per well: a well never uses answers recorded for another
well, naming a new well leaves the earlier well's answers intact, and the readiness result
names the well it describes. A non-finite value is refused on the way in, and one already in
the file is ignored so the packaged default stands.

## Defaults are not limits

`src/policies/site-defaults.yaml` ships with `site_validated: false` and no well, field or
approver. Every limit therefore comes from baseline engineering defaults. Presenting one as a
site limit is a factual error, and the tools report `site_validated` on every envelope result so
the claim is checkable.

## The agent's name is still a claim

The negotiation reads each agent's tier from its contract and refuses a tier that differs, so
an optimizer cannot claim tier 1, and only the veto holders named in the veto matrix may veto.
The server cannot check who is really calling: a caller that submits its proposal under a
safety agent's id is not detected. Contract tiers stop a wrong tier, not a false name; closing
that needs authenticated agents. The same gap is visible in the contracts themselves: the
three safety contracts allow only alert and advisory, and per-agent allowed action types are
not enforced by the server yet.

## Known limits of the human override

- **Approver identity is recorded, not verified.** The approval tool is marked to always prompt a
  person (MCP `requiresUserInteraction`) and only runs when the client sets
  `ADVISORY_OVERRIDE_PROOF=client_prompt`. That proves a person at that computer agreed, not who
  they are: the record says `identity_verified: false`. Real identity proof needs signed approvals.
- **An agent with a shell on the same computer can go around the prompt**, by starting the server
  itself with the variable set or editing its files. The mark is enforced by the client, not by
  this server. The override is therefore a recorded human decision in a well-behaved client, not
  a cryptographic proof.
- **The audit chain shows edits, not a full rewrite.** Recomputed hashes and broken links are
  detected; removing the newest entries leaves a valid prefix, which needs an anchor outside the
  file to catch.
- **A declined prompt is recorded by the agent, not by the server.** When a person declines, the
  client blocks the call and the server never sees it. `record_override_declined` writes a
  `human_override_declined` record on the agent's report, marked `prompt_observed: false` and
  `origin: agent_relay`. It grants nothing — a falsely reported decline only strengthens the hold.

## Known model gaps

- No mud/gas model, so gas-cut mud makes ECD and MAASP read optimistic.
- **The 0.95 data-quality floor is still an unverified default until a recording is analysed.**
  `quality_floor_assess` derives a floor from recorded sample scores (percentile, rounded
  down) and `site_intake` records it so the gate and the envelope use it. Until someone
  runs it over a real recording, the default stands and every answer names it.
- **ECD is corrected downhole only when the fluid's own terms are supplied.** `ecd_assess` takes
  three bases, best first: a supplied annular density; a first-order PVT correction
  (`downhole_mud_weight_ppg`: `rho_ref (1 - a dT)(1 + k dP)`) from the fluid's thermal expansion
  and compressibility plus the temperature at that depth; or the surface mud weight. No
  coefficients ship - an industry average inside a fracture-gradient margin would be a fabricated
  number - so without terms the tool returns `density_basis: surface_reference`,
  `margin_verified: false` and a `missing_inputs` block naming exactly what to ask the operator
  for. The coefficients are requested in the site request catalogue
  (`pvt_thermal_expansion_per_degf`, `pvt_compressibility_per_psi`), recorded once through
  `site_intake`, and disclosed as `terms_source: site_intake` when used. The PVT form is
  first-order; the pressure at depth is iterated from hydrostatic plus APL when it is not
  supplied, and the answer says which basis it used. `equivalent_circulating_density_ppg` itself
  is unchanged and still surface-only, so a caller cannot believe a surface density was corrected
  unless they went through `ecd_assess`.
- The stuck-pipe mechanism classifier is heuristic, not a trained model; its weights are
  engineering defaults.
- The PWD kick residual reaches well control one cycle late (agents run concurrently).
- Alert level 5 ("Blowout Risk") is defined in the engine but unreachable.

Each is recorded in the relevant contract's `known_gaps`.

## Argument names are validated by the client, not the server

The MCP layer builds a per-tool argument model from the function signature and ignores names it does
not recognise, so a misspelt argument arrives as a default value rather than an error. Two
mitigations are in place: the empty-payload guard refuses a call where every signal is zero (which is
what a fully misspelt call looks like), and likely names are accepted as aliases
(`flow_check_positive` -> `flow_check_pumps_off`).

A server-side strict rejection of unknown names cannot be expressed through this MCP layer without
changing the tools' argument shape to a single `args` object, which would break every existing
caller. That is a deliberate trade, recorded here rather than left as a silent hole.
