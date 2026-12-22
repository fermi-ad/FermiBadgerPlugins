# TODO

Open work, roughly in priority order. Session-by-session detail lives in
`docs/progress.md`; this file is just the list.

## December 2026

- [x] **Read-only banner; `console` role** (user, 2026-12-20). Both GUIs show a bold
  **NOSETTINGS - READ ONLY MODE** banner while `settings_role` is `nosettings`;
  `settings_role: console` writes with no DPM role (the principal's console class decides).
- [ ] **Try `settings_role: console` from an MCR console**: `ZZ_PacsysTesting` (scratch
  devices G:AMANDA, Z:CUBE_*), under safe-badger, including Revert. If DPM accepts it,
  the open role questions (`L:QPS4xx` in #3, the `B:` quads in #7) are moot.
- [ ] **Silent DPM servers** (2026-12-20): send the evidence (kept off the public repo, on
  gmpsai2 only) to the DPM/acsys-proxy maintainers. Meanwhile Badger probes before a process's first read
  and retries a write that timed out after 1 s. Check the write retry on the MCR (it needs a
  ticket); watch for "no answer within 1.0 s; sent again" in a run's output.
- [x] **`01_Linac_Pacsys`: broaden its devices** (user, 2026-12-16). Done
  2026-12-17: 320 settings and 481 readings from the ion sources to the 400 MeV
  line; `docs/linac-environment.md`. Shared devices take the Linac's newer logged ranges,
  not the Booster's (stale for 3), and not the Booster's `auto_written` flags (an artifact).
- [ ] **Tall `-L` mini window, fixed size** (2026-12-21): check on the MCR host (85 % of
  the bottom monitor, no growing; a long template scrolls in the Tuning tab).
- [ ] **Booster and MIRR tables: are their logged "settings" readings?** (found 2026-12-17)
  For Linac devices the logger's 1 Hz `.SETTING` history is the reading (setting history:
  ACL `logger_get L_NAME`, node Sets); 59 of 311 Linac settings lay outside their ranges
  until the Linac ranges were shifted by today's setting - reading offset. Compare live
  settings with `03_Booster_Pacsys` and `06_MIRR_*` ranges the same way.
- [ ] **Booster table refresh** (found 2026-12-17): its ranges end 2026-11-19 and exclude
  today's `B:Q14`, `B:HTQ5`, `B:HTMV2`; its `change_fraction` flags on Linac-side devices
  (`L:RFBPAH`, `L:C7PHAS`, 400 MeV trims) are one-LSB readback jitter, not loops (setting
  log: bursts from console pages). Apply the Linac's off-state and setting-log rules.
  (Since 2026-12-18 the cavity phases are pairs; the `L:L7PADJ` pair keeps the table's
  artifact flag until then.)
- [ ] **Write retry: re-send only when nothing was sent?** (user, 2026-12-21; possibly not
  needed). pacsys returns error -6 both when a write timed out in setup (message "Request
  timeout": nothing sent) and when `ApplySettings` went out with no reply ("Write outcome
  unknown after ApplySettings; not retried"). `write_with_retry` checks only the code, so
  it re-sends the second case too, which pacsys itself refuses to retry. Re-sending the same
  absolute value ends in the same state; the risk is a late first write landing after a
  later step's write, and the 1 s also covers each write's new connection and Kerberos
  handshake, so a slow server also gets the re-send. Possible fix: re-send at once only on
  "Request timeout"; on outcome unknown, read back `.SETTING` and re-send only if the value
  did not land. Untested: at which stage the silent servers stall (if before
  `ApplySettings`, the narrow retry alone covers them).
- [x] **`01_Linac_EnergyStabilization_Pacsys`: pair value from the wrong device** (found
  and fixed 2026-12-17, with `ZZ_Archetype_Pacsys` and the developer guide; bounds 0-360,
  tolerances tol3@1.0 and tol3@1.5): `get_variables` reads a pair's live reading (`L:C7PHAS`, ~163 deg) and Badger
  writes windows around it to the setting (`L:L7PADJ`, ~85): a 78 deg jump at the first
  write. Harmless while its template is `nosettings`. Fix: read the stored setting, as
  `01_Linac_Pacsys` does; its C7 tolerance 0.45 is below the noise (use 1.0).
- [x] **Booster templates' `L:C7PHAS`**: its setting moved nothing on 2026-12-16; the knob is
  `L:L7PADJ`. Done 2026-12-18: `03_Booster_Pacsys` offers cavity 7 and the debuncher only as
  pairs (`L:C7PHAS,L:L7PADJ,tol3@1.0`, `L:CDPHAS,L:LDPADJ,tol3@1.5`), and both Booster
  templates tune the cavity 7 pair.
- [x] **Pair settling** (user, 2026-12-18: expects very few reading events): `L:C7PHAS`
  follows `L:L7PADJ` within 0.1 s (one 15 Hz reading), so `tol3@1.0` settles in about 2 s;
  kept (`docs/linac-environment.md`).
- [x] **Linac template ranges vs. alarm limits** (RF experts' feedback, 2026-12-18):
  `L:RFQPAH` +-15 deg, `L:V5QSET` +-2 deg, `L:RFBPAH` as is; every other range narrowed to
  stay inside the alarm limits (`scripts/alarm_room.py`, `docs/linac-environment.md`).
- [ ] **RF-phase alarms during a run** (RF experts: "parameters need to be snoozed"): the
  `L:RFQPAH` and `L:RFBPAH` ranges exceed their alarm limits. Clarification pending (user)
  before anything is built. 2026-12-22 (user): the quads' alarms are likely to be bypassed or
  snoozed for a run, so their alarm windows no longer bound the DTL22 templates' ranges.
- [ ] **Remove the template-less environments** (user, 2026-12-18: later):
  `01_Linac_AutoSteerRestore_Pacsys`, `01_Linac_MinD7LMSM_using_Tank5Phase_Pacsys`,
  `09_DeliveryRing_Muon_PID_tune_Pacsys`, `99_Sim_Linac_Energy_Opt`, `99_Sim_sphere_3d`
  (and their parts of `tests/env_fixes_test.py`).
- [ ] **Normalized loss objectives** (user, 2026-12-22, for the future): objective options
  for a loss reading divided by the expected loss for the beam on that event, so a loss
  stays comparable when the beam changes mid-run, rather than the optimizer chasing
  intensity.
  - The denominator: not a single reading (user: `L:D7TOR` is not a good one), but a
    function fitted to the turns per clock event (Booster `G:TURNnn`), beam current, event
    and rep rates, pulse length, and so on.
  - It exists (answer from the "distilled and differentiable simulation" session,
    2026-12-22): fitted linear coefficients in fermi-ad/norns, `prototypes/coach/menu.yaml`
    (`beam_load`, `expected`, `expected_by_event`), applied by `compare()` and
    `compare_event()` in `prototypes/coach/coach.py`; method in
    `docs/evaluations/linac-loss-vs-turns.md`. Plain Python and YAML, no torch. The
    nornsCoachBayes session fitted it and owns it.
    - Beam load: pulses with beam (`L:D7TOR` > 5 mA on each pulse), each tagged with the
      TCLK event fired within 10 ms of it (13-17, 19, 1C, 1D), and that event's turns
      setting `G:TURN<event>`.
    - Linac loss sums (`L:TK4RAD`, `L:TUNRAD`, integrating monitors): level = base +
      per_unit x turns per second over all events, per minute. Ready to try. Fitted
      2026-11-20 to 12-19, after the Tank 4 quad loss: refit after any hardware change.
      Valid over 22 to 248 turns/s.
    - Per-pulse readings (`G:LINEFF`, Booster BLMs, a D-line sum): level = level0 +
      per_turn x turns + per_mA x (I - 21 mA), from the same pulse. Booster fits
      provisional (9 days of data), some with negative intercepts: divide by the
      beam-dependent part only, or subtract the expected level and scale by `misfit` (what
      the coach does). Valid over about 9 to 17 turns.
    - Each fit has a `misfit` (spread about the fit, in the monitor's units), and two levels:
      "typical" (median) and "attainable" (best tenth). The intercept includes the no-beam
      pedestal.
    - When to pause: the coach calls a minute unknown when no pulse exceeds 5 mA, when more
      than 2 % of beam pulses have no turns setting, or below 22 turns/s. It compares only
      over at least 3 steady minutes (load step < 5 %). Both constants are untested.
    - For Badger: about ten lines to read the YAML; the cost is reading the inputs (the
      event tag, the turns setting, and `L:D7TOR` for each pulse).
  - Denominator too small (little or no beam): pause the run, or break a constraint, so
    the optimizer neither divides by almost nothing nor learns from such points.
  - Badger already evaluates formula objectives (`badger/formula.py`, a template's
    `formulas`); a fitted function would more likely be an environment observable. Missing:
    choosing a normalized loss in the objective picker.
  - Same event: the loss and the inputs to the function must be read on the same pulse or
    cycle (`sample_events`, `average_events`).
  - Baselines: subtract the loss's no-beam reading first (`w_sumsq_zero`,
    `worst_loss_scale`), then divide.
- [ ] **Bypass the variables' alarms for a run, from the variables window** (user, 2026-12-22).
  When a variable's range could take it past its alarm limits, offer to bypass those alarms.
  Before anything is bypassed, a confirmation window lists every variable to be bypassed,
  each with a checkbox; unchecking one leaves its alarm active.
  - First learn whether Badger can do this. pacsys 0.3.0 can: `pacsys.alarm_block.AnalogAlarm`
    reads a device's analog alarm block (`.ANALOG@I`: limits, bypass flag), and
    `AnalogAlarm.modify(device)` writes it back with `bypass = True` (a write to
    `.ANALOG{...}.RAW`), the same way for `DigitalAlarm`. Unknown: whether the settings
    role (`ril_tuning`, or `console`) may write alarm blocks; whether operations wants
    Badger to bypass alarms at all, or prefers that operators bypass them from a console
    (the alarm system may keep its own record of who bypassed what); and whether to
    snooze instead of bypass, if ACNET has a snooze.
  - Which variables: any whose range (window, or hard limits) reaches past the alarm
    minimum or maximum. The alarm limits are read when the template loads (see
    **Variable ranges from alarm limits** below; `FakeBackend.set_analog_alarm` for tests).
  - Undo: record each alarm's bypass state before the run, and restore it at the end of
    the run, on Revert, and in safe-badger's crash restore (`settings_snapshot.py`), so an
    alarm is never left bypassed. Show which alarms Badger has bypassed while a run is going.
  - Related: **RF-phase alarms during a run** (above): the experts asked for
    `L:RFQPAH`/`L:RFBPAH` to be snoozed; the DTL22 quads' alarms are to be bypassed.
- [ ] **Clip ranges at alarm limits** (idea, 2026-12-18): clip each side of a variable's
  range at its alarm limits, since the live setting at load need not sit at nominal. Needs
  new functionality (alarm limits read at load); not started.
- [ ] **`L:RFBPAN` offset**: 0.0 (user's "same value") vs. the operators' 0.4 deg; ask the
  buncher regulator's owner.
- [ ] **400 MeV autosteer's trims**: not named in the e-log; ask its keeper, then add them to
  `AUTO_WRITTEN` in `scripts/make_linac_devices.py`.
- [x] `01_Linac_QuadTuning_Pacsys` README and the `01_Linac_SCLQuads_and_Tank5Quads_MinLosses_Pacsys`
  template description had the quad labels swapped (2026-12-16, by ACNET descriptions):
  `L:Q01`-`L:Q44` are high-energy module quads ("M0 Q1 PEAK CURRENT" ... "M4 Q4"),
  `L:QPS501`-`L:QPS513` drift-tube Tank 5 quad supplies ("TK5 QPS 01 - DTL 1" ...).

### Linac tuning templates from the e-log (2026-12-16)

Source: the Linac and PreAcc logs, two years to 2026-12-16 (5,336 entries; read-only
queries, keyword filters applied client-side; numbers in brackets are entry IDs). Still to
read before building each template: **the entries' comments, and their attached images**
(screenshots of the actual settings changes, e.g. the Tank 4 quad changes in 308101), the
Operations log, and entries older than two years (e.g. when the Tank 5 quad broke). In
order of the user's priority: #3 first, after the enlarged Linac environment above.

- [ ] **#3 Tank 4 quads after the DTL22 short** (first). Drafted 2026-12-17, enlarged
  2026-12-22 (user: almost any quad in the line, and the few steering trims, may be called on
  to compensate; a dozen or two dimensions at most):
  `development/01_Linac_Tank4_5Quads_Trims_Phase_MinTK4RAD_Pacsys.yaml`, the operators'
  saved version of 2026-12-22 (user's choice): 19 knobs (Tank 4 `L:QPS404`-`417`, troubled
  supplies included: user, the goal is settings for all of them that recover good
  performance; trims `L:HT4IN`, `L:VT4IN`, `L:HT5IN`, `L:VT5IN`; `L:V5QSET`), no context
  variables, 5 s wait, `L:D7TOR` within about 2.1 mA (4.25). Tank 5 `L:QPS501`-`503`
  dropped. Ranges +-4 A on the quads (alarms to be bypassed or snoozed).
  Next: the settings role for `L:QPS4xx`, `L:QPS5xx`, and the trims (or the `console`
  trial), the Linac group on `L:QPS412` as a knob and on which supplies share a wall
  breaker, then a machine trial (a long run: 19 dimensions; first runs 2026-12-22). Background, faults, and
  coupling: `docs/linac-environment.md` ("Drift-tube quad supplies"). `L:QPS412` ("TK4 QPS
  12 - DTL 21,22") tripped 2026-11-18; DTL22 was found shorted and bypassed 2026-11-19, so
  the supply drives DTL21 alone. The experts retuned the nearby quads and `L:V5QSET` to
  about 25 mA out (308101) and must iterate as rep rate and pulse length rise, since
  `L:TK4RAD` integrates; rechecked after collimator moves (308849, 309687). Also: the log
  says a Tank 5 quad is still broken (307428; which one, and since when, not found in two
  years of Linac/PreAcc entries).
- [ ] **#1 400 MeV autosteer trims out of range or in alarm** (a standing request, user
  2026-12-17). Drafted 2026-12-17: `development/01_Linac_MEBT_Trims_MinAutosteerTrimLoad_Pacsys.yaml`
  (objective `AutosteerTrimLoad`, constraint `AutosteerPositionError`, `settle_seconds` 90;
  position tolerances are placeholders: ask the autosteer's keeper). (`L:D73TMV`, `L:D74TMH`): ops
  re-center them with the last MEBT trims as a lever arm, about 12 times in two years
  (270767, 279939, 280345, 285341, 285513, 288327, 297623, 302427, 302991, 310044).
  Knobs: MEBT trims `L:MDQ2V`, `L:MDQ1V`, `L:MDQ1H`, `L:MUQ1V`. Objective: the autosteer
  trims toward mid-range (or the `L:D74VPA` position), with `L:D7TOR`, efficiency, and
  `L:TK4RAD`/`L:TUNRAD` held. All devices are in `01_Linac_Pacsys`; the
  autosteer trims must be read only there while the autosteer loop runs. Example the user
  pointed to, 310044 (2026-12-14): the Linac autotune drove `L:D73TMV` low into alarm;
  restoring an earlier control file did not hold, so ops moved the upstream MEBT V trims
  (attached L48 screenshot "changes": `L:MUQ1V` -3.146 to -3.165 A, `L:MUQ2V` 0.977 to
  1.036 A) to lower the `L:D74VPA` position; `L:D74TMV` then regulated at a reasonable
  value and output rose, but so did `L:TK4RAD`, 400 MeV losses, and `B:BLMV10` (alarming);
  a comment adds that MV1 losses fell only with lower intensity (BNB cut to 11 turns on
  $1D). Its predecessor 310030 (2026-12-13) reverted MEBT trim changes for 400 MeV losses
  and used the downstream MEBT doublet mult for MV1 losses. So the constraints should
  include the 400 MeV line losses (`B:BLMV10`, MV1), not only the Linac's.
- [ ] **#2 Loss rebalancing with the MEBT doublets and trims.** Drafted 2026-12-17:
  `development/01_Linac_MEBT_and_Phases_MinLosses_Pacsys.yaml` (`W_SumLosses` over the eight high-energy
  monitors of 294304). One knob trades `L:TUNRAD`
  vs. `L:TK1RAD` vs. `L:TK4RAD` vs. `L:D72LM` (275756, 276811, 277383, 288334, ...); the
  experts asked to move losses off the high-energy Linac (KRF section; `L:D13LM`,
  `L:D21LM`, `L:D32LM`, `L:D41LM`) onto the low-energy side (287984, 294304). Knobs: MEBT
  quad doublets and trims, RFQ and buncher phases. Objective: high-energy losses, with
  low-energy losses capped and `L:D7TOR` held. The existing loss template minimizes
  `L:TK4RAD` alone.
- [x] **#4 Drifting or regulation-faulty low-energy quad supplies** (2026-12-22): no
  template of its own (operators knob a drifting supply back to its nominal; nothing to
  search). Instead, the troubled supplies near a template's knobs are read as context
  variables (`L:QPSnnn.READING`; nine in `01_Linac_Pacsys`), so a jump during a run is
  modeled: 7 in
  `development/01_Linac_DTLQuads_Tradeoff_TUNRAD_vs_TK4RAD_Pacsys.yaml` (ranges +-3 A
  there). Untested on the machine: whether the model uses them (length scales). E-log
  record of the faults (2026-10 to 12: shared wall breakers, `L:QPS406`-`409` tied to
  `L:QPS407`, heat, regulation cards): `docs/linac-environment.md`.
- [ ] **#5 Retune after intensity cuts with the 750 keV collimator** (`L:750COL`). Drafted
  2026-12-17: `development/01_Linac_RIL_and_Tank5Phase_MinTUNRAD_Pacsys.yaml`. Each cut
  is followed by a retune for more beam, and the trajectory "hopscotches" off center
  (308537, 308849, 309687). Knobs: the RIL plus Tank 4 quads. Objective: losses with
  `L:D7TOR` held at a target (a `-SETPOINT` constraint), not maximized: a variant of the
  RIL template.
- [ ] **#6 Trajectory centering in the drift-tube Linac**: the FORMA app (Python
  Application Platform) oscillates `L:Q01` and records the rms of the downstream BPMs at
  several `L:MDQ2H` settings (309687). Knob: `L:MDQ2H`, perhaps more trims. Objective: that
  rms. Each point takes minutes. Overlaps the automated quad-centering study program
  (3- and 5-bumps, ORM; 290554 to 309130): ask its authors first.
- [ ] **#7 400 MeV line quads for "Q16" losses**: `B:Q3`, `B:Q5` scanned and left changed
  (289331, 292032). The Q16 loss device is `B:BLQ160` ("BLM Sum Q16 Event 10"). Drafted
  2026-12-17: `development/01_Linac_400MeVQuads_MinQ16Losses_Pacsys.yaml`; settings role for B: quads
  unconfirmed. Overlaps
  `03_Booster_Pacsys`.

## Editing parameters without braces and commas (plan agreed 2026-10-23)

Environment parameters holding a mapping arrive in the editor as a plain dict,
without the class's type hints, so each is one line of YAML text.

- [x] **v1: check as you type** (`badger-1.6.0-param-validation.patch`, main):
  red mark + reason, Go refused while any is bad.
- [x] **Table editor** (`badger-1.6.0-param-table-editor.patch`, main,
  2026-10-23): an **Edit...** button inside each mapping field opens a
  Name/Value table (Add/Remove rows, values checked against the kinds the
  template used, names completing from the environment's variables,
  observables and `-SETPOINT` readings). Value kinds come from the template's
  own values, not the class's declared types: the editor still gets a plain
  dict. The line keeps the YAML text (what is saved), so templates are
  unchanged and it can still be typed into.
  - [ ] Try on the MCR host with the RIL template (`w_sumsq`, `setpoints`,
    `BulkPS_Limit`, `mults`).
- [x] **Mults and bulk supplies** (2026-10-23, user's design): each is now ONE
  nested parameter, `mults: {name: {step, members: {device: scale}}}` and
  `supplies: {group: {limit, devices: [...]}}` (replacing `mults` +
  `mult_step_size` and `supply_groups` + `supply_limits`; both RIL
  templates migrated, old form rejected by validation). Edit... opens one
  dialog per parameter: step size or limit plus members from device
  pulldowns. Existing mults/supplies only: a new one also needs a
  `mult:<name>` variable or `BulkPS_<group>` observable in the class.
- [x] **Bulk power supplies renamed and split limits** (2026-10-23): parameter
  `supplies` -> `BulkPS_Limit`, observables `SumAbs_<group>` -> `BulkPS_<group>`.
  A supply can instead limit the sum of +I and the magnitude of the sum of -I
  separately (`positive`/`negative`; observables `_Pos`/`_Neg`); RIL source A
  uses that at 8 A each, constrained < 8 in both RIL templates.

## Upstream

- [ ] **Heteroskedastic noise testbed** (2026-10-25; on main since the 2026-10-28 merge):
  `ZZ_PacsysTesting_Heteroskedastic` + `development/ZZ_PacsysTesting_Heteroskedastic.yaml`
  + `scripts/heteroskd_recovery.py` + `tests/heteroskd_noise_test.py` (offline).
  Live run 2026-10-25 (`scripts/heteroskd_live_run.py distance`, 40 points,
  devices restored): heteroskedastic GP median |log10 error| 0.038, log corr
  0.985; standard GP 0.182, -0.53. Proportional and bump live too (log).
  Open: quiet regions overstated ~x2, not by the floor (test by varying
  n_samples and the number of points). GUI run + Continue with a widened
  range scored from the archive (log): widening raises the model floor.
  Next: a test of the Xopt PR's
  `train_Yvar` site (several objectives with `_var`).
  Found: Xopt's heteroskedastic GP floors noise at ~1e-4 of the objective's
  variance (README).

- [ ] **Xopt PR: copy DataFrame selections before `torch.tensor`** (the
  `xopt-3.2.2-negative-strides.patch`, plus a sixth site, `train_Yvar`).
  Branch `fix-negative-strides` on github.com/jasonstjohn/Xopt (worktree
  `../Xopt-negative-strides`), cut from upstream main d48ec24b, with a test in
  `test_turbo.py`. Tested 2026-10-25: fork CI all green (Lint; Tests on
  ubuntu 3.11-3.14, macOS, Windows; Test Notebooks); full suite locally on
  upstream main vs branch in one env (botorch 0.17.2): no new failures (4
  torch-compile tests fail on both, on this Mac). Not opened yet: user wants
  more testing first. Once released, drop the local patch.
- [x] Badger PR: the docs window's Back button: **xopt-org/Badger#298**
  (opened 2026-10-28; branch `docs-back-button` on jasonstjohn/Badger, clone
  `../Badger-docs-back`; fork CI green, its test ran). Once merged and
  released, drop `badger-1.6.0-docs-back-button.patch`.
- [ ] Badger PR: `badger/tests/utils.get_current_vars` returned `list(dict.values())` in
  the environment's order, zipped with `vocs.variable_names` by the run monitor: the Apply
  Solution dialog mispaired values, and Reset wrote each variable another's starting value
  (user saw "crazy" differences, 2026-11-24). Local fix `badger-1.6.0-current-vars-order.patch`.
- [ ] Badger: `_compose_routine` resets TuRBO state only for the short
  controller names (the repo's `badger-1.6.0-turbo-state-reset.patch`); worth a
  Badger PR too.

## Docs

- [x] The action bar's "?" in `-mini` shows this repo's own page,
  `docs/guides/minimode.md` (2026-10-28; the plugin-docs patch prefers
  `docs/guides/<name>.md` over Badger's guide). The full GUI's "?"
  (`gui-usage`) still shows Badger's; a page from this repo can follow the same way.
- [ ] Upstream Badger's expected-improvement guide gives `max_travel_distances`
  in absolute units; Xopt 3.2.2 treats it as a fraction of each range. The repo's page
  says so; worth reporting upstream.

## Environment bugs found while writing their docs (2026-10-23) — fixed 2026-10-28

- [x] `09_DeliveryRing_Muon_PID_tune_*`: Acsys twin's syntax error (import
  failed); `DR_SDF_calc` checked for `'DR_SDF'` so the spill arrays were never
  read; a spill starting at sample 0 sliced from the end.
- [x] `01_Linac_AutoSteerRestore_*`: `VTrajError_SumSqBPM_calc` hit an undefined
  name; `W_SumLosses` was never computed (the name was removed, then tested);
  repeated `setpoints` keys.
- [x] `01_Linac_MinD7LMSM_using_Tank5Phase_*`: brought up to date with the
  interfaces (`get_settings`, `get_values` with `sample_events`, bare names to
  `set_values`); parameter `sample_event` became `sample_events`.
- All three, both twins: the caller's list of names is left alone and only the
  requested names come back. `tests/env_fixes_test.py` (stub interface).
- [x] Found 2026-11-04 by the new `tests/env_smoke_test.py`: `01_Linac_Pacsys`
  never computed `W_SumLosses` (removed, then tested, as AutoSteerRestore had);
  `01_Linac_QuadTuning_Pacsys` always computed it, so any read without it raised
  KeyError. Both also changed the caller's list and returned the inputs. Fixed.

## safe-badger: revert and crash safety (built 2026-10-21 on main; `docs/safe-badger.md`)

Startup snapshot of every writable device (at template load and at Go), a
Revert button and Keep/Revert on close in both GUIs, and `pixi run safe-badger
mini|g`: a launcher that restores automatically if Badger
exits undecided. Offline tests pass (`settings_snapshot_test.py`,
`settings_snapshot_gui_test.py`, FakeBackend).

- [x] **Machine tests on gmpsai2: all pass** (2026-10-26/27, ZZ_PacsysTesting,
  `safe-badger mini`): Close → Keep / Revert; Ctrl-C (passes through pixi;
  launcher restores); `kill -9` on the GUI, idle and mid-run (with the worker
  patch: workers gone, devices restored); `kill -9` on the idle launcher (the
  documented limit: Badger carries on, snapshot `*.stale` at next start);
  SIGHUP to the launcher (restored); no Kerberos ticket (a `kdestroy` in
  another terminal leaves the launcher's own ticket; with none in its own
  terminal the run cannot write at all). Full offline suite passes there.
- [x] **Operator launch line requested** (2026-10-28, the user):
  `cd <repo> && pixi run safe-badger mini -t 01_Linac_RIL_MaxOutputCurrent.yaml`
  (replaces `pixi run badger -mini -cf config.local.yaml -t ...`).
- [ ] Machine test: an ssh connection with X forwarding dropping mid-run (the way
  operators connect): expect Badger to exit, the launcher to restore, and the
  log to say so. Each part already passed (SIGHUP, GUI killed mid-run).
- [x] **Revert dialog: a percent-difference column** (user, 2026-11-24; done the same day):
  beside Now and Startup, the change reverting would make, 100 (startup - now) / |now| (a
  dash when now is 0), in `settings_snapshot.format_changes`; the same table (user: in
  every before/after confirmation) in the run monitor's Apply Solution, Reset, and Load
  Checkpoint (`badger-1.6.0-change-tables.patch`; `tests/change_tables_test.py`).
- [x] **Constraints already broken at Go; revert after a run stops on an error** (user,
  2026-12-17, after three RIL runs "crashed" on the MCR 2026-12-16: `No feasible points found
  in the data`, L:TK4RAD 56-58 against < 50 before anything moved, each stop leaving the RIL at
  its last random point; `docs/log.md` 2026-12-17). `badger-1.6.0-constraints-at-go.patch`,
  `tests/constraints_at_go_gui_test.py`: Go lists each broken constraint (reading, limit) with
  a proposed limit (reading + 10 %), editable, or untick it for this run, or cancel; a run that
  stops on an error offers Revert (default) / Keep to the run's start.
  - [ ] On the MCR: an RIL run with a constraint already broken (the dialog, the new limit in
    the run's archive) and one stopped on an error (the Revert offer; the devices back).
  - [ ] L:TK4RAD < 50 in `01_Linac_RIL_MaxOutputCurrent.yaml`: the monitor drifts by 10 within an hour
    with the RIL unchanged (48 to 58 on 2026-12-16); a different fixed limit, or none, is the
    template owner's call.
  - [x] `worker_stops_without_gui_test` fails on gmpsai2, with or without this patch (the run
    gets no point in its 12 s: `data: null` in the archive's `.tmp`); `pixi run test` on main
    2026-12-18, 45 of 47 with a stale `01_Linac_RIL_tuning_Pacsys/__pycache__` (the rename
    leaves the ignored folder behind; delete it), 46 of 47 without.
    Fixed 2026-12-20: the forked worker hung on an import lock (`badger-1.6.0-spawn-workers.patch`;
    `docs/log.md`). Confirmed on gmpsai2: `pixi run test` 48 of 48 (worker_stops 27 s).
- Never `pkill -f badger` (or `pgrep -f badger | kill -9`): it also hits the
  launcher, and a SIGKILLed launcher can't restore. `pixi run safe-badger pids`
  says which PID is which.
- [x] Maximum age for the *automatic* restore: 2 h from the first template load
  (decided 2026-10-21; sessions normally last under 30 min, 2 h leaves room
  for slow applications). Past it the snapshot becomes `*.expired`, not
  restored. Reminder up front: status bar after each template load, and
  safe-badger's start-up message.
- Not covered, by design for now: supply-limit group sums aren't rechecked on
  restore (it writes back a previously live state); an environment switched
  without loading a template isn't snapshotted; if the launcher itself is
  SIGKILLed or the host dies, the next launch flags the snapshot `*.stale`
  rather than restoring it.
- Note: the dev Mac reaches ACNET (VPN + Kerberos), so a real `pixi run safe-badger mini`
  / `restore` there writes to real devices. 2026-10-21 a smoke test wrote
  Z:CUBE_X 1.0 → 5.0; restored to 1.0 straight away.

## Production migration (plan: `~/.claude/plans/it-s-time-to-move-peppy-sky.md`)

- [ ] Constraints also listed as observables (e.g. L:D7TOR, L:D7LMSM in the loss-objective
  RIL template): redundant like the objective was? User: needs more thought (2026-11-25).
- [x] (user: done, 2026-12-01) **On gmpsai2 (2026-11-30):** `git pull && pixi install` for nafflib (amplitude
  detuning in `99_Sim_TuneChromaProgram`; pushed through bab2648).
- [x] (user: done, 2026-11-25) **On gmpsai2 again:** `git pull && pixi run setup -- --yes` for f113503 (Reset and
  Apply Solution mispaired values: `badger-1.6.0-current-vars-order`) and 5761a2b (the
  percent-change tables: `badger-1.6.0-change-tables`). Until then, avoid Reset
  environment in the RIL templates (it can write each variable another's starting
  value); safe-badger's Revert is unaffected.
- [x] (user: up to date, 2026-11-24, through 85c9915: the L:RFQPAH limit and the mini
  GUI's Context header fix included; `config.local.yaml` kept, synced to the per-user
  config) **On gmpsai2:** `git pull && pixi run setup -- --yes` for the patches since the
  last pull there (51aebab): risk tolerance (f5ad771), noise shapes (d0a8b73; skew-t
  added in cd02b16), the Context column (98f51a8; read-only `.READING` context variables,
  ranges that widen, 9fedf98). The pull also brings the Booster-wide environment
  (d5cb46d) and the RIL templates with source A's context variables ticked.
- [x] (user reported `pixi install` done, 2026-11-17) **On gmpsai2 after the Acsys retirement (2026-11-04):** `git pull && pixi install
  && pixi run setup -- --yes` (the lock changed: acsys gone; grpcio 1.84.0→1.85.1,
  anyio, cython, pyasn1 minor bumps). Then one read-only template load to exercise
  pacsys on the new grpcio. Leftover `_Acsys/__pycache__` folders are harmless
  (Badger lists only folders with an `__init__.py`); `rm -rf` them if wanted.

Decided 2026-10-20, order swapped same day: pixi first (fully landed),
Pacsys after. Both are dual-run cutovers — old path stays live alongside
the new one until the new one is verified on hardware, then the old one
retires. The external operator launcher shortcut is out of scope to edit;
each cutover below hands over the exact command line for whoever maintains
it to paste in.

### Environment and setup — do first

- [x] **Make pixi the default environment manager** (decided 2026-10-08,
  built 2026-10-20). `pixi.toml`: the default environment includes `acsys`
  from the FNAL index (matches the MCR host, which always has FNAL network);
  an `offsite` environment (`pixi install -e offsite` / `./bootstrap.sh
  --offsite`) drops it for off-network dev work — swapped same day from the
  original default-is-offsite layout once the MCR host turned out to need
  the flag-free command. Committed `pixi.lock` for osx-arm64 and linux-64;
  patches/config/verify wired as `pixi run setup` (`pixi_setup.sh`); a
  `bootstrap.sh` that installs pixi if missing and runs install + setup;
  swapped the `conda run -n FermiBadger_env` references in test docstrings,
  `patches/README.md`, `README.md`, `CLAUDE.md`, `HANDOFF.md`, `Dockerfile`
  to `pixi run ...`; `setup.sh` and `environment.yml` kept as the legacy
  conda path per the dual-run decision, clearly marked as such. Verified
  locally: both `default` and `offsite` environments resolve and install,
  patches apply, `config.local.yaml` generates, the plugin is discoverable,
  and the existing offline test suite (`mults_test.py`, `pacsys_drf_lint_test.py`,
  `pacsys_interface_test.py`, `periodic_phase_test.py`, `supply_limits_test.py`,
  `template_lint_test.py`, `VA_plugin_smoke_test.py`) passes under
  `pixi run python tests/...py`.
  - [x] MCR host confirmed reachable: `./bootstrap.sh` ran there
    successfully (conda-forge/PyPI/FNAL index all reachable, pixi cache
    writable).
  - **Gotcha found on the MCR host:** the pixi installer's `export PATH=...`
    only lands in the shell that ran it, and a headless/login session
    doesn't source `~/.bashrc` the way an interactive one does, so `pixi`
    wasn't found in the session that matters. Fixed with
    `sudo ln -s ~/.pixi/bin/pixi /usr/local/bin/pixi` (a system-PATH
    directory, not a shell-rc one) rather than relying on PATH exports or
    aliases, neither of which a headless session picks up.
  - **Gotcha found testing the RIL template under `-mini` on the MCR host:**
    `pixi.toml` didn't pin `pydantic`, so pixi resolved conda-forge's
    current release (2.14.1) instead of the conda env's months-old cached
    one (2.13.5) — and `pydantic_editor-badger-1.6.0-dict-subtypes.patch`'s
    fix is version-sensitive, so 2.14.1 reintroduced "Dict type must have
    subtypes". Fixed by pinning `pydantic = "2.13.5.*"` in `pixi.toml`;
    re-verified (offline tests, headless `-mini` repro of
    `select_env`→`load_template_yaml`→`compose_vocs` on the production
    template). Noted but not fixed: three unrelated upstream `badger-opt`
    files also differ between the two installs (conda-forge can rebuild a
    noarch package's source without a version bump) — no evidence yet
    that matters; an exact-build pin is the fallback if it ever does.
  - [x] **pixi is the norm** (2026-10-23, user's decision): README's
    Quick Start and Troubleshooting no longer mention conda; one
    "Legacy conda path (frozen 2026-10-23)" paragraph remains. `setup.sh`,
    `environment.yml` and `tests/test-quick-start-conda.sh` are marked
    frozen: kept, unmaintained, no new patches. The planned conda-vs-pixi
    dual run was skipped.
  - [x] Operator shortcut on the MCR host -> `cd <repo> && pixi run
    safe-badger mini -t 01_Linac_RIL_MaxOutputCurrent.yaml`: requested 2026-10-28.
  - [ ] Then retire `FermiBadger_env` on the MCR host by hand
    (`conda env remove -n FermiBadger_env`), and later decide whether to
    delete the frozen conda files from the repo.
- [ ] Offer the three-line turbo.py fix in `patches/xopt-3.2.2-turbo-serialization.patch`
  upstream to xopt-org/Xopt.

### Pacsys interface (needs the machine) — after pixi lands

- [x] **Per-user Badger config staleness fixed at the root**: `pixi_setup.sh`
  and `setup.sh` now sync `config.local.yaml`'s paths into Badger's own
  per-user settings file too (`~/.config/config.yaml` on Linux,
  `~/Library/Application Support/Badger/config.yaml` on macOS) every time
  setup runs — some code paths (the "Go" run subprocess) read that file
  instead of `-cf config.local.yaml`, and a stale one caused a same-machine
  "file not found" failure here. No manual per-host check needed anymore:
  running setup (which the MCR host does anyway on a fresh clone/rebuild)
  keeps it in sync automatically. See docs/log.md 2026-10-20.
- [x] Live check with `development/ZZ_PacsysTesting.yaml`: ran to
  completion (dev machine, VPN); no readback warning reported. Hit and
  fixed two unrelated pre-existing bugs along the way (stale per-user
  config above, and `Picker.setText` on stop — see docs/log.md).
- [x] **Cutover (decided and done 2026-10-28):** Pacsys is vetted as well as it can be
  (live testing-role checks, the safe-badger machine tests); the planned
  multi-shift Acsys/Pacsys dual run is dropped. Every real-world tuning
  template switches to its `_Pacsys` environment; `_Acsys` environments stay
  in the repo (off-site/sim use) but no template uses them. Done: the
  operators' `01_Linac_RIL_MaxOutputCurrent.yaml` (same filename) and the three
  development templates (renamed `..._Pacsys.yaml`); each twin checked to
  accept every template parameter and name, with identical variables, hard
  limits and observables. `tests/template_lint_test.py` guards it (a template naming a deleted
  environment fails).
- Follow-ups after the cutover, on the machine:
  - [ ] `average_events: {default: 3}` on RIL: each evaluation ~3 cycles
    slower, smoother objectives.
  - [ ] Pick an array device for a first `|rms` observable.
  - [ ] Mults check on the testing role: both quads of a pair move by
    coefficient × step × steps, `MultOOB` stays 0.

## Simulation speed and new environments (2026-11)

- [x] **Booster-wide environment `03_Booster_Pacsys`** (2026-11-19,
  `docs/booster-environment.md`): 440 settings (402 with ranges: 94 from 90 days of
  logged settings, 308 from database limits), 503 readings, from ad-tools, the logbook,
  and the data logger; replaces the injection draft (deleted; its template re-pointed).
- [ ] **Booster, for the hardware owners:** how Badger writes interact with the loops
  that also write the 50 `auto_written` settings (`B:VIMIN` autotune, `L:C7PHAS` on
  nearly every pulse, 400 MeV trims, extraction kickers, gamma-t, ...): each stays
  refused until named in `allow_auto_written`. Also: what the ring magnets' base-device
  settings do; `L:C7PHAS`'s second state near 316 degrees. (`L:C7PHAS` vs `L:L7PADJ`:
  the setpoint, as a pair, 2026-12-18.)
- [ ] **Booster noise profiles per cycle type:** tag logged readings by cycle
  (`scripts/event_tag.py`; validated on `B:BLMS13`, not on `B:CHG0`), then profile the
  constraint candidates (BLMs, `B:BEFFnn`).
- [x] **Exogenous (contextual) variables in Badger**: done 2026-11-20, the Context column
  (`badger-1.6.0-context-variables.patch`, `docs/plans/context-variables.md`). Was: (user, 2026-11-20; after the RIL
  source-context study, `scripts/ril_context_study.py`, `scripts/ril_context_gp.py`):
  Xopt 3.2.2 has `ContextualVariable` in the VOCS (Bayesian generators support it; the
  evaluator returns its measured value, the GP takes it as an input, and the acquisition
  holds it at its last value: `_apply_fixed_features_and_contextual_variables`;
  `xopt/tests/generators/bayesian/test_contextual_bo.py`). Badger needs a way to mark a
  variable exogenous (a GUI column), compose it as a `ContextualVariable`, never write
  it, and have the environment return its reading. Candidates: the L48 source
  parameters, Booster turns, if the study finds they change the knobs' response.
- [ ] **RIL: source parameters as context variables** (user, 2026-11-24): only the
  conclusively important ones, Context checked in the RIL templates, ranges from the last
  months' logged values with beam on.
  - [x] Mechanism (2026-11-24): a `.READING` variable in the RIL environment is read as a
    reading (`L:AEXTSV.SETTING` reads about 0) and refused on write; safe-badger skips it.
    Context variables: no outside-limits warning, never recentered, and a reading outside
    the range widens it (user), at load, at Go, and each step (`docs/plans/context-variables.md`).
  - [x] Selection (`scripts/ril_context_study.py --select`): none passed (best: `L:AARCI`
    for `L:D7TOR`, better in 10 of 14 held-out weeks; 13 needed). The list is empty.
  - [x] User's call (2026-11-24): at least 3 of 14 weeks, top 3 or 4. Taken: `ARCI`,
    `SRCI`, `EXTV` for `L:D7TOR` (the 4th, `LCC`, gains R2 0.001); `EXTV`'s chance of being
    a fluke 0.02 alone, at most 0.34 as the best of 21. Added as `L:A/B...READING` context
    variables, ticked (source A) in the four RIL templates.
  - [x] On the machine, loading (user, 2026-11-24): the context variables read fine.
  - [ ] On the machine, a run: does the GP use them (length scales), and does the mini
    GUI's Context header read clearly now (fixed in 85c9915)?
  - [ ] A designed test on the machine would settle it: one knob scanned at two source states.
- [ ] **Source A and Source B versions of the RIL templates** (user, 2026-11-24), and of
  any Linac template that uses or consults ion-source devices. Today: the four RIL
  templates (`01_Linac_RIL_MaxOutputCurrent.yaml`, `01_Linac_RIL_MinTK4RAD.yaml`,
  `development/01_Linac_RIL_MaxLinacEfficiency_Pacsys.yaml`,
  `development/01_Linac_RIL_Tradeoff_OutputCurrent_vs_TUNRAD_Pacsys.yaml`) tune source A's
  trims and solenoid; source B has its own (`L:BTRM*`, `L:BSOL`) and its own source
  parameters (context variables). `development/ZZ_Archetype_Pacsys.yaml` also names
  source devices (a teaching example; probably exempt).
- [x] **Main Injector and Recycler environments** (user, 2026-11-30: device names from
  ad-lattices; tuning tasks later): `06_MIRR_MainInjector_Pacsys`, `06_MIRR_Recycler_Pacsys`
  (shared code `plugins/device_table.py`, tables by `scripts/make_mirr_devices.py`,
  `docs/mirr-environments.md`). DRAFT: ranges and guards for the hardware owners.
  - [ ] Main Injector corrector settings are ramp tables: all 209 guarded. Writing them
    needs indexed (ramp-table) settings in the interface, and the owners' word on what
    element 0 does.
  - [ ] BPMs read 999 between beam pulses: pick sample events per ring and cycle type.
  - [ ] Tell the ad-lattices maintainers: 192 Recycler BPM names in the atlas are obsolete
    in the device database (`R:VP606`, ...), though marked confirmed.
  - [ ] Loss monitors per location, quads, sextupoles, RF, tune and chromaticity devices:
    add with the tuning tasks.
- [ ] **MI/RR tuning tasks in simulation** (user, 2026-11-30; three tasks outlined: tunes and
  chromaticities along the ramp, Recycler trajectory with 3-bumps, 8 GeV line into the
  Recycler matching). Lattices from an ad-lattices checkout by path, never copied (this
  repo is public; those sections are not); losses by an optics proxy first.
  - [x] Recycler trajectory: `scripts/make_mirr_sim_lattices.py`, template
    `simulation/RR_Trajectory_sim_VirtualAccelerator_MADXSuite.yaml`, loss stand-in in the
    simulation environment (`apertures`, `loss` columns). First run: half the loss in 30
    steps.
  - [ ] Realistic apertures (Lambertsons, collimators, injection and extraction) from the
    experts; a longer run; the Main Injector smooth file.
  - [x] Recycler tunes and chromaticities (2026-11-30): `99_Sim_TuneChromaProgram`,
    template `simulation/RR_TunesChroma_sim_TuneChromaProgram.yaml`, 56 variables. TuRBO
    0.85 to 0.62 in 60 steps (direct search 0.007).
    - [ ] Use the sum-over-snapshots structure; the Main Injector version (its design
      tunes and chromaticity from the MI model; its $2A ramp tune program is in the docs).
    - [x] Realigned to the real `$E3` programs (2026-11-30): 15 breakpoints, 60 variables,
      flat-file reference tunes, started from the November files. TuRBO 0.176 to 0.077 in
      60 steps (direct search 0.0063).
    - [x] Calibrated to the operators' `$E3` chromaticities (user, 2026-11-30): mild cost of
      strong chromaticity, recalibrated thresholds; optimum -4.6 / -5.6 / -6.0 (h).
    - [ ] **Inverse problem: horizontal chromaticity confined by apertures** (user,
      2026-11-30). Fit Recycler apertures (arc half-apertures, a few local restrictions;
      none in ad-lattices) so that tracking with space charge (xsuite, xfields) puts the
      optimum horizontal chromaticity where operators run `$E3` (-5.5 to -6.3 late). Each
      outer step is a full inner optimization over hours of tracking: run it on GPUs
      (gmpsai2; the EAF containers). No guarantee: the logbook's one stated reason ("for
      stability") is the instability limit, not the aperture.
    - [x] Resonance strengths from the lattice (2026-11-30): third-order widths scaled by the
      driving terms; on their own they move the late horizontal optimum into the
      operators' range.
    - [ ] Momentum spread of the slip-stacked beam: no measurement found; ask the RF
      experts (two streams, about 2.7e-3 apart?), and model two streams if so.
  - [x] MI-8 line into the Recycler (2026-11-30): template
    `simulation/MI8_RRMatching_sim_VirtualAccelerator_MADXSuite.yaml`; target the line's
    design end (the 13 m to LAM102 not modeled). EI 0.076 to 0.0086 in 30 steps.
    - [ ] Model the 13 m to LAM102; more quads or wider ranges for the dispersion slope.
- [ ] **Booster templates for the other tasks** (plan set aside 2026-11-20, user's call:
  `docs/plans/booster-templates.md`): orbit, RF capture and RF transition (two), extraction,
  notching, tunes, and chromaticity against `03_Booster_Pacsys`, every logbook-named
  device checked; tunes and chromaticity by OCR of their entries' screenshots, then
  indexed (ramp-table) settings in the interface.
- [x] **RIL loss-objective template promoted to operations** (2026-11-17, the user's
  decision): `01_Linac_RIL_MinTK4RAD.yaml` (minimize `L:TK4RAD`, `L:D7TOR`
  > 20 floor), beside the original `01_Linac_RIL_MaxOutputCurrent.yaml`.
- [ ] **Booster draft template:** review `development/03_Booster_InjectionKnobs_MinWorstLoss_Pacsys.yaml`
  (now against `03_Booster_Pacsys`) with operators before promoting it.
- [ ] **RIL MEBT trim bulk supplies: confirm with the machine experts, then regroup**
  (2026-11-17). The user reports the upstream and downstream MEBT quads are on separate
  power supplies. Today `BulkPS_Limit` groups the trims by quad number, mixing upstream
  and downstream: `MEBTQ1trims` = `L:MUQ1H/V` + `L:MDQ1H/V`, `MEBTQ2trims` = `L:MUQ2H/V`
  + `L:MDQ2H/V` (7.0 A placeholders). Proposed, once confirmed: upstream `L:MUQ1H/V` +
  `L:MUQ2H/V`, downstream `L:MDQ1H/V` + `L:MDQ2H/V`, with their real limits. Touches
  `_BULK_PS` in `01_Linac_Pacsys` and the archetype, both RIL operations
  templates' `BulkPS_Limit`, their `BulkPS_*` constraints/observable names, and the
  tests that name the groups. No change until confirmed.
- [ ] **MOBO RIL template: started 2026-11-18** as
  `development/01_Linac_RIL_Tradeoff_OutputCurrent_vs_TUNRAD_Pacsys.yaml`: maximize `L:D7TOR`,
  minimize `L:TUNRAD` (the user: "the lowest losses for the most throughput"); reference
  point `L:D7TOR` 20 (about the 10th percentile of 192 beam-on sessions), `L:TUNRAD` 150
  (the operations limit; 99th percentile 146); operations constraints minus
  `L:TUNRAD < 150`; acquisition 0.5 s, 5 restarts. Passes the lint; its generator
  produces a point from synthetic data in 2.75 s. Next: run it on the machine with the
  operators; decide whether `G:LINEFF` (efficiency) should replace `L:D7TOR`; trim its
  six observables if steps run slow (each is a fitted GP).
- [ ] **DR EI template's observables:** Xopt fits a GP to each VOCS output; listing
  only the objective and constraint cut the closed-loop step 0.72 -> 0.46 s (3
  seeds), but stops recording `qx`, `qy` and the rest. Decide.
- [ ] **Not yet measured:** GUI overhead per step (plots, archive), a run's start-up
  cost, and timings on gmpsai2 (the profiles ran on the MacBook).
- [ ] **DR lattice out of the public repo (user, 2026-12-04).** ad-lattices marks the Delivery
  Ring lattice `public: false`; v2026.03.23 had been committed here since 2026-08-15. User's
  choice: use by path. Now `scripts/copy_dr_lattice.py` copies v2026.09.29 (pinned, SHA-256
  checked) into the gitignored `sim_configs/local/DeliveryRing/`; templates, the simulation
  environment's default, and five tests point there (the tests skip without it). Git
  history still holds the old copy (no rewrite, the user's call). 2026-12-05: the user
  cleared the DR lattice for public view "for now" (ad-lattices `agents/DECISIONS.md`,
  now `public: true`); the by-path setup was kept, since the clearance is provisional.
  - [ ] Any other clone: `pixi run python scripts/copy_dr_lattice.py` (needs an
    ad-lattices checkout), or the DR templates will not load. gmpsai2 done 2026-12-04, by
    hand (the GitHub user `lcape` cannot read ad-lattices); DR tests pass there.
- [ ] **Reply to the DR lattice author** (drafted 2026-12-04, in the session): deferral
  (formulas and element attributes `:=`, literal inputs either way; checked in xtrack),
  an EALIGN example for stands and offsets (tested: MAD-X and xtrack agree), aperture
  dimensions for the ten restrictions, the supply limits question (answered from the
  device database, below), and an offer of a lattice-improvement run.
  - [ ] Loader, before the author adds EALIGN: skip the second `USE` when the file runs one,
    import with `enable_align_errors=True`, bind `LX_`/`LH_` -> `shift_x` and `LY_`/`LV_` ->
    `shift_y` by name (checked: today the second `USE` and the missing flag drop them).
  - [ ] Errors in the DR templates: the lattice is already an as-built model (fudge factors
    fitted to the machine; user, 2026-12-07), so errors added on top stand for its residual
    mismatch, whose size only the lattice author can say (ask in the reply), not raw
    tolerances. An orbit template with quad moves as knobs.
  - [x] Lattice-improvement template (2026-12-07): `DR_LatticeImprovement_sim`, all 69 quad
    supplies (`I_DQX` out), hardware limits through the new `variable_limits` parameter;
    maximize betx at `D_DESSA` holding tunes, phase, straight dispersion (no worse than
    design), and betas. Expected improvement with TuRBO: 9.51 -> 10.7 m in 100 steps, 11.3
    m in 300; least squares 12.3 m with every beta limit kept (v2026.09.29: same supply
    values as v2026.03.23, same results).
    - [x] Zero straight dispersion (2026-12-07): two runs, `DR_StraightDispersion_sim`
      (0.0022-0.0060 m in 300 steps) then `DR_LatticeImprovement_sim` at < 0.005 m (11.1-11.6
      m in 300). A second objective (MOBO) instead: untested.
    - [ ] Make Badger's template `vrange_hard_limit` survive the environment's first lattice
      build (it resets the class-level bounds), then drop `variable_limits`.
  - Supply names and limits (device database, 2026-12-04): `I_DQ<X>` -> `D:Q<X>`, all 70
    confirmed (now in ad-lattices, 93909e0); setting extrema 0..300 A (`D:QF`, `D:QD`,
    `D:QSS`), +-1200 (`D:Q404`), +-600 (`D:QT303/405/606`), none set for `D:QT205` (a 2000 A
    supply), shunts +-rating (20/30/50/80 A; physically 0..rating). Alarm limits are
    narrow windows around the operating point, not ranges.
- [ ] **DR task templates (simulation, 2026-11-16): follow-ups.**
  - Confirm two readings of the task list with the DR experts: the "M_DSX602 ~
    M_DSX502" phase condition read as the horizontal phase advance from `m0_dsx602` to
    `m0_dsx502` (design 1051.8 deg, target 1050 = 35 x 30 deg); "the kickers" read as
    `d_dkk3i*`, `d_dkk5a*`.
  - The lattice defines the quad stand variables `LH_DQ*`, `LV_DQ*` but never uses
    them; ask the lattice owner. Offsets are modeled with `<quad>.shift_x/y`.
  - LatticeFunctions: the straights' dispersion stays (0.08 m vs 0.017 m design):
    three erring quads have only main-bus power, and the shunts I_DQS213 and I_DQS607
    of two others are not knobs (try adding them; untested); only 8 of 34 points met all constraints in the
    closed-loop check. Its knob choice suits its error set only.
  - Tunes: the existing DR_BetatronTunes templates use i_dqf and i_dqd; add i_dqss as
    an option if the lattice distorts.
  - Load each new template once in the live `-mini` GUI (the integration test only
    emulates the GUI's name lookups).
- [ ] **DR real-machine twins:** a `09_DeliveryRing_*_Pacsys` environment.
  ad-lattices (`sections/delivery-ring/shared/`) covers only the BPMs (119, confirmed:
  `P_DHP101` -> `D:HP101`) and the trims (19, confirmed: `T_DHT301` -> `D:HT301`), so
  the orbit templates can go first. Missing, from a relevant expert: the ACNET names
  of the main quad buses (`I_DQF`, `I_DQD`, `I_DQSS`, `I_DQ404`), the 61 shunts
  `I_DQS*`, and the sextupole buses (`I_DSEXF`, `I_DSEXD`); whether `D:HT*` settings
  are in amps like the lattice's trim currents. The model fit needs a measured orbit
  response instead of `truth_errors`.
- [ ] **Multi-turn tracking templates** (slow extraction, dynamic aperture): the
  simulation would dominate; try xsuite's OpenMP and GPU contexts then.

## Later

- [ ] Ramps as variables (Booster skew quads via pacsys `BoosterSQRamp`) once a
  Booster environment exists; `sim_configs/Booster/` lattice bundle is still untracked.
- [x] `-mini` "Save as..." button (simpler_mini, 2026-10-23): saves to the
  gitignored `tuning_templates/saved/`, listed in the dropdown as `saved/<name>`;
  overwriting operations templates refused. Full GUI also got the -mini VOCS
  layout (`badger-1.6.0-full-gui-vocs-layout.patch`). Both still to be tried
  on the production host along with the simpler mini.
- [x] Bulk-supply ratings for source B and the two MEBT trim supplies: 7.0 A confirmed (user, 2026-10-28); was a stand-in pending expert
  confirmation. (Mult coefficients 20.0 and step size 0.05 were confirmed 2026-10-08.)
- [x] **The `-mini` "Refresh" button** (next to Variables) is now **"Re-read
  values"** (user's decision, 2026-10-28; `badger-1.6.0-mini-reread-values.patch`):
  an on-demand live read of the Current column, which also updates by itself
  after Reset Env, Dial In and each point.
## Simplified `-mini` — UI redesign for typical operators (simpler_mini, merged into main 2026-10-23)

Branch off `main` at `8c7b557` (2026-10-21); **merged into main 2026-10-23**
(fast-forward to `bc6b9b7`, user's decision after trying it locally; the MCR
trial was skipped). The simplified `-mini` is now the norm. Goal: streamline
`-mini` for the typical user, who thinks "machine"/"accelerator section"
and doesn't need Badger-developer concepts surfaced as main-window rows.

- [x] Collapsed the "Badger Environment" and "Algorithm" rows into one
  "Parameters" row with "Machine Interface"/"Optimization Algo" buttons
  (now in `badger-1.6.0-mini-simpler-ui.patch`). `env_cb`/`algo_cb` stay
  functional, just not shown — see docs/log.md 2026-10-21.
- [x] **"Open Docs" stays where it is** (user's decision, 2026-10-28): inside
  the Machine Interface / Optimization Algo panels, next to the settings it
  describes; the action bar's "?" is for the window as a whole
  (`docs/guides/minimode.md`).
- [x] Removed the empty left sidebar next to Variables/Objectives/
  Constraints/Observables: each table now spans full width, left-justified
  where the label used to start, instead of a fixed 96px label column with
  a tall empty strip below it. Each label leads its own action row (same
  line as its "Add …" dropdown, Refresh too for Variables) rather than a
  separate heading line (now in `badger-1.6.0-mini-simpler-ui.patch`). See
  docs/log.md 2026-10-21.
- [x] Removed the "▼ Variables" and "▼ Constraints + Observables" collapse
  bars (both redundant/risky — the latter could hide two whole sections
  with one click); both always visible now, no toggle. "▶ Initial Points"
  keeps its bar for visual separation but is locked expanded — clicking it
  does nothing (now in `badger-1.6.0-mini-simpler-ui.patch`). See docs/log.md
  2026-10-21.
- [x] Renamed "Template" to "Tuning Task", and moved the Parameters row
  (Machine Interface/Optimization Algo) into that same styled box as a
  second line, instead of its own separate row below it
  (now in `badger-1.6.0-mini-simpler-ui.patch`). Noted, not fixed: the
  buttons' checked/expanded state isn't visually distinct from unchecked
  against the box's dark background. See docs/log.md 2026-10-21.
- [x] Fixed the Tuning Task box's right edge being clipped by the tab's
  vertical scrollbar (hardcoded 5px margin → actual scrollbar width via
  `QStyle.PM_ScrollBarExtent`), and renamed the "Environment + VOCS" tab
  to "Tuning" (now in `badger-1.6.0-mini-simpler-ui.patch`). See docs/log.md
  2026-10-21.
- [x] **A tall-window option for the MCR, `--large` / `-L`** (user, 2026-11-25; built
  2026-12-01): `pixi run safe-badger mini -L` sets `FERMIBADGER_LARGE=1`
  (`badger-1.6.0-mini-large-window.patch`, `tests/large_window_gui_test.py`). The window
  keeps its width, opens at the lower left of the bottom screen, and grows upward whenever
  the Tuning tab would scroll, up to 85 % of the bottom screen's height (user, on the MCR
  host: the first version, which grew up the stack past one screen, was too tall); Docs
  windows open beside it, as tall. Measured offscreen: the operations RIL templates need
  1349 and 1468 px (the default is 790), so on 1080-px screens the window stops at 918 px
  and the tab scrolls; the Variables table keeps its 400 px cap (a smaller one in this
  mode would show more of the other lists: not done).
  - [x] Fixed size, no growing (user, 2026-12-21: the resizing window was unpopular): it
    opens at 85 % of the bottom monitor's height and keeps that size; a long template
    scrolls in the Tuning tab. Check on the MCR host.
  - [x] On the MCR host (user: too tall, twice; Qt sees the three monitors as one tall
    screen, so the cap did not bind; new windows opened on the top monitor, the BO viewer
    on the middle one): split by shape, new windows kept on the bottom monitor. User,
    2026-12-07: "went perfectly".
- [ ] More `simpler_mini` streamlining changes to come; this file should
  track each one as it lands, same as this entry.

## Feature wish list (experimental, not scheduled)

- [x] **Merged `bells-and-whistles` into main** (2026-10-28): Continue from
  run (phases 1-2), the heteroskedastic testbed, the lit review. Full suite
  (28 tests) passes on the merged tree.

Ideas to explore; nothing here is built yet. Each entry says what already
exists and what it would touch.

- Plan (2026-10-24), decided: widening and seeding are one action, "Continue
  from run": a **new linked run** seeded with an earlier run's points, in
  **both GUIs**, with a **fresh trust region**. Phases:
  - [x] 1. Continue + widen: action-bar Continue button and History menu
    entry (`patches/badger-1.6.0-continue-run.patch`,
    `tests/continue_run_gui_test.py`). Tried live on the sim 2026-10-24: runs
    well.
  - [x] 2. Seed from several runs (plan agreed and built 2026-10-24; several
    runs not yet tried live):
    - Pick: with Continue armed, History right-click "Add its points" appends
      a run without changing the displayed one (History stays single-select);
      status bar shows "Seeding from K runs, N points".
    - Merge: rows stacked oldest first, renumbered, `live = 0`. Plots already
      draw `live = 0` points as a separate curve. (No per-row `seed_run`
      column after all: nothing reads it, and the description lists the
      sources.)
    - Changed meaning (added 2026-10-24): environment parameters, formulas or
      environment differing from a source run's are reported (question for
      one run, notes in the summary); constraint thresholds are always the
      new run's, since only raw readings are archived.
    - Per run: variables + objectives must match by name, else skipped; a run
      missing a constraint of the new run is skipped (Xopt would count its
      points infeasible); missing observables fine; another environment with
      matching names allowed, with a warning.
    - Go summary dialog, only when seeding from several runs: each source
      with its points or why skipped, filters "older than N hours" and
      "outside the new ranges" (both off by default), "Seed with N of M".
    - Fresh trust region; description lists every source. Both GUIs (`-g`
      keeps its Data-tab dialog too). Extend `tests/continue_run_gui_test.py`.
  - [ ] 3. History signposting: labels with routine name, template,
    algorithm, number of points, best value; description as tooltip; a search
    box; the template name recorded at Go; the safe-badger snapshot records
    the run's archive file. (Not chosen for now: making "update description" save post-run notes;
    upstream's `update_run` is an empty stub.)
  - Not doing: live range edits within one run (pause, edit, resume), which
    needs a new channel into the run subprocess and TuRBO VOCS sync.
- [x] **Widen a variable's range mid-run and carry on with the data so far.**
  Built as Continue, phase 1 above; tried live by the user 2026-10-25 (`-mini`,
  heteroskedastic template, `Z:CUBE_X` widened).
  If a run shows the optimum lies past a variable's range, widen the range and
  resume, keeping every point already measured.
  - Exists: the full GUI's data panel ("Load displayed data into routine",
    "Skip initial point sampling") starts a new run from a displayed run's
    data (`gui/components/data_panel.py`, `prepare_run(data=...)` in
    `gui/pages/home_page.py`). The simplified `-mini` has no data panel.
    Xopt itself accepts new VOCS bounds plus existing data (the GP refits on
    all of it); Badger has no "edit bounds and continue" flow.
  - Would touch: a "Widen range and continue" action (stop, edit Range (Δ),
    restart with the run's data), probably in both GUIs; the hard limits in
    the environment still apply. safe-badger's snapshot needs nothing new.
  - Open: same run (append to its archive) or a new run seeded from it? What
    if the template's trust region (turbo) was already shrunk?
- [x] **Seed a run with historical data.** Built as Continue, phase 2 above
  ("Add its points"); seeding from several runs still to try live. Start a run from one or more
  archived runs' points as the GP's initial data instead of fresh initial
  points.
  - Exists: the same full-GUI data panel loads the displayed (archived) run;
    `-mini` lacks it. Points must have the same variables; points outside the
    new ranges, or taken when the machine was in another state, are a judgment
    call.
  - Would touch: bringing a "start from run(s)..." choice to `-mini`
    (history tab or Tuning Task box), and a way to pick several runs.
  - Open: how old is too old (drift)? Mark seeded points in the plots?
- [x] **Risk-aware constraints** (built 2026-11-18: a Risk Tolerance column per constraint, the
  Critical column renamed Stopping; `xopt-3.2.2-constraint-risk-tolerance.patch`,
  `badger-1.6.0-constraint-risk-tolerance.patch`; not yet tried on the machine). Constraints are modeled by GPs just like the
  objective; avoid proposing settings where a constraint is likely on the
  wrong side of its bound, or where its uncertainty makes that too likely,
  with the operator setting the acceptable risk.
  - Exists (Xopt 3.2.2): expected improvement already multiplies by each
    constraint's modeled probability of being satisfied
    (`_get_constraint_callables()` in `bayesian_generator.py`, a smooth
    weighting, not a hard limit), and `SafetyTurboController` keeps the trust
    region around feasible points. Nothing lets the operator say "at most 5 %
    chance of violating L:D7LMSM < 18".
  - Would touch: a per-constraint (or global) risk level, e.g. require
    P(satisfied) >= 1 - risk, as a hard filter in the acquisition optimization
    (an Xopt generator option or a small custom generator) or a tightened
    bound (mean + k sigma); a field in the template's constraints and in the
    GUI's constraint table. Interacts with `critical_constraint_names`
    (Badger stops a run on a critical violation).
  - Open: risk per constraint or one global number? What to do when no point
    meets the risk (stay put, or shrink the step)?
- [ ] **Propose gentle range expansions, risk-gated, each approved by the operator**
  (user's idea, 2026-11-24). When better performance looks out of reach inside the set
  ranges, propose widening one variable's range a little, but only where the modeled risk
  of violating any constraint there stays below the run's tolerance; the operator accepts
  or declines each proposal. First use case: RIL tuning with the loss objective
  (`01_Linac_RIL_MinTK4RAD.yaml`).
  - Exists: Continue widens a range by hand and keeps the data (above); per-constraint
    Risk Tolerance on the measured value, with GaussExp noise shapes; the environment's
    hard limits, which no proposal may cross.
  - Open: the trigger for "out of reach" (incumbent at a range edge, the GP's slope
    pointing outward, or acquisition value just outside the box beating the best
    inside); step size (a fraction of the range, or where the constraint risk reaches
    the tolerance); whether the run pauses for the answer or carries on inside the old
    ranges; how a declined proposal is remembered.
  - Prior art, unexplored: safe-set expansion in safe BO (SafeOpt, and its
    descendants), which grows the explored region only where a constraint model is
    confident.
- [ ] **Heteroskedastic noise as the default (planned 2026-11-18).** Xopt fits its
  heteroskedastic GP for any outcome whose data row carries `<outcome>_var` (the variance
  of the recorded value); nothing needs listing in the VOCS (checked: Badger's evaluator
  keeps every key `get_observables` returns). Our testbed listed `_var` as VOCS
  observables, which fits a useless GP to each; environments should instead return
  `<name>_var` beside each requested outcome (an exception to "only what was asked for";
  update the developer guide and archetype).
  - [x] Calibration study (2026-11-18; `scripts/heteroskd_calibration.py`, findings in
    `docs/heteroskedastic-noise-model.md`): the heteroskedastic GP halves the overall
    probability error and maps the noise well from N >= 5, but at a 5 % tolerance's edge
    it overshoots in 13-26 % of fits for Gaussian noise and 32-70 % for skewed, spiky,
    or heavy-tailed noise (the standard GP is more conservative there).
  - [ ] Before trusting low risk tolerances: try a safety factor, recalibration from the
    run's residuals, or a heavier-tailed/transformed noise model; extend the study to
    two or more variables.
    - [x] Heavier tails (user prefers them; 2026-11-24, `docs/noise-shapes.md`, "Which
      shape keeps a tolerance honest"): with the noise's size right, skew-t is the most
      honest at 1 % (e.g. overshooting fits 0.05 vs Gaussian 0.60 for t3 noise; 0.30 vs
      0.85 skewed), GaussExp close; symmetric Student-t fails on skewed noise.
    - [x] Skew-t (Jones-Faddy) as a profile family in the xopt patch (2026-11-24, user's
      go-ahead): CDF tabulated for torch (16001 points in asinh(e), log F and log(1 - F));
      chosen per device by held-out 1 % tail calibration; `noise_shape_fit.py --profiles`.
    - [ ] Spikes more frequent than the tolerance: a mixture (outlier rate and size).
    - [ ] The residual overshoot from the GP itself (15-30 % of fits even with Gaussian
      noise): a safety factor or recalibration from the run's residuals.
  - [x] Machine check, first look (2026-11-18; `scripts/logger_noise.py`, findings in
    `docs/logger-read-noise.md`): Linac noise 0.5-0.6 % of level; cores near Gaussian,
    4-sigma tails 1.1-6.5 times Gaussian; B:BOOEFF skewed low; consecutive L:D7TOR
    pulses correlated, so s^2/N understates an N-pulse mean's variance by 1.6-2.1x (R).
  - [ ] Wider levels (other periods), per-cycle Booster reads (`@e,XX`), and
    device-to-device correlation (loss monitors vs L:D7TOR, pulse by pulse).
  - [x] Non-Gaussian noise (2026-11-19; `docs/noise-shapes.md`; patches
    `xopt-3.2.2-noise-shapes`, `badger-1.6.0-noise-shapes`): GaussExp profiles
    (Gaussian core, exponential tails) for five devices in `plugins/noise_profiles/`;
    the risk tolerance is now on the measured value, with the profile's shape; a
    staleness check of the run's residuals; `robust_outcomes` (robust GP) for gross
    outliers. Offline-tested only.
  - [ ] Try it on the machine: a RIL run with a risk tolerance on a profiled constraint
    (L:D7TOR > x; its profile is now a skew-t), and `robust_outcomes: [L:D7TOR]`
    (dropouts); watch the staleness log.
  - [ ] Refresh profiles from other periods; profiles for L:TK4RAD/L:TUNRAD need a
    quantized shape (they read in steps of about one sigma).
  - [ ] Then: `_var` from `average_events`, corrected for correlated events (batch
    means, or s^2/N times a per-device R), in `BasicPacsysInterface`; computed
    observables per event, then mean and variance. With N > 1 the single-reading shape
    no longer applies as is (an average is more Gaussian).
- [ ] **Front-end noise statistics as a central resource** (user, 2026-11-18): check (or
  ask the pacsys author) whether pacsys can provide front-end noise statistics for a
  reading; if not there, look for a central home (the ACNET device database, or another
  shared place). Long-standing wish: front ends declaring each device's known
  resolution up front.
  - [ ] **A central repository of fitted noise profiles** (user, 2026-11-24): profiles
    for chosen devices (the format of `plugins/noise_profiles/*.yaml`: family GaussExp or
    skew-t, fit date, source, held-out calibration), pulled when needed, above all at the
    start of a run, when the run's own data say little about the noise (the staleness
    check needs about 50 points). Today the profiles live in this repo.
  - [ ] **Archived Badger runs as noise history** (user, 2026-11-24): production has many
    archived runs; their readings (and the GP residuals of each run) are a second source
    for fitting and refreshing profiles, beside the data logger, and for testing the
    calibration on real runs rather than the mock-up.

- [ ] **Better GP visualizations.** Revisit how the model (objective and
  constraints, with uncertainty) is shown during a run.
  - Exists: Badger 1.6.0's BO visualizer extension (extensions palette,
    `add_bo_visualizer`), and Xopt's `visualize_model` (with
    `show_feasibility`). Badger 1.6.1 (released 2026-10-15) adds a BAX
    visualization extension (PR #275) and a few fixes (incl. the turbo
    controller fix from this repo, PR #284).
  - First step: try 1.6.1's and upstream main's visualizers before building
    anything. Moving to 1.6.1 means re-checking all 13 patches against it.
- [ ] **Smart data curation for long runs** (possibly bigger than Badger: a
  tool Badger/Xopt could use). Fitting a GP on N points costs O(N^3), so a
  long run slows down. Between iterations, prune redundant points, older ones
  first, keeping the most informative, to hold N (and the cost) roughly fixed.
  Not a new problem: **needs a literature search first.**
  - Exists (Xopt 3.2.2): `TimeDependentBayesianGenerator`
    (`generators/bayesian/time_dependent.py`) has `forgetting_time`, which
    drops data older than a time window (age only, not informativeness); the
    time-dependent generators aren't among the 8 algorithms Badger offers.
    The trust region's `restrict_model_data` fits the GP only to points inside
    the region, which also bounds N, by location.
  - Literature review done: [docs/literature/gp-data-curation.md](docs/literature/gp-data-curation.md).
    Closest fits: W-DBO / BOLT (Bardou et al. 2024–25: drop the point whose
    removal moves the posterior least; BOLT also picks the budget), the APS
    adaptive-BO subsampling (Kuklev et al. 2022), and greedy budgeted subsets
    (Csató & Opper, IVM) for static objectives. The review ends with a
    suggested prototype: a `get_training_data` override with a point budget,
    benchmarked on the VirtualAccelerator sim. First step: measure fit time
    vs. N on the operator machine.
  - Would touch, if pursued: a pruning step between Xopt's `add_data` and the
    GP fit (a custom generator or model constructor), a budget parameter, and
    a record of pruned points so the archive keeps everything.
  - Open: what "informative" means here (near the optimum? diverse?
    constraint boundaries?), and how it interacts with drift (old data may be
    wrong, not just redundant).

- [ ] **Draft an environment from the Elog and Device DB** (idea 2026-11-05). For a given
  machine: scrape the Elog for an initial list of the variables and objectives
  operators tune and watch; estimate each variable's valid range from its
  history; hand back a working draft environment. The screen grabs in Elog
  entries (parameter pages, plots) could help build those first lists.
  - Logbook database reads (user, 2026-12-01): its errors are emailed to the DBAs. Read
    only; read the schema before naming columns; fetch distinct values and filter
    client-side; bound queries by date and limit. Any server error is flagged at once to
    the user (who coordinates with the DBAs) and logged in the gitignored
    `logs/elog_errors.log`.
  - Would reuse: `pixi run new-env` (the draft is a filled-in copy of the
    archetype, so the lint, smoke, and feature tests check it at once); the
    Elog search work in `~/Development/elog_investigation` (access, speed).
  - Ranges: from device history (the ACNET data logger: no logger client in
    pacsys 0.3.0 seen yet, so how to read it is open), cross-checked against
    the device database's limits (`pacsys.devdb`). Draft hard limits must be
    marked unconfirmed until the hardware owner signs off.
  - Open: Elog access needs a login session (no automation yet); reading
    device names from screen grabs needs OCR or a vision model, and its error
    rate is untested; which entries count as "tuning" for a machine; how to
    pick read/set pairs and mults from the text.
  - In progress elsewhere (user, separate sessions, 2026-11-05): on-premise OCR
    of the screen grabs, with the extracted strings and data stored in the
    Elog's backend DB tables. Then this tool reads that text from the DB and
    does no OCR itself.
  - Landed 2026-11-11, text-only (no OCR, no vision model): the `tuning-reflection`
    skill in `ProjectDT_FNAL/.claude/skills/`. Elog -> catalog -> data-logger
    pull (pacsys LOGGER reads, resolved: `DEVICE@<event><-LOGGER:<t1>:<t2>`) ->
    reflection -> draft template, reusing `new-env` only when an environment
    itself needs to change. First run: RIL tuning (`docs/reflections/ril/`,
    now `tuning_templates/01_Linac_RIL_MinTK4RAD.yaml`, promoted 2026-11-17).
    DevDB cross-check still not attempted (still times out from the dev Mac as
    of the RIL run, before that session's VPN fix -- worth retrying).
  - Second run, landed 2026-11-12: Booster injection tuning, the first Booster
    environment (region `03`, no DevDB access, device names and ranges from elog
    screenshots read with a vision model). Objective is a computed observable
    (`WorstLossNorm`, max over calibrated BLMs of normalized deviation from
    baseline), not one device -- `B:BOOEFF` is a floor constraint instead, per
    the user's framing that efficiency is a thing to not let slip, not the thing
    to chase. `docs/reflections/booster_injection/`,
    `plugins/environments/03_Booster_InjectionTuning_Pacsys/`,
    `tuning_templates/development/03_Booster_InjectionKnobs_MinWorstLoss_Pacsys.yaml`.
    Found along the way: a bare LOGGER DRF with no `@event` works for this
    region when explicit event qualifiers (`@p,...`, `@e,...`) do not; worth
    trying first on any future region. Also found: the earlier RIL reflection's
    claim that `B:BOOEFF` has no logger data was wrong for that same reason --
    not yet corrected in `docs/reflections/ril/`.
  - [ ] 2026-11-19: bare DRFs return every device the RIL probe had listed as
    missing, all RIL `.SETTING`s included, so its "settings are not logged" is wrong
    too. `tasks/ril.yaml` (ProjectDT_FNAL) updated to match, not committed there.
    Next: commit it there (user's say), rerun the RIL reflection with the
    settings-based window, and correct `docs/reflections/ril/`.

- [ ] **RF capture tuning draft template** (idea 2026-11-11, after the RIL and
  Booster-injection reflections). Booster RF-capture tuning (transition frequency,
  DC1 offset) is the third recurring named tuning task found in the elog (4
  sessions in the last 30 days alone), often done in the same shift as Booster
  injection tuning but with a distinct objective (bucket capture efficiency, not
  orbit/losses). Settled 2026-11-19: a template against the Booster-wide
  `03_Booster_Pacsys`, which holds the RF capture and transition devices.

- [ ] **Variable ranges from alarm limits, or around a typed center** (idea 2026-11-17).
  Two new ways to set a variable's range, beside today's `limit_option_idx` 0
  (ratio of the current value), 1 (ratio of the hard-limit span), and 2 (+-delta
  around the current value):
  - **Alarm limits:** min and max = the device's ACNET analog alarm limits, read
    when the template loads. pacsys reads alarm blocks (`pacsys.alarm_block`:
    `AnalogAlarm`, `LimitType`), and `FakeBackend.set_analog_alarm` allows an
    offline test.
  - **Typed center:** the center = a value typed in the variable table, not the
    live readback, with the range +-delta around it.
  - Would touch: the `-mini` variable table's Range column and its patch,
    `vrange_limit_options` in templates (new `limit_option_idx` values),
    `template_lint_test.py`, and `BasicPacsysInterface` for the alarm read.
  - Open: alarm limits as the window or also as the hard limits (always inside the
    environment's)? What if a device has no alarm, or the limits are nominal/
    tolerance rather than min/max? Is a typed center kept in a saved template?

- [x] **Switching between MOBO and EI templates logged a spurious ERROR** (found and fixed
  2026-11-18, both ways, both GUIs): `badger-1.6.0-quiet-generator-switch.patch`.
- [ ] **Plots-only view in `-mini`** (idea 2026-11-17): an option to collapse the
  settings (the Tuning and History tabs on the left) into a sidebar, open the window
  much larger, and show just the plots, e.g. for watching a run on a large screen.
  - Would touch: the `-mini` layout in `badger-1.6.0-mini-simpler-ui.patch` (the
    splitter between the tabs and the plots can collapse a pane; a toggle on the
    action bar or a keyboard shortcut), and the window's starting size.
  - Open: remembered between sessions or per launch? A launch flag for the operator
    shortcut (e.g. `safe-badger mini --plots-only`)? Do the action bar's buttons
    (Stop, Pause) stay visible? They should, for safety.
