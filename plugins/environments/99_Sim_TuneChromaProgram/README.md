# Tune and chromaticity programs along a cycle (simulation)

A simulated ring for tuning its tune and chromaticity programs along a machine cycle
against losses. Nothing touches ACNET. A stand-in, not tracking: each of 20 snapshots
along the cycle is an independent ring at fixed energy (no ramp physics), and the losses
come from a simple model of the beam's tune spread. Only the design tunes and the
second-order chromaticity come from a lattice.

## What it can tune (variables)

Laid out as the Recycler's `$E3` (RR: reset for NuMI) programs on its R2 page in 2026: the
tune table and the chromaticity table share 15 breakpoints at 0.01, 0.0416, 0.1083, 0.175,
0.2417, 0.3084, 0.3751, 0.4418, 0.5085, 0.5752, 0.6419, 0.7086, 0.7419, 0.7752, and 0.8419 s
after the `$E3` reset (read from the logbook's R2 screenshots). At each breakpoint:

- `dqx_01` ... `dqx_15`, `dqy_01` ... `dqy_15`: the programmed tunes, as offsets from the
  reference tunes `qx0`, `qy0` (-0.05 to 0.05).
- `chx_01` ... `chx_15`, `chy_01` ... `chy_15`: the chromaticity settings (-15 to 0).

The environment starts from the real `$E3` programs: tunes from 2026-11-04, chromaticity from
2026-11-03.

## What it can read (objectives, constraints, observables)

- `loss_total`: the sum over snapshots of the two terms below.
- `loss_resonance`: the tune spread (chromaticity times momentum deviation, the
  second-order chromaticity, and the space-charge spread, which grows as the ring fills)
  overlapping the low-order resonance lines (orders 1-3, sum and single-plane), each with
  a stop-band width.
- `loss_instability`: chromaticity above a threshold that falls as the intensity rises
  (head-tail; below transition, negative chromaticity is stable).
- `loss_01` ... `loss_15`: the loss at each breakpoint, the loss against time in the cycle.

## Parameters (Machine Interface)

The reference tunes, from the logbook, and the design, from a lattice:

- `qx0`, `qy0`: the reference tunes, the `$E3` flat file (25.42, 24.425; the ad-lattices
  model's own are 25.4421, 24.3905).
- `ddqx`, `ddqy`: the second-order chromaticity.
- `det_xx`, `det_xy`, `det_yx`, `det_yy`: the amplitude detuning, dQ/d(2J) in 1/m
  (xtrack's `get_amplitude_detuning_coefficients`, which needs `nafflib`); `emittance_norm`
  (rms normalized, m) and `beta_gamma` set the particles' actions. At 2.5 mm mrad the
  detuning spreads the tunes by about 1e-4, small next to chromaticity and space charge.
  The model's cross terms (377 and 178) should be equal in theory; unexplained.

The hidden machine (the optimizer must find these; every value is invented and untested):

- `dp_rms`: the beam's rms momentum spread.
- `drift_x`, `drift_y`: tune drifts along the cycle, `drift_x sin(pi t / T)` and `drift_y sin(2 pi t / T)`, T the last breakpoint (0.8419 s).
- `chroma_offset_x`, `chroma_offset_y`: the machine's chromaticity minus the setting.
- `dq_sc_max`: the space-charge tune spread at full intensity.
- `fill_end`: the time (s) by which the ring has filled (intensity 0.1 to 1, the
  slip-stacked batches).
- `instability_threshold_x`, `instability_threshold_y`, `instability_slope_x`,
  `instability_slope_y`, `instability_weight`: each plane's chromaticity threshold at zero
  intensity, how far it falls at full intensity, and the size of the instability loss.

## Notes

- Templates set the design from the ad-lattices models with
  `scripts/make_mirr_sim_lattices.py` (the Recycler: `simulation/RR_TunesChroma_sim_TuneChromaProgram.yaml`).
- Both chromaticities have a clear optimum. Setting every horizontal breakpoint to one
  value c, with the rest at the optimum: total loss 0.058 at -6, 0.0068 at -8, 0.0066 at
  -9, 0.010 at -10, 0.034 at -12 (instability losses rise toward zero, resonance losses
  from the wider chromatic spread toward more negative values); vertical, minimum near
  -9.5. The vertical lands where operators run (-7.5 to -10 late in the fill); the
  horizontal (-8 to -9) is more negative than they run (-5.5 to -6.3). Where it lands is
  set by invented numbers: the instability thresholds and how fast resonance losses grow
  with the spread.
- Unexplored: resonance strengths from the lattice, real stop-band widths, and other
  reasons operators keep chromaticity modest (e.g. dynamic aperture).
- The real Recycler's programs (e-log, 2025-26): `docs/mirr-environments.md`.
