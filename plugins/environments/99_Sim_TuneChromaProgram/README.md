# Tune and chromaticity programs along a cycle (simulation)

A simulated ring for tuning its tune and chromaticity programs along a machine cycle
against losses. Nothing touches ACNET. A stand-in, not tracking: each of 20 snapshots
along the cycle is an independent ring at fixed energy (no ramp physics), and the losses
come from a simple model of the beam's tune spread. Only the design tunes and the
second-order chromaticity come from a lattice.

## What it can tune (variables)

- `dqx_1` ... `dqx_8`, `dqy_1` ... `dqy_8`: the tune program, as offsets from the design
  tunes at 8 breakpoints evenly spaced along the cycle (-0.06 to 0.06). Between
  breakpoints the tunes are interpolated linearly.
- `chx_1` ... `chx_20`, `chy_1` ... `chy_20`: the chromaticity settings at 20 breakpoints
  (-20 to 5), one at each snapshot.

## What it can read (objectives, constraints, observables)

- `loss_total`: the sum over snapshots of the two terms below.
- `loss_resonance`: the tune spread (chromaticity times momentum deviation, the
  second-order chromaticity, and the space-charge spread, which grows as the ring fills)
  overlapping the low-order resonance lines (orders 1-3, sum and single-plane), each with
  a stop-band width.
- `loss_instability`: chromaticity above a threshold that falls as the intensity rises
  (head-tail; below transition, negative chromaticity is stable).
- `loss_01` ... `loss_20`: the loss at each snapshot, the loss against time in the cycle.

## Parameters (Machine Interface)

The design, from a lattice:

- `qx0`, `qy0`: the design tunes.
- `ddqx`, `ddqy`: the second-order chromaticity.
- `det_xx`, `det_xy`, `det_yx`, `det_yy`: the amplitude detuning, dQ/d(2J) in 1/m
  (xtrack's `get_amplitude_detuning_coefficients`, which needs `nafflib`); `emittance_norm`
  (rms normalized, m) and `beta_gamma` set the particles' actions. At 2.5 mm mrad the
  detuning spreads the tunes by about 1e-4, small next to chromaticity and space charge.
  The model's cross terms (377 and 178) should be equal in theory; unexplained.

The hidden machine (the optimizer must find these; every value is invented and untested):

- `dp_rms`: the beam's rms momentum spread.
- `drift_x`, `drift_y`: tune drifts along the cycle, `drift_x sin(pi t)` and `drift_y sin(2 pi t)`.
- `chroma_offset_x`, `chroma_offset_y`: the machine's chromaticity minus the setting.
- `dq_sc_max`: the space-charge tune spread at full intensity.
- `fill_fraction`: the part of the cycle over which the ring fills (intensity 0.2 to 1).
- `instability_threshold`, `instability_slope`, `instability_weight`: the chromaticity
  threshold at zero intensity, how far it falls at full intensity, and the size of the
  instability loss.

## Notes

- Templates set the design from the ad-lattices models with
  `scripts/make_mirr_sim_lattices.py` (the Recycler: `simulation/RR_TunesChroma_sim_TuneChromaProgram.yaml`).
- Unexplored: resonance strengths from the lattice, and real stop-band widths.
- The real Recycler's programs (e-log, 2025-26): `docs/mirr-environments.md`.
