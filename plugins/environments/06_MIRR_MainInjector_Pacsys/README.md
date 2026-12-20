# Main Injector (Pacsys)

DRAFT: one environment for Main Injector tuning, unconfirmed until the hardware owners
sign off. Tuning tasks (templates) come later; a template picks its variables and
readings from this environment. Reads and writes ACNET through pacsys, and reads only
(`settings_role` `nosettings`) unless a template names a writing role.

## What it can tune (variables)

The ring's orbit correctors, `I:Hnnn` and `I:Vnnn`. Names come from the device atlas of
fermi-ad/ad-lattices; descriptions, units, and limits from the device database; the full
list, in beam order, is `devices.csv` beside this file.

Each corrector's setting is a 128-element ramp table in mrad (its reading is the supply
current in A). Badger reads and writes element 0 only, the table's first entry, so every
corrector whose table uses more than that is guarded (column `ramp_table`): readable, and
usable as a context variable, but not written until its hardware owner says what writing
element 0 alone does.

Hard limits: the band each setting spent the last 90 days in, widened on each side
(`range_source` logged); for most of these correctors the logger keeps only its record of
actual sets, so the band is weighted by how long each value was held. Many held element 0
at zero all 90 days; their ranges are a small window around zero.

## What it can read (objectives, constraints, observables)

- Orbit: the ring BPMs, `I:HPnnn` and `I:VPnnn` (mm). With no sample event they read 999
  between beam pulses, and the data logger keeps no history of them: a template needs a
  sample event at which the ring holds beam.
- Intensity: `I:BEAM` (DCCT), `I:IBEAMB` (the same, in units of 1e13), `I:TOR103`.
- Efficiency: `I:EFF2X` (all cycle types), `I:COLEFF` (collimators).
- Losses: `I:LMSUM` (loss-monitor sum), `I:LMRING` (outside the collimators), `I:LMCOLL`
  (collimators). The individual loss monitors are not in the atlas; they come later,
  with the tuning tasks.

## Parameters (Machine Interface)

- `settings_role`: the DPM role used to write settings; `nosettings` reads only. `console` sends no role: DPM then checks the principal's console class (a console's own principal, as on an MCR console; untested on the machine).
- `allow_guarded`: empty. Guarded settings are refused, even with a writing role, unless
  this list names them, after their hardware owner signs off: a setting whose logged
  value changes on more than 10 % of its readings, likely also written by another loop
  (column `auto_written` in `devices.csv`), and a corrector whose setting is a ramp table (column
  `ramp_table`; see above).
- `sample_events`: {device or `default`: event}, the clock event to read each device on;
  empty reads the latest value.
- `average_events`: {device or `default`: N}, the mean of N fresh events (N > 1 needs a
  sample event).
- `debug`: print each read and write.

## Safety

Never moves anything unless a template names a writing role. Run it under safe-badger
(`pixi run safe-badger mini -t ...`), which restores every setting it changed if Badger
is interrupted. Unconfirmed: the ranges, and what writing element 0 of a corrector's
table does on each machine.
