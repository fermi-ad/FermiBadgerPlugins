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
`99_Sim_TuneChromaProgram` (new; its README has the model). Laid out as the real `$E3`
programs (user: start there): 60 variables, the tune offsets from the `$E3` flat file
(25.42, 24.425) and the chromaticities, both planes, at the R2 page's 15 `$E3` breakpoints
(0.01-0.84 s), started from the November `$E3` files. Each breakpoint an 8 GeV ring
(user's choice; no ramp physics): resonance losses from the tune spread
(chromaticity times momentum spread, second-order chromaticity, space charge growing as
the ring fills) on lines of orders 1-3, and instability losses when chromaticity rises
above an intensity-dependent threshold. From the lattice only the design tunes and the
second-order chromaticity (MAD-X: 25.4421, 24.3905; 146.4, 12.70; xtrack gives 25.445,
24.393 and 138, 5.9). Everything in the hidden machine is invented.

- From the real `$E3` programs: 0.176. A direct search: 0.0063 (thousands of evaluations;
  the same from three starts). TuRBO expected improvement: 0.077 in 60 steps, about 5 s a
  step, still improving. Unexplored: using the sum-over-breakpoints structure
  (per-breakpoint objectives, or an additive model), which is where Xopt should gain.
- Calibrated for realism (2026-11-30): late in the fill the horizontal optimum had been -8
  to -9, more negative than operators run, and early it was undetermined (both loss terms
  near zero over a wide band). Now a mild cost of strong chromaticity (`loss_chromaticity`,
  standing for lifetime, emittance growth, dynamic aperture) and recalibrated thresholds
  put the direct-search optimum at horizontal -4.6 / -5.6 / -6.0 and vertical -5.9 / -8.4 /
  -9.8 early / mid / late, against the operators' -5 then -5.5 to -6.3, and -6.5 then -7.5
  to -10. Realistic in outcome; a fit of invented numbers, not evidence for the mechanism.
  The real programs score 0.112, the direct search 0.038 (the cost is part of the total).
- Physical grounding, the cheaper step (user, 2026-11-30): replace two guesses with machine
  numbers. Resonance strengths: the lattice's first-order third-order driving terms
  (|h3000| 0.99, |h1020| 0.82, |h2010| 0.32, |h0030| 0.11 m^-1/2; relative 1.77, 1.47, 0.57,
  0.19) now scale the third-order stop-band widths line by line. Without the invented
  cost they move the horizontal optimum toward the operators (early / mid / late: -8.3 /
  -8.1 / -6.8 with uniform widths, -7.5 / -7.1 / -6.3 with the lattice's; operators -5 /
  -5.5 / -5.5 to -6.3): late in the fill, inside their range. Early stays too negative
  (both loss terms near zero at low intensity), so the cost stays. The vertical barely
  moves (3Qy is weak: only skew components drive it). Momentum spread: no measurement
  found (no ACNET device; no logbook value); a Recycler BPM plot read dp/p 0.0028 at
  injection, and slip stacking makes two streams about 2.7e-3 apart (computed from a
  typical frequency split, not measured), which one Gaussian does not represent. The
  integer and half-integer widths stay invented (a design model drives none).
- What grounding it physically would take: the slip-stacked beam's measured momentum
  spread and the lattice's resonance strengths in place of guesses (hours); then, only if
  needed, tracking with space charge and Recycler apertures (none in ad-lattices) and a
  calibration loop around it (days of CPU, no guarantee: the logbook's one stated reason,
  "for stability", is the instability limit, not the aperture).

## The real machine's tunes and chromaticities (e-log, Dec 2025 - Nov 2026)

Read from the R2 "RR Tune & Chromaticity" page screenshots attached to the year's 51
Recycler logbook entries that mention tunes or chromaticity (134 images; 31 R2 pages).
Entry text states few numbers. Not from the data logger: the R2 settings (`R:QX`, `R:QY`,
`R:CHROMH`, `R:CHROMV`) are not logged, and the measured-tune devices (`R:HTUNE`,
`R:VTUNE`, `R:TUNEH`, `R:TUNEV`) held one value all year (stale).

- Tune parameters (all cycles): bare tunes 25.4243, 24.3682 (dated 10/27/22); base tunes
  25.4214, 24.3799; beam compensation dQ = a x intensity, a(h) = -0.011, a(v) = +0.012 per
  1e13.
- Operating tunes: February start-up ($E9) 25.455 / 24.445, then 25.435 / 24.45; September
  ($E0) 25.43 / 24.44-24.45; October ($E0) 25.42 / 24.45; October-November ($E3, "6+6 slip
  stack 1.2/1.4 s") 25.405-25.425 / 24.423-24.44: flat files (25.419-25.424 / 24.423-24.432),
  or programs that ramp Qh 25.405 -> 25.416, or step both up mid-fill (25.42 -> 25.425 from
  0.44 s, 24.425 -> 24.44 from 0.51 s).
- Chromaticity: horizontal -4.5 to -7, vertical -5 to -10, more negative later in the
  fill: $E9 -5.5 / -6.5; $E0 -6 / -7.8 and -7 / -9; $E3 -5 / -6.5 early and -5.5 / -6.5 to
  -10 late (vertical to -10 from 0.71 s, 2026-11-03), or flat -4.5 / -5, -5.5 / -6,
  -5.5 / -5. Text: horizontal -4.5 -> -5.5 on $E3 "for stability" as Booster intensity
  rose (2026-11-10); a measured -5.47 / -7.95 (2026-10-06).
- Breakpoints: $E3 tunes and chromaticity on the same 15-point grid, 0.01 to 0.84 s (dT
  0.0316 to 0.0667 s); $E0 and $E9, 3-5 points.
- Main Injector (I2, cycle $2A, 2026-11-03): ramp tune program at 15 breakpoints from 8.8 to
  119.7 GeV/c, Qh 26.42-26.56, Qv 25.37-25.53.

Against the simulation: the model's design tunes (25.442 / 24.390) are 0.02-0.04 from
the operating ones, so the template's -0.06 to 0.06 offsets barely reach 24.45 in y; the
real $E3 programs use 15 breakpoints per plane for both, not 8 and 20; the stand-in's
optimum chromaticity has the operators' shape (more negative as the ring fills) but its
horizontal value (-9.9) is beyond what operations run.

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
