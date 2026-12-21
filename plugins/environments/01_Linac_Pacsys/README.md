# Linac (Pacsys)

The Linac from the ion sources to the 400 MeV line into the Booster (named
`01_Linac_RIL_tuning_Pacsys` until 2026-12-17, when it grew from the RIL front end:
ion sources, LEBT, RFQ, MEBT, and the last Linac trims). This is the
machine interface behind the operations templates `01_Linac_RIL_MaxOutputCurrent.yaml`
(maximize `L:D7TOR`) and `01_Linac_RIL_MinTK4RAD.yaml` (minimize `L:TK4RAD`).
It reads and writes ACNET through pacsys.

## What it can tune (variables)

- Source A and B trims (`L:ATRM*`, `L:BTRM*`, `L:LTRM*`) and solenoids (`L:ASOL`, `L:LSOL`, `L:BSOL`)
- MEBT quads (`L:MUQ1`, `L:MUQ2`, `L:MDQ1`, `L:MDQ2`) and their trims (`L:MUQ1H` ...)
- Mult knobs `mult:MUQ` and `mult:MDQ`: move a pair of MEBT quads together, in fixed proportion (see `mults` below)
- RF phases `L:RFQPAH`, `L:RFBPAH`, `L:V5QSET`
- Linac trims `L:D72TM*`, `L:D73TM*`, `L:D74TM*`
- Since 2026-12-17, the rest of the Linac to the 400 MeV line: drift-tube tank quad supplies
  (`L:QPS101` ... `L:QPS515`), module quads (`L:Q01` ... `L:Q74`), trims, cavity and tank
  phases and gradients, and the 400 MeV line's quads, trims, and bends: 311 settings in all
- Cavity and tank 1-4 phases as read/set pairs, e.g. `L:C7PHAS,L:L7PADJ,tol3@1.0`: Badger
  writes the setpoint `L:L7PADJ`, then waits until three successive readings of the measured
  phase `L:C7PHAS` lie within 1.0 deg
- `L:RFBPAN` is written with `L:RFBPAH` (the same value), whichever is selected; select one

Only the variables checked in the variable table are moved. Hard limits come from
`devices.csv` beside the code (sources and rules: `docs/linac-environment.md`); the
template's range (Δ) narrows them further.

On the console, the RIL tuning knobs are on parameter page L48, sub-page <1>,
tab PWR_SUP.

## What it can read (objectives, constraints, observables)

- Toroids, efficiency and loss monitors: `L:TUNRAD`, `G:LINEFF`, `L:ATOR`, `B:BOOEFF`, the `L:D..LM` loss monitors, ...
- `<device>-SETPOINT`: the squared distance of a reading from its target in `setpoints`, e.g. `L:D73BPV-SETPOINT`
- `VTrajError_SumSqBPM_calc`: the sum of the three vertical `-SETPOINT` errors (D73, D74, Q2)
- `W_SumLosses`: weighted sum of squares of the loss monitors listed in `w_sumsq`
- `BulkPS_<group>`: the summed |current| of the trims on one bulk power supply; for source A's supply, `BulkPS_SourceATrims_Pos` (sum of the positive currents) and `BulkPS_SourceATrims_Neg` (magnitude of the sum of the negative ones) instead (see `BulkPS_Limit`)
- `AutosteerTrimLoad`, `AutosteerPositionError`: the 400 MeV autosteer's state (see `autosteer_trim_tol`, `autosteer_position_tol`)
- `MultOOB_<name>`: how much of the last mult step was lost to a member quad's limits (0 good, 1 = could not move)

## Context: the ion source and the knobs (suggestive, not established)

A study of 90 days of logged history (2026-08-22 to 11-20; `docs/ril-source-context.md`)
asked whether the ion source in use (parameter page L48, sub-page <1>, tabs SRC_A and
SRC_B) changes what the RIL objectives reach, or how they respond to the knobs.

- Level: which source is in use and its parameters, with the beam rate, predict the level
  of `L:D7TOR`, `L:TUNRAD`, and `L:TK1RAD` in held-out weeks (`L:D7TOR` rose from about
  19 to 24 mA with the swap from source B to A on 2026-09-15). `L:TK4RAD` follows none of
  it.
- Response to the knobs: pooled over held-out weeks, letting the knobs combine with the
  source parameters cuts `L:D7TOR`'s unexplained variance to about a third, but most of
  that comes from one week (2026-11-02 to 11-08). Week by week, combining helps in 11 of
  14 weeks (one-sided sign test p 0.03), and no single source parameter helps
  consistently. Suggestive only.

Record the source settings with each run. Context variables (Badger's Context column:
read every step and modeled, never moved): `L:AARCI.READING` (arc current),
`L:ASRCI.READING` (source heater current), and `L:AEXTV.READING` (extractor volts), and
the same for source B (`L:B...`): the top three source parameters for `L:D7TOR` by
forward selection on held-out weeks (better in 10, 9, and 12 of 14 weeks; the third's
chance of being a fluke 0.02 alone, at most 0.34 allowing for its being the best of 21).
They are readings: the environment refuses to write them, and safe-badger never
snapshots them. Their ranges are the 0.5-99.5 percentiles of the last three months'
readings with beam, while that source fed the RIL; a reading outside widens the range.
The RIL templates tick Context for source A's, the source in use since 2026-09-15.
Correlation in logged history, not a designed test.

## Parameters (Machine Interface)

The loaded template sets these; change them here before a run if needed.

- `settings_role`: the DPM role used to write settings. Must be one your Kerberos principal holds for these devices (operations uses `ril_tuning`). The code default, `ril_tuning_fake`, cannot write. `console` sends no role: DPM then checks the principal's console class (a console's own principal, as on an MCR console; untested on the machine).
- `sample_events`: which clock event each reading is taken on, `{device or 'default': '@e,<event>,e,0'}`. Default event 52; `B:BOOEFF` on 1f.
- `average_events`: average each reading over N fresh events, `{device or 'default': N}`. Smoother objectives, but N machine cycles per evaluation. N > 1 needs a streaming event, not `@i`.
- `setpoints`: targets for the `-SETPOINT` observables, `{reading device: value}`.
- `w_sumsq`: weights for `W_SumLosses`, `{loss monitor: weight}`. Each term is (weight × (1 + reading))².
- `w_sumsq_zero`: `{loss monitor: reading without beam}`, subtracted from the reading in
  each `W_SumLosses` term: (weight × (1 + reading - zero))². Empty (the default): nothing
  subtracted. Several monitors read 0.1 to 1.3 CNT without beam (2026-12-19), which
  otherwise makes up most of the sum.
- `periodic_devices` (formerly `periods`): devices whose value wraps around, `{device: period}` (360 for the phases). Readings are unwrapped so a phase passing through 0 is not seen as a jump.
- `BulkPS_Limit`: each bulk power supply, the trims it feeds and its limit in amps: `{group: {limit: 7.0, devices: [...]}}` limits the sum of |I|; source A's `{positive: 8.0, negative: 8.0, devices: [...]}` limits the sum of the positive currents and the magnitude of the sum of the negative ones separately. A write that would exceed a limit is reduced, largest current first. The 7.0 A limits are placeholders pending expert confirmation. **Edit...** opens a dialog: the limit(s) and a device list per supply.
- `mults`: console-style knobs, `{name: {step: 0.05, members: {DEV: coefficient, ...}}}`. Each member moves by coefficient × step × (knob steps) from its as-found setting. With 20.0 and 0.05, one step moves each MEBT quad of a pair by 1.0 A. **Edit...** opens a dialog: a step size and a member table (device pulldown, scale) per mult.
- `settle_seconds`: seconds to wait after each write before the readings are taken, for a loop that answers slowly (the 400 MeV autosteer moves its trims about once a minute). 0: no wait.
- `autosteer_trim_tol`: `{autosteer trim: tolerance in A}` for `AutosteerTrimLoad`, the worst trim's |reading - nominal| / tolerance (nominal in `setpoints`; both from the trims' alarm blocks). 1 = at an alarm limit.
- `autosteer_position_tol`: `{autosteer position: tolerance in mm}` for `AutosteerPositionError`, the worst position's |reading - target| / tolerance (targets in `setpoints`, from the autosteer's control file). The 0.5 mm defaults are placeholders: the program's own tolerances are not exposed as devices.
- `debug`: print every read and write to the terminal.

## Safety

- Do not check a MEBT quad and its mult in the same run.
- Autosteer trims (`L:D01`, `D02`, `D04`, `D72`-`D74` `TMH/V`) are refused unless the template's
  `allow_auto_written` names them; switch the autosteer off for such a run.
- The production template constrains `BulkPS_SourceATrims_Pos`, `BulkPS_SourceATrims_Neg` (< 8) and `MultOOB_*`, so the optimizer learns to stay clear of supply and quad limits.
- Every device this environment can write is recorded when the template loads; Revert, or the Keep/Revert question on close, puts them back.
