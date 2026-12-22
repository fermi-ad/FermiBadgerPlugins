# The Linac environment, 01_Linac_Pacsys (enlarged)

2026-12-17. Enlarged from the RIL front end (34 settings) to the Linac from the ion sources
to the 400 MeV line into the Booster. The RIL templates are unchanged: the 34 settings keep
their hard limits, except `L:RFQPAH`, widened from 170-225 to 145-225 deg (it ran 151-183
in December; the four RIL templates' `vrange_hard_limit` changed with it).
DRAFT: new devices and ranges are unconfirmed until the hardware owners sign off.

## Where the devices come from

`plugins/environments/01_Linac_Pacsys/devices.csv` (the environment reads it
through `plugins/device_table.py`), built by `scripts/make_linac_devices.py`, read only:

- **Device inventory**: fermi-ad/ad-tools (internal), its Linac and 400 MeV line element
  catalogs, parsed as text. Names, descriptions, and roles only. The 400 MeV dump line is
  left out (not on the way to the Booster).
- **Device database** (ACL): descriptions, units, setting limits.
- **Data logger**, 90 days to 2026-12-16:
  - the 1 Hz `.SETTING` history (`scripts/logger_ranges.py`), which for Linac devices is the
    READING (node DevDL): on 2026-12-17 `L:QPS411` was set to 165.9 A, read 176.0, and its
    "logged setting" was 175.9;
  - each setting's own history (ACL `logger_get L_NAME`: node Sets, one entry per write, or
    Lina2/Lina4 every 30 or 1 s), value changes only (`logs/linac_sets/`);
  - the settings and readings now (ACL `read_list`, `logs/linac_sets_now.csv`).
- **Setting log** (ACL `setting_log`; it keeps about 30 days): per device, the days with a
  setting and the count, 2026-11-17 to 12-16 (columns `set_days`, `settings`).
- **Booster table**: the range of a shared device the Linac's pull lacks (3 devices).

## What is in it

- Variables: 309 settings (311 in the table, 2 off). Quad supplies of the drift-tube tanks (118), high-energy module
  quads (32), trims (40 Linac, 34 in the 400 MeV line), cavity phase pairs (10) and gradient
  set points (10), tank phase pairs (4), Marx gradient references (5), the 400 MeV line's
  quads (16) and bends (6), today's 34, and `L:RFBPAN` (tied, below); plus the mults and the
  source Context readings as before.
- Observables: 494 readings: BPMs, toroids, loss and radiation monitors, cavity and tank
  readbacks (`L:CnPHAS` among them), ion-source readings, the 400 MeV line, today's 65, and
  the RFQ and buncher phase readbacks `L:RFQPHS`, `L:RFQPN` (with beam), and `L:RFBMON`.
- Left out: loop gains, ion-source settings (Badger does not write the sources), motors.

## Hard limits (untested choices, for the experts)

- 35 hand: today's 34, kept, and `L:RFBPAN` (`L:RFBPAH`'s range).
- 268 logged (a pair: its setting's): the reading's p1 to p99 over 90 days, moved onto the
  setting by today's offset (setting - reading: `L:QPS113` -16.5 A, `L:Q23` +10.7, `L:QPS411`
  -10.2; 0 for the phases), the setting now always inside, widened by 25 % of that span on
  each side (at least 2 % of the median and 1 % of the database span), within the
  database's limits. Untested: a supply whose offset changes with current is off by that
  change.
  - Why not the setting's own history: it misses values never written in the window
    (`L:QPS113` shows 30 A for its first 35 days while reading 216) and holds standby
    values (30 and 50 A for two days after the outage).
  - Before this (the reading's range taken as the setting's), 59 of 311 live settings lay
    outside their limits (`L:QPS113` 200 vs. 211.6-222.2); a template using one would have
    been clipped into the range, moving the setting at the first write. Now none.
  - Off states: 176 settings read about 0 for part of the span (median 1.6 %, at most
    5.3 % of samples: shutdowns and trips), which put p1 near 0 (a quad's range would
    have reached 0 A). For every setting but the trims (whose 0 is a working value),
    samples below 20 % of the median are dropped (`logger_ranges.py --off`; the 20 % is
    untested; column `off_fraction`).
  - Phases (the Booster's rule): only readings within a quarter period of the last value
    count; several cavities park at another phase while off (`L:C7PHAS` near 320 deg vs.
    160 running, `L:C0PHAS` near 85 vs. -118, `L:C6PHAS` near -40 vs. -180, 2026-10-23 to
    27 and shorter outages); then moved onto the setting's branch (`L:L0PADJ`, read -115
    to -78, set 236 to 292, inside its database limits 0 to 450).
- 3 from the Booster table, 3 from the database's limits.
- Left out: `L:QPS514`, `L:QPS515`, set to 0 (off).
- Checked (2026-12-17): every live setting lies inside its range (modulo 360 for phases).

## Read/set pairs (2026-12-17)

The Linac keeps a phase setpoint and its measured phase under separate names. These are
variables named `READING,SETTING,tolN@T`: Badger writes the setting, then reads the reading
until N = 3 successive readings lie within T (`BasicPacsysInterface`; 15 s timeout). The
variable's value is the setting's (the RIL environment reads a pair's stored setting), so
the measured phase's offset (about 78 deg for cavity 7) never reaches the setpoint.

| Pair | Evidence | T |
|---|---|---|
| `L:CnPHAS,L:LnPADJ` (cavities 0, V, 1-7, D) | `L:L7PADJ` +1.46 deg moved `L:C7PHAS` +1.5 within 10 s (2026-12-10); loop gain `L:KnPHGN` | 0.5, 0.5, 0.3, 0.1, 0.1, 0.1, 0.1, 0.2, 1.0, 1.5 deg |
| `L:VnSQ,L:VnQSET` (tanks 1-4) | `L:V5QSET` -0.4 deg moved `L:V5SQ` -0.45 (2026-12-01) | 0.5, 0.05, 0.1, 0.1 deg |

- T: the 99th percentile of the spread of 3 successive 1 s readings at rest, rounded up to
  0.05 (cavities: logger, two hours on 2026-12-15 and 17; tanks: 45 live reads). As a
  settling criterion, checked for cavity 7 only (below).
- `L:CnPHAS`'s own setting is not a variable: operators write it equal to the measured phase
  after a scan, and two such writes (2026-12-16) moved neither `L:L7PADJ` nor the phase.
  What reads it is unknown.
- Tank 5 (`L:V5QSET`), `L:RFQPAH`, and `L:RFBPAH` stay bare settings: read and set under
  one name (user), as the RIL templates use them.
- `L:CnPHAS` readings are periodic (360), so the settle loop unwraps `L:C1PHAS`, `L:C3PHAS`,
  `L:C5PHAS`, and `L:C6PHAS`, which run near +-180 deg.
- Settling (cavity 7, 2026-12-18): an operator's knob burst moved `L:L7PADJ` 84.8 -> 87.3 ->
  80.5 -> 83.2 deg in 20 s (98 settings, steps up to 1 deg). `L:C7PHAS` (logger, 15 Hz)
  followed with a lag of 0.1 s (best fit over 0-4 s) and an offset of 78.31 deg; the
  residual, 0.27 deg rms, is the reading noise at rest (sd 0.29). From 0.5 s after the last
  change the readings averaged within 0.1 deg of the final value. So the settle loop (one
  reading about every 0.7-1 s) meets `tol3@1.0` with its first three readings, about 2 s,
  and its spread test is not fooled by a phase that has not moved yet. T = 1.0 is the 99th
  percentile of 3 readings 1 s apart at rest (0.97 here): about one window in a hundred
  takes a fourth reading. Untested: single steps larger than 1 deg.

## Template ranges and alarm limits (2026-12-18)

Ranges stay inside the alarm limits of the device that alarms wherever possible:
`scripts/alarm_room.py` (read only) reads each Linac template variable's alarm limits and
its past hour of logged readings, and gives the room, how far the setting can move with
every reading of that hour still inside the alarm limits. Each range (delta) is the room
rounded down (0.1 below 1, else 0.5), never wider than before. Readings move more than
the settings suggest: in that hour `L:QPS408` spanned 1.4 A at a fixed setting,
`L:MDQ2H` 1.0 A, `L:CDPHAS` 12 deg.

- RF phases: `L:RFQPAH` +-15 deg and `L:RFBPAH` +-10 deg, beyond their alarm limits (+-7 deg
  about nominal), by the RF experts' choice; `L:V5QSET` +-2 deg (inside: 4.8 deg room).
- Narrowed: source A trims 0.5 -> 0.4 A (not `L:ATRMVU`); `L:MDQ2H` 0.5 -> 0.3 A and
  `L:MUQ1H` 0.5 -> 0.4 A; `mult:MDQ` 2 -> 1 step (`L:MDQ1`: 1.16 A room); cavity 7 and
  debuncher pairs 5 -> 2.5 and 2 deg; Tank 4 quads 5 -> 2-2.5 A (`L:QPS412` 4.5); the
  quad-tuning template's quads from 12.5 % of the hard range (+-17.5 A) to 1-2.5 A
  (`L:QPS508` 11).
- Alarms during a run whose ranges exceed them (the RF phases): whether and how to suppress
  them is an open question for the RF experts.
- Not done (a larger change): clip each side of a range at the alarm limits, since the
  live setting at load need not sit at the alarm's nominal.
- 2026-12-22 (user): the quads' (and trims') alarms are likely to be bypassed or snoozed
  for a run, so alarm room no longer bounds their ranges. The two drift-tube templates that
  compensate for DTL22 now take their ranges from the hand retunes instead (below).

## Drift-tube quad supplies: faults and coupling (e-log, 2026-10-09 to 12-21)

From the Linac, PreAcc, and Operations logs (75 days, read only). Each low-energy supply
`L:QPSnnn` ("TKn QPS nn - DTL a,b") drives a pair of drift-tube quads in series, so a pair
moves together. Beyond that, several faults have hobbled independent control:

- **DTL22 shorted** (2026-11-18, 19; e-log 308016, 308101): `L:QPS412` tripped; DTL22 was
  found shorted on its downstream lead and bypassed. `L:QPS412` now drives DTL21 alone, and
  DTL22 is unpowered. The nearby quads and `L:V5QSET` were retuned by hand (308101, 308341,
  308849, 309687) and must be again as rep rate and pulse length rise.
- **Shared wall breakers** (308016): while `L:QPS412` fired into the short, raising it to
  50 A pulled down the currents of the other quads on the same wall breaker; the LRF3 quads
  went into alarm and `L:QPS401`-`403` tripped. Which supplies share which breaker is not
  in the log.
- **`L:QPS406`-`409` tied to `L:QPS407`** (305836, 305860): with `L:QPS407` down (a charred
  standoff in the stem box, 306147), all four stayed off, "in one way or another tied into
  QPS407 being off". `L:QPS406` still drops out to zero, with an effect on beam (307210,
  307259, 309235); `L:QPS407`'s old regulation cards were replaced on 2026-12-07 (309429).
- **Heat**: regulation drifts with temperature. Operators open cabinet doors and set fans;
  `L:QPS318` steadied only when the door of `L:QPS317`, the supply above it, was opened
  (307522).
- **Regulation (P6) cards**: swapping a card between neighbors is the usual troubleshooting,
  and it shifts the output: after a swap `L:QPS112` "settled at a slightly lower output"
  and was renominalized there (305253). Setting and reading differ by several amps on many
  supplies (2026-12-22: `L:QPS413` +14.3 A, `L:QPS411` +10.2 A, `L:QPS108` -8.1 A), and the
  alarm nominal follows the reading.
- **Jumps and drift within a shift**: `L:QPS112` (several jumps the morning of 2026-12-18),
  `L:QPS101`, `105`, `114`, `119`, `233`, `302`, `305`, `308`, `413`, `417`, and others;
  operators knob them back to nominal.

What the templates do about it:

- `development/01_Linac_Tank4_5Quads_Trims_Phase_MinTK4RAD_Pacsys.yaml` (e-log #3): the
  operators' saved version of 2026-12-22, 19 knobs around DTL22 (Tank 4 supplies
  `L:QPS404`-`417`, troubled ones included; the Tank 4 and 5 entrance trims `L:HT4IN`,
  `L:VT4IN`, `L:HT5IN`, `L:VT5IN`, the DTL's only steering trims there; `L:V5QSET`), no
  context variables, 5 s wait. The Tank 5 quads `L:QPS501`-`503` were dropped.
  Ranges +-4 A on the quads (the 2026-11-30 retune moved them 3-5 A), the trims' +-0.12 A
  (the environment's limits: not set in 90 days), `L:V5QSET` +-2 deg.
- `development/01_Linac_DTLQuads_Tradeoff_TUNRAD_vs_TK4RAD_Pacsys.yaml` (MOBO): 17
  supplies (10 steady, 7 troubled), ranges +-3 A (its documented trades came from 2.1-2.7 A
  steps), and the 7 troubled ones' readings as context variables.
- Context variables (`L:QPSnnn.READING`, read every step and modeled, never moved): the
  readings of troubled supplies that are also knobs, so the model sees what each supply did,
  not only what was asked, and a jump or dropout is not blamed on the other knobs. Range: the alarm nominal +- (tolerance + 2 A), rounded; a reading
  outside it widens it. Nine in the environment: `L:QPS112`, `114`, `233`, `302`, `305`,
  `406`, `407`, `413`, `417`.
- Size: a dozen or two dimensions at most (user, 2026-12-22): more needs longer runs for
  expected improvement to explore, but makes a solid, operational result likelier. Tank 4:
  24; trade-off: 24. How many steps either needs is untested.
- A supply in trouble is a knob too (user, 2026-12-22): the goal is to learn settings for
  the troubled supplies as well as the well-behaved ones, settings that recover good
  performance. Its reading is a context variable where its current can leave its setting
  (dropouts, jumps, steps, offsets); left out where the dimension would pass two dozen, for
  the quietest (Tank 4: `L:QPS407`, repaired; `L:QPS417`, a noisy readback only). Until
  2026-12-22 the templates moved only supplies with no recorded trouble lately. A separate template for
  a drifting supply (e-log #4) is not needed: operators knob it back to its nominal, which
  needs no search.

## The 400 MeV autosteer (2026-12-17)

The autosteer (page L8) moves `L:D72-74TMH/V` about once a minute to hold six
supercycle-averaged positions (`L:D73HPA`, `L:D73VPA`, `L:D74HPA`, `L:D74VPA`, `L:Q2HPA`,
`L:Q2VPA`) on its control file's targets (`G:MVFILE`; `V:MVAUTO` 1 = on). Two computed
observables, for `development/01_Linac_MEBT_Trims_MinAutosteerTrimLoad_Pacsys.yaml`:

- `AutosteerTrimLoad`: the worst trim's |reading - nominal| / tolerance (`setpoints`,
  `autosteer_trim_tol`; from the trims' alarm blocks: nominal -1.007, 0.713, 0.0006, 0, 1.62,
  -0.526 A, tolerance 2, 2, 2.9, 4, 2, 2 A). 1 = at an alarm limit.
- `AutosteerPositionError`: the worst position's |reading - target| / tolerance (`setpoints`,
  `autosteer_position_tol`; targets: control file 148; tolerances 0.5 mm are placeholders).

`settle_seconds` (default 0): a wait after each write, for loops that answer slowly.

Also added as readings: the autosteer's positions and status, the 400 MeV loss sums
`B:BLQ20` ... `B:BLQ160` ("Q16"), `B:BLMV10`, `B:BLMV20`, `B:BLDEB0`, `B:BLLAM0`, and
`B:BEFF1D`, `G:400EFF`.

## Tied settings

`L:RFBPAN` (buncher phase, nominally for the decommissioned NTF beam) must be set with
`L:RFBPAH` for the buncher regulator to work (user, 2026-12-17: they used to be
independent). A write to either writes both (`TIED` in the environment, offset 0.0); both
in one request is refused. Operators kept `L:RFBPAN` 0.3-0.5 deg above `L:RFBPAH` (all 27
settled states, 2026-11-17 to 12-16; every `L:RFBPAN` write came within 2 minutes of an
`L:RFBPAH` write). Badger's RIL run on 2026-12-16 moved `L:RFBPAH` alone, leaving them
1.2 deg apart. Its range is `L:RFBPAH`'s (100-300 deg); Revert restores it.

## Auto-written settings (the write guard)

The environment refuses to write an auto-written setting unless the template's
`allow_auto_written` names it (the hardware owner's sign-off; user's choice 2026-12-17:
today's devices included). Twelve:

- Changed in at least half of the 2160 hours of the 90 days, by their own history: the
  end-of-Linac autosteer trims `L:D72TMH/V`, `L:D73TMH/V`, `L:D74TMH/V` (1598-1601 hours,
  about one change a minute, the autosteer's update rate). The next, `L:L7PADJ`, changed in
  401 hours (operators' knob bursts, 0.27 s apart); 255 settings in at most 24. Any share
  from 0.19 to 0.74 picks the same six.
- Named by the e-log as an autosteer's: also the 116 MeV autosteer's `L:D01TMH/V`,
  `L:D02TMH/V`, `L:D04TMH/V` (entry 295050, 2026-04-07; it skips D03). Not running in these
  90 days (no around-the-clock changes); guarded in case it is switched on.
- The 400 MeV line's autosteer is in the e-log, but its trims are not named, and none of the
  400 MeV settings changes around the clock.

Not used:
- The Booster's rule, `change_fraction` > 0.1. Computed on the 1 Hz history, which is the
  reading, it counts reading noise (median 0.86 over 316 settings) and flagged 267 of 320.
  The Booster table's flags for the shared devices (`L:RFBPAH`, `L:C7PHAS`, the 400 MeV
  trims) may be the same artifact and are not copied.
- The setting log (ACL `setting_log`, 30 days; columns `set_days`, `settings`): it misses
  the autosteer's writes (`L:D73TMV`: 201 settings there in 30 days, about 30,000 changes
  in its own history).

Templates: only `development/01_Linac_VerticalTrims_HoldOutputTrajectory_Pacsys.yaml` moves
autosteer trims (`L:D72-74TMV`); it now names them in `allow_auto_written` and says to switch
the autosteer off for the run, as operators did for BO trajectory tuning on 2025-06-27
(e-log 280573). The operations templates move none.

## Open

- Booster table: its ranges end 2026-11-19 and exclude today's `B:Q14`, `B:HTQ5`, and
  `B:HTMV2`; its `auto_written` flags on Linac-side devices are the artifact above (the
  Booster template's "logged setting changes on nearly every pulse" for `L:C7PHAS` too).
  Refresh it with the off-state and setting-log rules.
- The 400 MeV autosteer's trims: ask its keeper.
- `OFF_REL` (20 %), `MARGIN`, `MIN_REL`, the pairs' T: untested.
- `L:RFBPAN`'s offset: 0.0 (user) vs. the operators' 0.4 deg.
- Template ranges vs. alarm limits: rerun `scripts/alarm_room.py` after retunes (the room
  moves with the readings); RF-phase alarms during a run (above).
- Which drift-tube supplies share a wall breaker (their readings belong in the
  observables of a template that moves one of them): ask the Linac group.
