---
name: site-readiness
description: Ask the end user for the well and policy values the pack needs — mud-weight window, equipment ceilings, loss classes, downhole density basis — and record them before quoting a limit. Use at the start of a session, before advising on deepwater or HPHT wells, or whenever an answer depends on a shipped default.
---

# Site Readiness

The pack ships industry defaults and refuses to pretend they are yours. This skill is how the
pack **asks**: it turns "this value needs to be replaced" from a line in a document into a
question with a tool behind it.

Nothing here is a live feed. It is static well-programme or policy data the operator already has.

## Procedure

1. Call `site_data_request` (or `site_intake` with no arguments) at the start of any session that
   will quote a limit, and before any deepwater or HPHT advice. It returns the questions still
   open, blocking first, each with its unit, accepted range, source and what it replaces.
2. If `missing_blocking` is empty, go on with the work and say whether `site_validated` is true.
3. If blocking values are missing, **ask them in one batch** — the question text, the unit, the
   accepted range, and what each answer changes. Do not ask one at a time, and do not ask for
   anything the catalogue does not request.
4. Record exactly what the user gave, keyed by item id: `site_intake(answers={...}, well=...)`.
   It refuses an unknown id, a non-finite or out-of-range number, a value off the choice list or
   an inverted window, and writes nothing on refusal — relay the refusal and ask again. Always
   pass the well name: answers are kept per well, a well never inherits another well's answers,
   and the result names the well it describes. Repeating the same well adds to its answers.
5. Report what is now in force (`overrides_in_force`) and what is still a default
   (`defaults_in_use`). Those remaining defaults keep standing in, and every answer names them.

## What each answer changes

- `mud_weight_window_min_ppg` / `mud_weight_window_max_ppg` replace the fixed 9.0-14.5 ppg window
  every proposal is checked against — `check_safety_envelope` then uses the real window.
- `max_flow_rate_gpm`, standpipe pressure, WOB, RPM, torque and `h2s_alarm_ppm` replace the
  placeholder rig ceilings.
- `loss_seepage_max_bbl_hr`, `loss_partial_max_bbl_hr` and `pit_gain_kick_tolerance_fraction`
  replace the authored loss ladder and the pit-gain cap.
- `downhole_density_basis` decides the ECD path: `supplied_downhole_density` means ask for the
  annular density **per call** (it changes with the section); `pvt_correction` needs temperature
  and pressure terms, which are a recorded gap — say so rather than approximating.

`per_call_inputs` in the same response lists what cannot be stored as one number: downhole ECD,
kick tolerance, hole and pipe size, PVT terms, recorded channel data. Name the ones relevant to
the question and ask for them alongside the well data.

## Refusals

- "I can check this only against the shipped 9.0-14.5 ppg window — that is an industry default,
  not your programme. Give me your pore-pressure and fracture-gradient window and I will re-check."
- "The 0.95 data-quality floor is still unverified — it needs recorded channel distributions."
- Never invent a value to fill a gap, and never present a default as a site value.
- Never ask for live rig access or a historian feed; if the user offers one, say the pack is
  advisory-only and needs only the static data above.
- Never carry one well's answers to another well: if the questions come back open, the well is
  new to the pack — ask again.
