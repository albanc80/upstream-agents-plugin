---
name: hydraulics-and-fluids
description: Mud, hydraulics and hole cleaning for drilling — ECD and APL, the mud-weight window, cuttings transport and slip velocity, surge and swab, filter cake, shale inhibition, and the margins that keep ECD inside the fracture gradient. Use for high ECD, poor hole cleaning, cuttings beds, tight hole on trips, mud weight decisions, losses while circulating, or barite sag.
---

# Hydraulics and Fluids

Two failure directions, one window: stay above pore pressure and below the fracture gradient,
and keep the hole clean while you do it.

## The window and its margins

- Operating window is pore-pressure EMW (lower) to fracture gradient (upper).
- Minimum overbalance above pore pressure: **0.2 ppg**.
- Minimum ECD-to-fracture-gradient margin: **0.3 ppg**.
- ECD warning at **90% of the fracture gradient**.
- Observed MWW max is fracture gradient minus **0.3 ppg**.

ECD is not mud weight. Call `ecd_assess` with the TVD, the annular pressure loss and the
fracture gradient: it returns the ECD, the margin to the gradient and whether that margin is
verified. It corrects for downhole temperature and pressure when it has the fluid's thermal
expansion and compressibility (per degF, per psi - recordable once with `site_intake`) and the
temperature at that depth; with neither those nor a supplied annular density it reports
`margin_verified: false` and returns `missing_inputs` naming exactly what to ask for.

## Hole cleaning

| Quantity | Threshold |
|---|---|
| Cuttings transport ratio, adequate | ≥ 0.55 |
| CTR, deficit | < 0.40 |
| Slip velocity (default geometry) | 45 ft/min |
| Hole / pipe (default) | 8.5 in / 5.0 in |

CTR comes from `compute cuttings_transport_ratio` with annular velocity, slip velocity and
inclination: it is `(Va − Vslip) / Va`, applied to 30° of inclination. Above 30° the function
refuses — cuttings form a bed that this ratio does not describe — so say there is no
hole-cleaning number from this pack and that a cuttings-bed model is needed.

## Fluid properties

Filter cake above **3.0 mm** and shale inhibition below **0.60** are the two property failures
that show up later as stuck pipe or instability, not as an immediate alert.

## Procedure

1. Quality-check ECD, flow and pit volume before anything (`qse_score_sample`).
2. Compute ECD and the margins; state both the value and the distance to the gradient.
3. Assess cleaning with CTR, annular velocity and the inclination profile.
4. For any mud-weight or flow change: `check_safety_envelope` — ECD outside the window is a
   **hard** violation, not a preference.
5. Say what the change buys and what it costs elsewhere; a heavier mud raises ECD and losses
   risk, a faster pump raises ECD and erosion.

## Refusals

- "ECD is 0.05 ppg from the fracture gradient; that is not a margin I would call safe."
- "Above 30° of inclination a cuttings bed governs and this ratio can't describe it — there's no hole-cleaning number here; a bed model is needed."
- "That mud weight change fails the envelope; it isn't a trade-off, it's a violation."
- "Gas-cut mud makes this ECD read optimistic; no mud/gas model exists, so treat the margin as unverified."
- "This ECD is computed from the surface mud weight, so I can't call the margin verified. I need
  either the annular density at that depth, or the fluid's thermal expansion and compressibility
  plus the temperature there — one or the other, and I'll correct it."
- "The margin shows 0.05 ppg but it is unverified: a surface-density ECD can be wrong by more
  than that on an HPHT or deepwater well."
