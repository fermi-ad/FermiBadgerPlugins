# The compact GUI (-mini)

The window has two tabs on the left, **Tuning** (the default) and **History**,
the live plots on the right, and the action bar along the bottom.

Start it through safe-badger, which puts back every device the session changed
if Badger is interrupted:

    pixi run safe-badger mini -t 01_Linac_RIL_MaxOutputCurrent.yaml

On a desk with stacked screens (the MCR), add `-L` for a tall window: it opens on the
bottom screen and grows upward until the variables, objectives, constraints, and
observables all show without scrolling, up to 85 % of that screen's height (past that,
the Tuning tab scrolls); Docs windows and other new windows open on the bottom screen
too. If the screens are misjudged (Qt can see a stack as one tall screen; it is split by
its shape), set the number of screens stacked, e.g. `FERMIBADGER_SCREEN_ROWS=3`.

    pixi run safe-badger mini -L -t 01_Linac_RIL_MaxOutputCurrent.yaml

## Tuning tab

**Tuning Task**: pick a task (template) from the dropdown, or **From file**.
**Save as...** saves your current setup under `tuning_templates/saved/`; it will
not overwrite an operations template. Loading a task records every device it
can write, so that **Revert** can put them back.

**Parameters**: **Machine Interface** and **Optimization Algo** each open a panel
with that part's settings and an **Open Docs** button. A setting holding a list
of `{name: value}` pairs has an **Edit...** button: a table, no braces or commas
to type. A value that cannot be used is marked red, with the reason in its
tooltip, and Go refuses to start until it is fixed.

**Variables**: the devices the optimizer may change. Add one with the dropdown;
**Re-read values** reads their current values again (they also update by
themselves after Reset environment, Dial in and each point). Columns: **Saved** (the value
when the task loaded), **Current**, **Range (Δ)** (how far the optimizer may go
either side of the current value; edit it per variable, or widen or narrow
them all by about 10% with the arrows in the header). Untick a variable to leave it where it is.

A variable whose current value is outside its limits (for example a supply at
standby) is unticked with a warning when the task loads, and Go refuses to start
with it ticked: it cannot be tuned from where it is.

**Initial Points**: the first settings the run tries. **Add Current**, **Add
Random**, **Add Row** to type one, **Clear All**. A task may set its own.

**Context** (variables table): a checked variable is never moved; its value is read at
every step and the model uses it as an input, so the optimizer accounts for it (an
operating condition it does not control, such as an ion-source setting). Its range is
its expected span. Only the Bayesian algorithms use it.

**Objectives**: what to minimize or maximize. **Constraints**: limits to keep,
each with a relation and threshold. **Stopping**: the run stops when a measured
value breaks that constraint. **Risk Tolerance**: the largest chance you accept
that a fresh reading at a proposed point breaks the constraint, according to the
constraint's model and its noise (the device's noise profile, if it has one in
`plugins/noise_profiles/`; else Gaussian noise); 100% (the default) sets no
limit, and 0.01% is the most cautious (0 is not possible: the model is never
certain). If no point meets a tolerance, that step ignores it and says so in the
log, as does a run whose noise no longer matches a device's profile. Rare gross
outliers (dropouts, trips: the profile's `gross_outlier_rate`) are not in the
profile, so a tolerance below that rate cannot be guaranteed. **Observables**: extra
readings to record.

**At Go**, before anything is changed, every ticked constraint is read once. If one
already reads outside its limit, the run could not start: the optimizer needs at least
one point that meets every constraint. A dialog lists each such constraint, its reading
and its limit, with a new limit the reading meets (proposed: the reading plus 10 %).
Accept it, type another, or untick **Use** to leave the constraint out of this run; or
**Cancel Go**. Only the Constraints table changes; save the task to keep the new limits.

## History tab

Past runs, by date, newest first. Click one to show its plots and settings.
Right-click a run:

- **Continue from this run**: the next Go starts a new run that keeps all its
  points (widen a range first if the optimum looked to be past the edge).
- **Add its points**: with Continue on, add another run's points too; Go then
  shows a summary of what each run gives, with optional filters.
- **Open File**, **Open File Directory**, **File Path** (copy it).

## Action bar (left to right)

- **Delete** (trash): delete the shown run.
- **Logbook** (book): post to the logbook.
- **?**: this page.
- **Revert**: put every device back to its setting from when the task was first
  loaded.
- **Continue**: turns green when on; the next Go continues from the shown run.
- **Reset environment** (curved arrow): back to the run's starting settings.
- **Pause / Resume**.
- **Run** (green): Go. Its arrow offers **Run until**, which stops after a number
  of evaluations or a time. While running, it becomes **Stop**.
- **Checkpoint** (flag): save, edit or load a checkpoint.
- **Jump to optimum** (star): select the best point so far in the plots.
- **Dial in solution**: set the devices to the selected point.
- **Extensions** (right): extra analysis windows.

## Plots

Objectives, constraints and observables, and the variables, vs. iteration
(or time: **X Axis**). **Relative** shows the variables relative to their
starting values. Points from earlier runs (Continue) are drawn separately.

## Closing and interruptions

If a run stops on an error, Badger shows the error, then (if any variable has moved)
offers to put the variables back to their values at the start of the run, with a table
of each one now and at the start: **Revert** (the default) or **Keep**. After Keep,
**Reset environment** can still put them back.

Closing the window with devices changed asks **Keep / Revert / Cancel**. If
Badger crashes or is killed, safe-badger stops it and restores; the run itself
stops within a second. `pixi run safe-badger pids` shows which process is which.

## If Badger stops responding

If the window freezes, or **Stop** does nothing, end the window from a second
terminal; safe-badger then stops the run and puts the devices back:

    cd /home/lcape/FermiBadgerPlugins
    pixi run safe-badger pids        # shows the "Badger GUI" PID
    kill -9 <Badger GUI PID>

Or press Ctrl-C in the terminal that started safe-badger. Never `kill -9` the
safe-badger launcher itself, or `pkill -f badger`: then nothing can restore.

A Stop pressed while a point is being set or read takes effect when that point
is done: a delay of up to one evaluation is normal.
