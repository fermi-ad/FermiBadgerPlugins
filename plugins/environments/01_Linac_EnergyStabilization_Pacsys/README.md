# Linac energy stabilization (Pacsys)

Holds the 400 MeV beam energy steady by adjusting Linac RF: the tank 5 phase
and the phases of two cavities, regulating two energy readings back to their
values at the start of the run. It reads and writes ACNET through pacsys.

## What it can tune (variables)

- `L:V5QSET`: tank 5 phase setting.
- `L:CDPHAS,L:LDPADJ,tol3@1.5` and `L:C7PHAS,L:L7PADJ,tol3@1.0`: cavity phases as read/set pairs. The second device (the phase setpoint) is written, and its setting is the variable's value; the first (the measured phase, on another scale: `L:C7PHAS` sits about 78 deg above `L:L7PADJ`) is read until 3 readings lie within the tolerance (`tolN@T`, the readings' spread at rest).

The phases wrap at 360 degrees; their limits are one period (0 to 360), inside the
setpoints' database limits; a window near 0 or 360 is clipped there.

## What it can read (objectives, constraints, observables)

- `B:400DFT`, `B:400DF2`: the energy readings.
- `B:400DFT-SETPOINT`, `B:400DF2-SETPOINT`: the squared distance of each from its target in `setpoints`; the usual objectives.
- `DummySumSq`: a placeholder.

## Parameters (Machine Interface)

The loaded template sets these; change them here before a run if needed.

- `settings_role`: the DPM role used to write settings; your Kerberos principal must hold it. The code default, `nosettings`, writes nothing: pick the real role for the run. `console` sends no role: DPM then checks the principal's console class (a console's own principal, as on an MCR console; untested on the machine).
- `sample_events`: which clock event each reading is taken on, `{device or 'default': '@e,<event>,e,0'}`. Default event 15.
- `setpoints`: targets for the `-SETPOINT` observables, `{reading device: value or 'hold'}`. `hold` means the reading at the start of the run, so the run regulates to wherever the machine was.
- `periodic_devices` (formerly `periods`): devices whose value wraps around, `{device: period}`. Readings are unwrapped so a phase passing through 0 is not seen as a jump.
- `debug`: print every read and write to the terminal.

## Safety

- With `nosettings` nothing is written and nothing is snapshotted for Revert.
- Every device this environment can write is recorded when the template loads (with a real role); Revert, or the Keep/Revert question on close, puts them back.
