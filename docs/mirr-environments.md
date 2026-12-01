# The Main Injector and Recycler environments, 06_MIRR_*_Pacsys

2026-11-30. Two environments, one per ring, for tuning tasks still to come:
`06_MIRR_MainInjector_Pacsys` and `06_MIRR_Recycler_Pacsys` (region `06`, MIRR). Each
reads its device table, `devices.csv` beside it; the shared code is
`plugins/device_table.py`. DRAFT: devices and ranges are unconfirmed until the hardware
owners sign off. Writes are off (`settings_role` `nosettings`) until a template names a
role.

## Where the devices come from

`scripts/make_mirr_devices.py` builds both tables, all sources read only:

- **Device names**: the device atlas of fermi-ad/ad-lattices (internal), each ring's
  correctors, BPMs, and toroid in beam order (`tools/devicegraph.py devices --section
  main-injector | recycler`). Only names, kinds, and descriptions are copied; the
  lattices themselves are not public.
- **Readings the atlas lacks**: each ring's DCCT, efficiencies, and loss sums, found by an
  ACNET device-name search (`I:BEAM`, `I:EFF2X`, `I:LMSUM`, ...; `R:BEAM`, `R:EFF`,
  `R:LMSUM`, ...).
- **Device database** (ACL's `list` over HTTP): descriptions, units, setting limits.
- **Data logger**: 90 days of each corrector's `.SETTING` (`scripts/logger_ranges.py`, a
  bare pacsys logger read), and for every corrector its record of actual sets from the
  logger's "Sets" node (ACL `logger_get`, Sep 1 to Nov 30, 2026).

## What is in them

- Main Injector: 209 corrector variables (`I:Hnnn`, `I:Vnnn`), all guarded as ramp
  tables; 223 observables: 215 BPMs, `I:TOR103`, and the 7 intensity, efficiency, and
  loss-sum readings.
- Recycler: 213 corrector variables (`R:Hnnn`, `R:Vnnn`, collimator trims `R:VCnnn`), 3
  guarded as ramp tables (`R:H104`, `R:H106`, `R:H230`); 216 observables: 208 BPMs,
  `R:TOR330`, and the 7 readings; 192 atlas BPM names excluded (obsolete).
- Ranges: all 422 settings have a logged range: 266 from the bare logger read, 156 (154
  Main Injector) from the Sets record, each value weighted by how long it was held (the
  time before a setting's first change in the span is unknown and left out).

Hard limits follow the Booster's rules (untested choices, for the experts): for a logged
setting, its 90-day p1 to p99, widened by 25 % of that span on each side (at least 2 % of
the median, and at least 0.5 % of the database span), within the database limits
(`range_source` logged). The 0.5 % floor is new: 71 Main Injector correctors held element
0 at zero all 90 days, which gave ranges a millionth of a mrad wide.

Who else writes them: the Booster's rule (a logged value that changes on more than 10 %
of its readings) would flag all 266 bare-logged correctors, since their logged `.SETTING`
jitters in its last bits. Here it is the Sets record instead: a setting set on more than
half the span's days counts as written by another loop. None is: correctors were set on
4-5 days of 90 (at most 23), mostly once a day, with scripted bursts of hundreds of sets
on 8-12 days (45 correctors; `R:H522` up to 2497 in a day). Columns `sets_days`,
`sets_max_day`.

## Found along the way

- **The corrector settings are 128-element tables.** A bare `.SETTING` reads and writes
  element 0. In the Recycler only element 0 is used (a DC value). In the Main Injector
  the table is a ramp (`I:H606`: 0.567, 0.614, 0.704, 1.045, 1.987 mrad, ...), so writing
  element 0 alone would change only the ramp's first entry. Such settings are guarded
  (column `ramp_table`): refused unless `allow_guarded` names them. Tuning the ramp itself
  needs indexed settings in the interface (the Booster plan's ramp-table item).
- **192 Recycler BPM names in the atlas are obsolete.** The atlas lists both planes at
  each quad (`R:VP606` beside `R:HP606`) and marks them confirmed, but the database marks
  `R:VP606` and 191 others obsolete (`DBM_OBSDEV`). They are excluded (`role` excluded).
  For the atlas maintainers.
- **The BPMs read 999 between beam pulses** with no event (element 0 of a two-element
  reading), and the data logger keeps no history of them. A template needs a sample
  event at which the ring holds beam.
- **The logger serves 154 Main Injector corrector settings only from its "Sets" node**,
  not through a bare pacsys logger read; their ranges come from that record.
- **The VPN dropped twice during the 90-day pull.** `scripts/logger_ranges.py` now saves
  each day as it goes and stops at a failed request instead of recording the day as
  empty; a rerun continues.

## Simulation: Recycler trajectory with 3-bumps

The first of three tuning tasks outlined 2026-11-30, in simulation (decisions, user: the
lattices stay in ad-lattices and are used by path; losses by an optics proxy first; this
task first). `scripts/make_mirr_sim_lattices.py` builds, from an ad-lattices checkout, a
flattened Recycler lattice with closed 3-bump knobs into `sim_configs/local/`
(gitignored), and writes the template
`tuning_templates/simulation/RR_Trajectory_sim_VirtualAccelerator_MADXSuite.yaml`.

- Variables: 107 closed 3-bumps (52 H, 55 V), `bump_<c>` in mm at corrector c, centered
  on every other corrector of each plane (an untested choice; on every corrector, twice
  as many, overlapping). Kicks solved from the model's own orbit response; the
  thin-kick formula leaked 0.5 % here (the correctors have length); worst leak now 1.7 um
  outside a 1 mm bump (the sextupoles).
- Hidden errors: every quad offset at random, 0.5 mm rms per plane (seed 1): 2.1 mm (x),
  1.3 mm (y) rms orbit, 5.3 mm peak.
- Objective: the summed loss stand-in over the gradient magnets and quads
  (`total(loss@^(g|h?s?qt?)\d)`): Gaussian beam fraction outside a nominal 47 x 21 mm
  half-aperture, rms normalized emittance 2.5 mm mrad, dp 1e-3. All three numbers are
  untested choices, the aperture not the machine's. With the errors: 9.0e-5; error-free:
  3.3e-6. Observables: sum of squares and maximum of the local losses; sums by sector
  (1xx ... 6xx) standing in for the TLMs; rms orbit.
- A first run (TuRBO expected improvement, from zero bumps): 9.0e-5 to 4.6e-5 in 30 steps,
  about 4 s a step, still improving.
- Gotchas found: MAD-X ignores `elem->kick := expr` here (the value stays 0); the knobs
  use `elem, kick := expr`. numpy 2 writes `np.float64(...)` in an f-string `!r`, which
  MAD-X silently rejects. The GUI's parameter editor takes no list defaults, so the
  emittance is two scalars.

## Simulation: Recycler tune and chromaticity programs

Template `tuning_templates/simulation/RR_TunesChroma_sim_TuneChromaProgram.yaml`, environment
`99_Sim_TuneChromaProgram` (new; its README has the model). 56 variables: tune offsets at 8
breakpoints and chromaticities at 20, both planes. 20 snapshots along the cycle, each an
8 GeV ring (user's choice; no ramp physics): resonance losses from the tune spread
(chromaticity times momentum spread, second-order chromaticity, space charge growing as
the ring fills) on lines of orders 1-3, and instability losses when chromaticity rises
above an intensity-dependent threshold. From the lattice only the design tunes and the
second-order chromaticity (MAD-X: 25.4421, 24.3905; 146.4, 12.70; xtrack gives 25.445,
24.393 and 138, 5.9). Everything in the hidden machine is invented.

- A direct search from the as-found program: 0.85 to 0.007 (thousands of evaluations;
  the same from four starts). TuRBO expected improvement: 0.85 to 0.62 in 60 steps, about
  5 s a step. Unexplored: using the sum-over-snapshots structure (per-snapshot
  objectives, or an additive model), which is where Xopt should gain.

## Simulation: MI-8 line matching into the Recycler

Template `tuning_templates/simulation/MI8_RRMatching_sim_VirtualAccelerator_MADXSuite.yaml`
(the MI-8 line at fixed 8 GeV: one static match). The beam enters with optics
transported from measured Booster values (the alternative start in the model's driver,
2022) instead of the design start; the six last electromagnetic quads (k1_q47 ...
k1_q52, +-10 %) re-match it. Objective: the betatron mismatch B - 1 in each plane at the
line's end (MI101) against its design optics, plus the squared errors of the dispersion
and its slope (new observables `mismatch_x(<element>)`, `mismatch_y(<element>)`).

- Before: B - 1 of 0.001 (x), 0.032 (y), and the end dispersion 0.27 m against 0.066 m:
  mostly a dispersion error. Direct search: 0.076 to 0.0015 (betatron matched, Dx 0.071
  m); the dispersion slope stays off (-0.014 against 0.024) with q47 at its +10 % limit.
  Expected improvement: 0.076 to 0.0086 in 30 steps.
- The target is the line's design end, not the Recycler's optics at LAM102: the line
  model stops about 13 m short, and the Recycler's optics carried back 13 m as a drift do
  not agree with the line's design end (the alphas differ). The gap is not modeled.

Not yet: realistic apertures (Lambertsons, collimators, injection and extraction); the
smooth-file step for the Main Injector; the Main Injector versions of the tune and
chromaticity task.

## Not yet

Loss monitors per location, quads, sextupoles, RF, tune and chromaticity devices,
extraction and injection kickers: none is in the atlas, and the tuning tasks will say
which are needed.
