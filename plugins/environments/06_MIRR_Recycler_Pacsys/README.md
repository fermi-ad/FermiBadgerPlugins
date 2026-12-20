# Recycler (Pacsys)

DRAFT: one environment for Recycler tuning, unconfirmed until the hardware owners sign
off. Tuning tasks (templates) come later; a template picks its variables and readings
from this environment. Reads and writes ACNET through pacsys, and reads only
(`settings_role` `nosettings`) unless a template names a writing role.

## What it can tune (variables)

The ring's orbit correctors, `R:Hnnn` and `R:Vnnn`, and collimator trims such as
`R:VC611`. Names come from the device atlas of fermi-ad/ad-lattices; descriptions,
units, and limits from the device database; the full list, in beam order, is
`devices.csv` beside this file.

Each setting is a 128-element table in database units (its reading is the supply current
in A), of which the Recycler uses only element 0, a DC value: Badger reads and writes that
element. Three correctors use more of their table (`R:H104`, `R:H106`, `R:H230`) and are
guarded (column `ramp_table`).

Hard limits: the band each setting spent the last 90 days in, widened on each side
(`range_source` logged).

## What it can read (objectives, constraints, observables)

- Orbit: the ring BPMs, `R:HPnnn` and `R:VPnnn` (mm). The atlas names 192 more, which the
  device database marks obsolete (`R:VP606`, ...): they are excluded (`role` excluded in
  `devices.csv`), never read. With no sample event the BPMs read 999 between beam pulses,
  and the data logger keeps no history of them: a template needs a sample event at which
  the ring holds beam.
- Intensity: `R:BEAM` (DCCT), `R:BEAMS` (the same, in units of 1e10), `R:TOR330`.
- Efficiency: `R:EFF` (Recycler), `R:TRNEFF` (transfer into the Recycler).
- Losses: `R:LMSUM` (loss-monitor sum), `R:LMRING` (outside the collimators), `R:LMCOLL`
  (collimators). The individual loss monitors are not in the atlas; they come later,
  with the tuning tasks.

## Parameters (Machine Interface)

- `settings_role`: the DPM role used to write settings; `nosettings` reads only. `console` sends no role: DPM then checks the principal's console class (a console's own principal, as on an MCR console; untested on the machine).
- `allow_guarded`: empty. Guarded settings are refused, even with a writing role, unless
  this list names them, after their hardware owner signs off: a setting whose logged
  value changes on more than 10 % of its readings, likely also written by another loop
  (column `auto_written` in `devices.csv`), and a corrector found using more than element 0 of its
  table (column `ramp_table`).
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
