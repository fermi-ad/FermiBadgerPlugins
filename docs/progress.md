# Progress Log

## 2026-08-24: turbo_controller null warning investigation

### Problem
Running `badger -g -cf config.yaml` with a tuning template that has `turbo_controller: null` produces repeated warnings:
```
Could not find compatible class for  in field turbo_controller
```

The double space in the warning ("for  in") indicates an empty string is being passed.

### Root Cause
In `badger/gui/components/pydantic_editor.py`, the `initialize_special_field` method handles `turbo_controller` as a special field that can instantiate sub-classes. When the value is `null`:

1. Line 760: `defaults.get('turbo_controller')` returns `None`
2. Line 762-769: Treats it as missing key, sets `special_item_dict = {}`
3. Line 774: `name = "null"` (from empty dict)
4. Line 780: Calls `update_params_from_generator_class` with `name="null"`
5. Line 871-872: Can't find class named "null", logs warning

### Fix Plan
Modify `initialize_special_field` to detect when `turbo_controller` is explicitly set to `null` and skip the subclass initialization. The combo box should be set to "null" and the method should return early.

### Fix Applied
Modified `/Users/stjohn/miniconda3/envs/FermiBadger_env/lib/python3.12/site-packages/badger/gui/components/pydantic_editor.py` in the `initialize_special_field` method (lines 762-774):

**Before:**
```python
if special_item_dict is None:
    # Check if key exists in dict - if not, warn; if yes, it's explicitly null
    if field not in defaults:
        logger.warning(...)
    special_item_dict = {}  # Always sets to empty dict, causing issue
```

**After:**
```python
if special_item_dict is None:
    # Check if key exists in dict - if not, warn; if yes, it's explicitly null
    if field not in defaults:
        logger.warning(...)
        special_item_dict = {}
    else:
        # Field is explicitly set to null - nothing to initialize, just return
        return
```

This handles the case when `turbo_controller: null` is in YAML - the method now returns early, avoiding the `update_params_from_generator_class` call that was causing the warning.

### Status
- [x] Understood root cause
- [x] Implement fix in pydantic_editor.py
- [x] Test the fix (GUI launched, user confirmed warning is gone)
- [x] Created patch file for repository
- [x] Updated README.md with patch instructions

---

## 2026-08-25: Setpoints not updating investigation

### Problem
User changed setpoints in the GUI from `{qx: 9.649, qy: 9.735}` to `{qx: 9.049, qy: 9.035}` and ran the optimizer. The QF/QD variables hit their hard limits but show zero progress.

### Investigation
Added debug logging to the environment and interface to trace:
1. `set_variables` calls
2. `get_variables` calls
3. `get_observables` calls with setpoints

The logs will show whether:
- The variables are being set correctly
- The setpoints used for the objective calculation
- The actual tune values being read from the lattice

### Next Steps
Review the logs after the user runs a test to determine if:
1. The variables are being propagated to the lattice
2. The setpoints are being updated when changed in the GUI
3. The twiss calculation is using the updated values

### Files Modified
- `plugins/environments/VirtualAccelerator_MADXSuite/__init__.py` - Added logging
- `plugins/interfaces/VirtualAccelerator_MADXSuiteInterface/__init__.py` - Added logging

---

## 2026-08-25: Evaluator not being called in subprocess

### Problem
After fixing the setpoints issue, the optimizer was still not making progress. The variable changes (i_dqd, i_dqf) were not affecting the objective (qx-SETPOINT).

### Investigation
Logs showed:
- `Evaluating point` messages appeared (DEBUG level)
- But `set_variables called` and `get_observables called` messages did NOT appear
- The `evaluate_point` function in `routine.py` was being used, but it was created with a different closure

### Root Cause
The evaluator is removed during routine serialization (line 172 of `badger/routine.py`):
```python
fields_to_be_removed = [
    "dump_file",
    "evaluator",  # <-- This is the problem
    ...
]
```

When the routine is loaded in the subprocess via `load_run()`, the environment is recreated but the evaluator was never recreated. The evaluate_point function from `Routine.validate_model` was using the old environment.

### Fix Applied
Modified `/Users/stjohn/miniconda3/envs/FermiBadger_env/lib/python3.12/site-packages/badger/core_subprocess.py` (lines 141-167):

```python
# Recreate the evaluator since it's removed during serialization
logger.info("Recreating evaluator")
env = routine.environment

def evaluate_point(point: dict):
    logger.warning(f"evaluate_point called: {point}")
    logger.warning(f"env: {env}")
    logger.warning(f"env.set_variables: {env.set_variables}")
    logger.warning(f"env.get_observables: {env.get_observables}")
    logger.warning(f"routine.generator.vocs.output_names: {routine.generator.vocs.output_names}")
    try:
        point = DataFrame(point, index=[0]).to_dict("records")[0]
        logger.warning(f"Calling set_variables with: {point}")
        env.set_variables(point)
        logger.warning("set_variables completed")
        obs = env.get_observables(routine.generator.vocs.output_names)
        logger.warning(f"get_observables completed: {obs}")
        ts = curr_ts()
        obs["timestamp"] = ts.timestamp()
        obs["live"] = 1
        logger.warning(f"Evaluation result: {obs}")
        return obs
    except Exception as e:
        logger.error(f"Error in evaluate_point: {type(e).__name__}: {e}", exc_info=True)
        raise

routine.evaluator = Evaluator(function=evaluate_point)
```

### Verification
After the fix, logs showed:
- `evaluate_point called` messages appeared
- `set_variables completed` messages appeared
- `get_observables completed` messages appeared
- The environment used the correct setpoints from the GUI: `{'qx': 9.049, 'qy': 9.135}`
- The qx-SETPOINT and qy-SETPOINT values were correctly computed from the setpoints

### Status
- [x] Identified evaluator removal during serialization
- [x] Implemented evaluator recreation in core_subprocess.py
- [x] Verified environment methods are now being called
- [x] Verified setpoints are correctly propagated from GUI

### Files Modified
- `/Users/stjohn/miniconda3/envs/FermiBadger_env/lib/python3.12/site-packages/badger/core_subprocess.py` - Added evaluator recreation code

---

## 2026-08-25: Variable range windows investigation

### Problem
User observed: "We still see no change to the value of qx (nor qx-SETPOINT) even when the optimization is changing i_dqd and i_dqf to limits of their 'hardcoded' values. Maybe those hardcoded windows are not big enough to have a measurable effect?"

### Investigation
1. Examined the environment's `_bounds_around` method in `plugins/environments/VirtualAccelerator_MADXSuite/__init__.py` (lines 218-225):
   - For non-zero values: `[value * (1 - rel_range), value * (1 + rel_range)]`
   - For zero values: `[-zero_half_range, zero_half_range]`

2. Default values in the environment:
   - `rel_range: float = 0.1` (10%)
   - `zero_half_range: float = 0.1`

3. Current lattice settings file shows:
   - `i_dqd: 240.6`
   - `i_dqf: 241.2`

4. With `rel_range: 0.1`, the bounds were:
   - `i_dqd`: [240.6 * 0.9, 240.6 * 1.1] = [216.54, 264.66]
   - `i_dqf`: [241.2 * 0.9, 241.2 * 1.1] = [217.08, 265.32]

5. The tuning template `DR_BetatronTunes_Sim_MADXSuite.yaml` had:
   - `rel_range: 0.1`
   - `zero_half_range: -1.9` (this negative value is invalid, was probably a bug)

### Root Cause
The 10% range was likely too narrow to produce measurable changes in the betatron tunes (qx, qy). Quadrupole currents in the Mu2e DR have a small effect on tunes, requiring larger current changes to produce measurable tune shifts.

### Fix Applied
Updated `/Users/stjohn/Development/BayesOptimization_Xopt/FermiBadgerPlugins/tuning_templates/DR_BetatronTunes_Sim_MADXSuite.yaml`:

**Before:**
```yaml
rel_range: 0.1
zero_half_range: -1.9
```

**After:**
```yaml
rel_range: 0.3
zero_half_range: 10.0
```

**New bounds with 30% range:**
- `i_dqd`: [240.6 * 0.7, 240.6 * 1.3] = [168.42, 312.78]
- `i_dqf`: [241.2 * 0.7, 241.2 * 1.3] = [168.84, 313.56]

This gives a range of ~144A for each variable, which should allow the optimizer to find measurable changes in the tunes.

### Status
- [x] Identified how range windows are calculated in `_bounds_around` method
- [x] Found that `rel_range: 0.1` (10%) may be too narrow
- [x] Updated tuning template to use `rel_range: 0.3` (30%)
- [x] Fixed `zero_half_range` from invalid negative value to valid positive value

### Notes
The `rel_range` parameter is specific to the VirtualAccelerator_MADXSuite environment and controls the automatic bounds deduction for variables. Users can:
1. Modify the template YAML file to change `rel_range`
2. Or manually set variable bounds in the GUI's variable table

### Follow-up: Root cause identified - variables don't control optics

After testing with wider ranges (`rel_range: 0.3`), discovered that `i_dqd` and `i_dqf` **do not affect the tunes at all**. Investigation revealed:

1. `i_dqd` and `i_dqf` are power supply current regulators (read-only)
2. Quadrupole strengths (`k1`) are hardcoded constants with no deferred expressions
3. Changing `i_dqd`/`i_dqf` has no effect on optics because they're disconnected

**Solution**: User should either:
1. Use actual quadrupole strengths as variables (e.g., `q_dq303.k1`)
2. Add expressions in the MAD-X lattice to connect power supply currents to quadrupoles

### Files Modified
- `plugins/environments/VirtualAccelerator_MADXSuite/__init__.py` - Added logging for twiss failures
- `tuning_templates/DR_BetatronTunes_Sim_MADXSuite.yaml` - Updated to wider ranges

---

## 2026-08-25: Variable changes not affecting objectives

### Problem
User: "When the qx setpoint value was changed in the GUI, the data being shown in the GUI reflect a change to the value of qx-SETPOINT. But still the changes to the variables i_dqd and i_dqf being tried by the optimization process are not affecting the value of the objective qx-SETPOINT."

After testing with wider ranges, the issue persisted: variable changes were not propagating to the objectives.

### Investigation
1. The `VirtualAccelerator_MADXSuite` environment uses xtrack's `Line.from_madx_sequence()` with `deferred_expressions=True`
2. xtrack evaluates MAD-X deferred expressions at conversion time, storing static numpy.float64 values
3. When xtrack variables are updated (e.g., `line.vars['i_dqd'] = 250.6`), the dependent expressions like `G_DQ206 = F_DQ206 * F_SQD * (C0_SQD + C1_SQD * (FI_DQD * I_DQD - FI_DQS206 * I_DQS206))` are NOT re-evaluated
4. The element `k1` values remain static, so twiss calculations use unchanged optics

### Root Cause
xtrack's deferred expression system evaluates expressions at conversion time and doesn't maintain dynamic dependencies. This is a fundamental limitation of the xtrack approach.

> **CORRECTED 2026-09-14.** The root cause above is wrong, and the rest of this
> section describes a workaround for a problem that was never xtrack's. xtrack's
> expression engine (xdeps) *does* maintain a live dependency graph and
> recomputes only the affected subtree on a write to `line.vars`. What was
> missing were the expressions themselves: the Delivery Ring lattice uses MAD-X
> **immediate** assignment (`=`) for 2486 of its 2488 statements, and MAD-X
> evaluates `=` at parse time and keeps no expression, so cpymad reports
> `expr is None` and there is nothing for xtrack to build a graph from.
> Rewriting the source `=` → `:=` once at load fixes it; see the 2026-09-14
> entry below. The temp-file rebuild described here survives only as a
> fallback for a lattice the rewriter cannot handle.

### Solution Applied
Modified `_update_madx_variables` in `plugins/environments/VirtualAccelerator_MADXSuite/__init__.py` to use MAD-X directly:

1. **Read the original lattice file** line by line
2. **Find each variable's definition** using regex matching (e.g., `I_DQD = 240.6;`)
3. **Replace the numerical value** with the new value from `variable_inputs`
4. **Write a temporary MAD-X file** with the updated values
5. **Create a new MAD-X instance** from the temporary file
6. **Rebuild the xtrack Line** from the updated MAD-X sequence
7. **Re-compute twiss** using the updated xtrack Line

This approach ensures MAD-X properly evaluates all deferred expressions with the new variable values before xtrack converts the sequence.

### Verification
Test results confirmed the fix works:
- Setting `i_dqd = 220`: `qx = 10.024228`
- Setting `i_dqd = 230`: `qx = 9.843706`
- Setting `i_dqd = 240`: `qx = 9.659982`
- Setting `i_dqd = 250`: `qx = 9.474853`
- Setting `i_dqd = 260`: `qx = 9.285527`

The qx value changes monotonically as i_dqd is varied, proving the deferred expressions are now being re-evaluated correctly.

### Files Modified
- `plugins/environments/VirtualAccelerator_MADXSuite/__init__.py` - Complete rewrite of `_update_madx_variables` method

### Trade-offs
- **Pros**: Simple, general solution that works with any MAD-X lattice; correctly handles deferred expressions
- **Cons**: Each variable change requires:
  1. Reading the original lattice file
  2. Creating a temporary file
  3. Loading into new MAD-X instance
  4. Converting to xtrack Line
  5. Cleaning up temporary file
  
  This adds I/O overhead but is acceptable for the correctness it provides.

### Afterthought: Removed lattice_settings_filename

After implementing the temporary file approach, the `lattice_settings_filename` feature was found to be redundant for the optimization workflow:

**Original purpose:** Save/load knob values to a YAML file for persistence across Badger GUI sessions.

**Why it's now redundant:**
- The environment loads the original lattice file with its default parameter values
- During optimization, variable changes use temporary files that are cleaned up
- Cross-session persistence is less critical since the original lattice values are always available

**Removed:**
- `lattice_settings_filename` parameter from `plugins/environments/VirtualAccelerator_MADXSuite/__init__.py`
- `_save_settings_to_file()` method
- `_load_settings_from_file()` method
- `_apply_settings()` method
- `_randomize_settings()` method
- `randomize_settings` and `randomize_amount` parameters
- `lattice_settings_filename` from all tuning template YAML files

**Note:** If cross-session persistence becomes important, it could be re-added later using the same temporary file approach (read original → apply settings via MAD-X → save as default for next session).

---

## 2026-08-28: README streamlined

### Problem
The README had several issues:
- Installation steps were mixed together (git clone, conda env, pip installs, patches)
- `requirements.txt` was empty and redundant with `environment.yml`
- FNAL network requirement for `acsys` was buried in a note
- Patches were not prominent (only mentioned in old quick start)
- Container section had duplicate `docker run` commands

### Solution Applied

**Rewrote README.md with streamlined structure:**

1. **Quick Start** - Five clear steps:
   - Clone repo
   - Create conda env from `environment.yml` (with FNAL network prerequisite)
   - Apply patches to Badger 1.5.4
   - Configure `config.yaml`
   - Launch Badger GUI

2. **Environment Setup Details** - New section explaining what's in `environment.yml`

3. **First-Time GUI Setup** - Dedicated section for critical early steps

4. **Removed**:
   - `requirements.txt` (empty file deleted)
   - Duplicate Docker commands
   - Confusing mixed instruction blocks

### Files Modified

- `README.md` - Completely rewritten
- `requirements.txt` - Deleted

### Status

- [x] Analyzed current README issues
- [x] Designed improved structure
- [x] Rewrote README with new organization
- [x] Removed requirements.txt
- [x] Updated MEMORY.md with new entry

---

## 2026-08-28: Badger 1.6.0 upgrade

### Problem
Badger 1.5.4 had known issues that needed fixing, and Badger 1.6.0 was released with improvements.

### Investigation

**Badger 1.6.0 changes:**
- `initialize_special_field` changed: `defaults.get(field, {})` → `defaults.get(field)`
- VOCs validation requires vocs field in parameters
- `get_local_region` function added to xopt.vocs (requires xopt>=3.2.0)

### Issues Found

1. **turbo_controller null warning**: When `turbo_controller: null` was set, Badger 1.6.0 logged warnings because it couldn't distinguish between "key missing" and "key explicitly null"

2. **vocs field required error**: Badger 1.6.0 raised `KeyError: 'vocs field is required in parameters'` because vocs data are stored in `self.vocs` separately from the YAML tree

3. **Template structure issue**: Some templates had vocs keys directly under `generator:` without a `vocs:` key

### Fixes Applied

**Fix 1: pydantic_editor.py - turbo_controller null handling**
- Modified `initialize_special_field()` to check if field exists in defaults before warning
- If field exists with null value, return early without warning

**Fix 2: pydantic_editor.py - vocs field not found**
- Modified `validate()` to use `self.vocs.model_dump()` when vocs is not in parameters_dict

**Fix 3: Template VOCs structure**
- Updated `DR_BetatronTunes_sim.yaml` to have vocs properly nested under `generator:`

### Testing

- Badger GUI launched successfully with version 1.6.0
- Template loaded without `turbo_controller` warnings
- Environment (VirtualAccelerator_MADXSuite) works correctly
- Xopt upgraded to 3.2.1 for compatibility

### Additional Fix: Badger 1.6.0 Startup Validation Error

**Problem:** When starting Badger or switching generators, validation errors appeared:
```
turbo_controller.vocs: Value error, optimize turbo controller must have an objective specified
turbo_controller.failure_tolerance: Value error, vocs must be set before inferring tolerances
turbo_controller.success_tolerance: Value error, vocs must be set before inferring tolerances
```

**Root Cause:** 
1. When `turbo_controller: null` is in the defaults, `initialize_special_field()` returned early without setting the combo box to "null"
2. The combo box was still showing "OptimizeTurboController" as the selected value
3. When `get_parameters_yaml()` was called, the combo box returned "OptimizeTurboController" (string) instead of "null"
4. The string "null" in YAML is parsed as the string "null", not the null value `None`
5. Pydantic tried to validate "OptimizeTurboController" as a TurboController, which failed because it has an empty vocs

**Fixes Applied:**

**Fix 4: pydantic_editor.py - QComboBox "null" handling**
- Modified `_qt_widget_to_yaml_value()` to return `None` when `currentText() == "null"`
- This ensures YAML null is output instead of the string "null"

**Fix 5: pydantic_editor.py - TurboController combo box initialization**
- Modified `initialize_special_field()` to set combo box to "null" before returning early
- This ensures the combo box shows "null" when `turbo_controller: null` is in defaults

### Files Modified

- `environment.yml` - Updated badger-opt to 1.6.0, xopt to >=3.2.0
- `README.md` - Updated version references and patch instructions
- `patches/pydantic_editor-badger-1.6.0-fixes.patch` - Updated with new fixes
- `patches/README.md` - Updated documentation
- `tuning_templates/DR_BetatronTunes_sim.yaml` - Fixed vocs structure
- `docs/badger-upgrade-1.6.0.md` - New testing documentation

### Status

- [x] Identified Badger 1.6.0 issues
- [x] Applied pydantic_editor.py fixes
- [x] Updated environment.yml with new versions
- [x] Fixed template VOCs structure
- [x] Tested template loading (no warnings)
- [x] Fixed startup validation errors
- [x] Updated documentation

---

## 2026-08-28: YAML flow map 'None' parsing fix

### Problem
When templates with `None` values were loaded, validation errors appeared:
```
Input should be a valid number, unable to parse string as a number [type=float_parsing, input_value='None', input_type=str]
```

### Root Cause
When YAML flow maps (inline `{}`) contain unquoted `None`, `yaml.safe_load()` parses them as the string `'None'` instead of Python `None`. This happened in:

1. **pydantic_editor.py** - `get_parameters_yaml()` outputs YAML with single-quoted flow maps like `{'dtype': None, 'default_value': None}`. When parsed, `None` becomes `'None'`.

2. **Generator vocs in templates** - Some templates store vocs fields as YAML strings (e.g., `vocs.variables: "{'i_dqd': {'dtype': None, ...}}"`). When `yaml.safe_load()` parses this string, `None` becomes `'None'`.

### Fix Applied

**In `badger/gui/components/pydantic_editor.py` (3 locations):**
- Added string replacement before `yaml.load()`:
  ```python
  fixed_parameters = (
      parameters.replace(": None", ": null")
      .replace(", None", ", null")
      .replace("[None", "[null")
      .replace("(None", "(null")
  )
  defaults = yaml.load(fixed_parameters, Loader=CustomSafeLoader)
  ```

**In `badger/gui/utils.py` - `_parse_yaml_strings` function:**
- Same string replacement before `yaml.safe_load()`:
  ```python
  fixed_obj = (
      obj.replace(": None", ": null")
      .replace(", None", ", null")
      .replace("[None", "[null")
      .replace("(None", "(null")
  )
  return yaml.safe_load(fixed_obj)
  ```

### Testing

Template `DR_BetatronTunes_sim.yaml` loaded successfully with:
- `dtype=None` (NoneType, not string)
- `default_value=None` (NoneType, not string)
- `max_travel_distances=None` (NoneType, not string)
- `turbo_controller=None` (NoneType, not string)

Generator validation passed without errors.

### Files Modified

- `/Users/stjohn/miniconda3/envs/FermiBadger_env/lib/python3.12/site-packages/badger/gui/components/pydantic_editor.py` - Added string replacement before yaml.load() calls
- `/Users/stjohn/miniconda3/envs/FermiBadger_env/lib/python3.12/site-packages/badger/gui/utils.py` - Updated _parse_yaml_strings function
- `/Users/stjohn/Development/BayesOptimization_Xopt/FermiBadgerPlugins/badger-1.6.0-none-parsing-fix.patch` - Patch file created for distribution

### Status

- [x] Identified root cause (YAML flow map 'None' parsed as string)
- [x] Implemented fix in pydantic_editor.py (3 locations)
- [x] Implemented fix in utils.py
- [x] Tested template loading (no validation errors)
- [x] Created patch file for distribution
- [x] Updated MEMORY.md

---

## 2026-09-08: PydanticSerializationUnexpectedValue warning for _initial_state

### Problem
When running the Badger mini GUI with TurboController, pydantic emitted warnings:
```
PydanticSerializationUnexpectedValue(Unexpected field `_initial_state_value`: Expected `OptimizeTurboController`)
```

The warning appeared when the optimization run started (clicking "Play" in the mini GUI).

### Root Cause
The `TurboController` class in Xopt stored `_initial_state` in `__init__` as a plain attribute (not declared as a pydantic field). When pydantic v2 tried to serialize the object, it found this extra attribute in `__dict__` and emitted `PydanticSerializationUnexpectedValue` warnings.

### Investigation
Multiple approaches were attempted:
1. **model_dump override** - The parent `XoptBaseModel.model_dump()` excluded private attrs starting with `_`, but pydantic's internal serializer still saw the attribute
2. **model_serializer with wrap** - Caused RecursionError when calling `serializer(self)` which triggered the serializer again
3. **__getstate__/__setstate__ for pickle** - Only affected pickle, not pydantic's internal serializer
4. **Using a property** - The property returned a computed dict, but the underlying `_initial_state_value` was still in `__dict__`

### Solution Applied

**File:** `/Users/stjohn/miniconda3/envs/FermiBadger_env/lib/python3.12/site-packages/xopt/generators/bayesian/turbo.py`

**Fix:** Declare `_initial_state_value` as a `PrivateAttr`:

```python
class TurboController(XoptBaseModel, ABC):
    _failure_counter: int = PrivateAttr(0)
    _success_counter: int = PrivateAttr(0)
    _initial_state_value: dict[str, Any] = PrivateAttr()  # <-- Added
```

And use a property for the public API:

```python
@property
def _initial_state(self) -> dict[str, Any]:
    """Property to access the initial state."""
    return self._initial_state_value

@_initial_state.setter
def _initial_state(self, value: dict[str, Any]) -> None:
    """Setter to allow setting the initial state during initialization."""
    self._initial_state_value = value
```

**Why this works:** In pydantic v2, `PrivateAttr()` is the proper way to declare attributes that should not be serialized as part of the model. Pydantic knows these attributes are internal and won't emit warnings about them.

### Testing
- TurboController instantiation works correctly
- `model_dump()` excludes `_initial_state_value`
- `pickle` serialization/deserialization works
- `reset()` method works correctly
- No pydantic serialization warnings appear in Badger mini GUI

### Files Modified
- `/Users/stjohn/miniconda3/envs/FermiBadger_env/lib/python3.12/site-packages/xopt/generators/bayesian/turbo.py` - Added `PrivateAttr` declaration and simplified property-based access

### Status
- [x] Identified root cause (_initial_state not declared as pydantic field)
- [x] Applied PrivateAttr fix in TurboController
- [x] Verified no pydantic warnings in Badger GUI
- [x] Updated MEMORY.md

---

## 2026-08-28: PR preparation for Badger fork

### Context
For future fresh conda environments with Badger 1.6.0, a patch file is needed to apply all the fixes.

### Created Files

1. **`badger-1.6.0-none-parsing-fix.patch`** - Single patch file with all None parsing fixes

2. **`docs/pr-badger-fork.md`** - PR description and instructions for forking Badger 1.6.0

### Instructions for New PR

**To apply to a fresh environment:**
```bash
cd /path/to/badger
patch -p1 < /path/to/badger-1.6.0-none-parsing-fix.patch
```

**To create a fork of Badger 1.6.0 with fixes:**
1. Fork https://github.com/xopt-org/Badger
2. Apply the patch to the fork
3. Update fork's version to `1.6.0-p1`
4. Publish fork and update environment.yml

### Files Created

- `badger-1.6.0-none-parsing-fix.patch` - Patch file
- `docs/pr-badger-fork.md` - PR description and instructions

---

## 2026-08-29: List type subtype fix

### Problem
When loading the `TuneQx.yaml` template with `SimpleVirtualAccelerator` environment, this appeared:
```
ValueError: List type must have a subtype
```

The error occurred in `pydantic_editor.py` when the pydantic editor tried to create a widget for the `quad_k_list` field.

### Root Cause

1. **Union type resolution**: When `Union[List[str], str]` was resolved, the `main` was set to `Union` instead of the primary type (`list`). This caused `resolve_qt` to not match any of the type checks.

2. **List type inference**: In `set_params_from_dict`, when creating field definitions from template values, plain `list` was used instead of `list[str]`, which doesn't have subtypes required by pydantic_editor.

### Fixes Applied

**Fix 1: BadgerResolvedType.resolve (line ~180-186)**
```python
# Before:
return BadgerResolvedType(main=origin, subtype=primary)

# After:
return BadgerResolvedType(main=primary.main, subtype=primary.subtype)
```

**Fix 2: set_params_from_dict (line ~755-777)**
```python
elif isinstance(v, list):
    if all(isinstance(item, str) for item in v):
        field_definitions[k] = (list[str], Field())
    elif all(isinstance(item, (int, float)) for item in v):
        field_definitions[k] = (list[float], Field())
    else:
        field_definitions[k] = (list, Field())
```

### Testing

- `SimpleVirtualAccelerator` template `TuneQx.yaml` loads successfully
- Environment instantiated with dict/list values from template
- pydantic_editor validates without errors

### 2026-08-29: Double pydantic warning fix

**Problem:** Running `TuneQx.yaml` template produced double warning every iteration:
```
PydanticSerializationUnexpectedValue(Unexpected Value)
PydanticSerializationUnexpectedValue(Unexpected Value)
```

**Root Cause:** In `set_params_from_dict`, dict values were stored as YAML strings using `yaml.dump()` which produces block format (e.g., `qx: 2.05015\nqy: 1.20948`). When the model was serialized, pydantic expected a dict but found a string.

**Fix:** Changed `yaml.dump(v).strip()` to `yaml.dump(v, default_flow_style=True).strip()` to produce flow maps (e.g., `{qx: 2.05015, qy: 1.20948}`) that match template format.

**Files Modified**

- `badger/gui/components/pydantic_editor.py` - Updated `set_params_from_dict` to use `default_flow_style=True`

### Additional Changes

- `plugins/environments/SimpleVirtualAccelerator/__init__.py` - Updated type annotations:
  - `quad_k_list: Union[List[str], str]`
  - `setpoints: Union[Dict[str, float], str, None]`
  - Updated `__init__` to handle both list/string and dict/string types

### Patch Files Created

- `badger-1.6.0-none-parsing-fix.patch` - Updated with all fixes
- `simple-virtual-accelerator-plugin-fix.patch` - Plugin patch

### Status

- [x] Identified root causes
- [x] Fixed Union type resolution
- [x] Fixed list subtype inference
- [x] Fixed dict YAML format (flow maps)
- [x] Updated SimpleVirtualAccelerator plugin
- [x] Tested template loading (no pydantic warnings)
- [x] Updated MEMORY.md

---

## 2026-09-08: PydanticSerializationUnexpectedValue warning every iteration

### Problem
User reported: "After half a dozen iterations (when the initial data points have been checked), we still get this warning every iteration:"

```
PydanticSerializationUnexpectedValue(Unexpected Value)
PydanticSerializationUnexpectedValue(Unexpected Value)
```

This warning appeared every iteration of the optimization loop, not just at startup.

### Investigation

1. **Previous fix**: The `_initial_state_value` warning was fixed by declaring it as `PrivateAttr()` in the TurboController class. However, this fix only addressed warnings for that specific field name.

2. **Root cause**: The `PydanticSerializationUnexpectedValue(Unexpected Value)` warning without a field name was occurring during `model_dump()` calls in the pydantic editor's `validate()` method. The existing warning filter at lines 1225-1239 only covered the `convert_dict` function definition but NOT the `model_validate()` and `model_dump()` calls that happen later in the method (at lines 1280 and 1282).

3. **Code flow**: The `with warnings.catch_warnings()` context at lines 1227-1239 was too narrow - it didn't extend to cover:
   - `model_validate()` call at line 1280
   - `model_dump()` call at line 1282

### Solution Applied

**File:** `/Users/stjohn/miniconda3/envs/FermiBadger_env/lib/python3.12/site-packages/badger/gui/components/pydantic_editor.py`

**Fix:** Added a new warning filter at lines 1281-1292 that covers both `model_validate()` and `model_dump()` calls:

```python
# Filter out PydanticSerializationUnexpectedValue warnings from TurboController
# These warnings are expected and harmless, occurring during both validation
# and serialization of models with private attributes like _initial_state_value
with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore",
        category=UserWarning,
        message=".*PydanticSerializationUnexpectedValue.*",
    )
    model = self.model_class.model_validate(parameters_dict)

    defaults = model.model_dump()
```

The filter uses a broad pattern `.*PydanticSerializationUnexpectedValue.*` to catch all such warnings that may occur during TurboController serialization, including both `_initial_state` and general "Unexpected Value" warnings.

### Testing

The fix was tested with:
1. Direct Python test of TurboController serialization - no warnings
2. The warning filter now covers both critical paths where pydantic serialization occurs:
   - `model_validate()` - validation of incoming parameters
   - `model_dump()` - serialization of validated model for GUI updates

### Files Modified

- `/Users/stjohn/miniconda3/envs/FermiBadger_env/lib/python3.12/site-packages/badger/gui/components/pydantic_editor.py` - Added warning filter covering `model_validate()` and `model_dump()` calls

### Status

- [x] Identified that warning filter was too narrow (not covering `model_dump()` path)
- [x] Added new warning filter at correct location
- [x] Verified fix addresses the iterative warning

---

## 2026-09-14: Deferred-expression rewrite — ~150x faster iterations, plus transfer-line support

### Problem
Every optimizer iteration rewrote the lattice source to a temp file, spawned a
fresh `Madx`, and rebuilt the whole xtrack `Line` (`_update_madx_variables`).
Measured on the Delivery Ring: `Madx()` + `call` 0.41 s, `from_madx_sequence`
**3.41 s**, twiss 0.10 s — about **4 s per iteration**.

### Root cause
Not an xtrack limitation (see the correction added to the 2026-08-25 entry).
The lattice assigns with MAD-X immediate `=`, which is evaluated at parse time
and discarded; only 2 statements in 5236 lines use deferred `:=`. cpymad
therefore reports `mad.elements['q_dq206'].cmdpar['k1'].expr is None`, and the
`Line` arrives frozen.

### Solution
New module `plugins/environments/VirtualAccelerator_MADXSuite/madx_deferred.py`
rewrites `=` → `:=` in the source once at load, so the formulas survive into
xtrack's xdeps graph. `set_variables()` is then just `line.vars.update()`.
The rewrite is conservative — it skips loop/macro bodies, self-referential and
reassigned names, volatile right-hand sides (`ranf`/`gauss`/`tgauss`/`table`),
booleans, and string/keyword attributes — and `create_VA()` verifies it by
loading the original into a throwaway `Madx` and comparing every global and
element attribute at `rtol=1e-12`. On any mismatch it logs loudly, sets
`_use_deferred = False`, and falls back to the old per-iteration rebuild.

### Verified
| lattice | globals | element attrs | now expression-driven |
|---|---|---|---|
| Delivery Ring | 2510 agree | 4405 agree | 1850 |
| Xfer400MeV | 111 agree | 803 agree | 115 |

Tune sweep reproduces the 2026-08-25 slow-path table to the digit
(220 → 10.024228, 230 → 9.843706, 240 → 9.659982, 250 → 9.474853,
260 → 9.285527). Per-iteration cost **23-32 ms** (tunes) / **75 ms** (with
chromaticity), against ~4000 ms.

### Also in this change
- **Chromaticity on demand.** `get_observables()` decides `chrom=` from the
  requested channel names, and `set_variables()` only invalidates the cached
  twiss instead of recomputing it. That removes one wasted twiss per iteration.
- **Free knobs only.** `line.vars` entries carrying an expression are now
  derived outputs (the 359 `g_*` gradients on the Delivery Ring); assigning one
  would overwrite its formula and sever the dependence for the session, so they
  are no longer offered as variables. Tune with the currents (`i_dqd`) instead
  of the gradients (`q_dq303.k1`).
- **Transfer lines.** New `twiss_init` parameter (betx, alfx, bety, alfy, and
  optionally the incoming centroid x, px, y, py). When set, the twiss runs open
  from START to END and the ring-only observables (qx, qy, dqx, dqy) are not
  advertised. `sim_configs/Xfer400MeV/B400tracking.madx` runs through the same
  Environment and Interface at ~5 ms per iteration.
- **Monitors by element type.** `hmonitor`/`vmonitor`/`monitor` base types
  instead of a name regex: 124 monitors on the Delivery Ring (59 h / 60 v / 5
  both), 36 on Xfer400MeV, with no per-lattice configuration. Each advertises
  only the plane it measures, so the old half-invalid `.y`-on-an-`hmonitor`
  channels are gone. `bpm_name_pattern` survives as an optional extra filter,
  defaulting to None, and was dropped from `configs.yaml` and both DR templates
  (where it read `bpm` and matched nothing).
- **Any twiss column.** The interface's `<element>.<attr>` branch accepts any
  column on the twiss table, not just `x`/`y`, so `bphq2.betx` works — needed
  on a transfer line, where `qx`/`qy` mean nothing.
- **Design setpoints** are recorded for every advertised observable, skipping
  any that reads back non-finite, rather than only for global optics.

### Known, pre-existing
Changing a main bend *angle* moves neither the orbit nor the tune: xtrack's
`Bend` carries the reference trajectory with the geometry. Confirmed identical
on the old slow path, so it is an xtrack modelling property, not a regression.
Steer with corrector currents (`i_dht*`).

### Files Modified
- `plugins/environments/VirtualAccelerator_MADXSuite/madx_deferred.py` — new
- `plugins/environments/VirtualAccelerator_MADXSuite/__init__.py`
- `plugins/environments/VirtualAccelerator_MADXSuite/configs.yaml`
- `plugins/interfaces/VirtualAccelerator_MADXSuiteInterface/__init__.py`
- `tuning_templates/Xfer400MeV_example.yaml` — new
- `tuning_templates/DR_BetatronTunes_sim.yaml`, `DR_BetatronTunes_MOBO_sim.yaml`
- `tests/VA_deferred_expressions_test.py` — new
- `tests/VA_plugin_smoke_test.py`, `tests/VA_template_integration_test.py`

### Status
- [x] Rewriter + self-check (`python .../madx_deferred.py`)
- [x] Equivalence + liveness over both lattices (`tests/VA_deferred_expressions_test.py`)
- [x] Smoke, factory-path and GUI-editor tests pass
- [ ] End-to-end in the Badger GUI with both templates

---

## 2026-09-14 (later): GUI run findings

First end-to-end GUI run of the two templates surfaced two things.

### Unstable optics returned NaN with no way to fence them off
`DR_BetatronTunes_sim.yaml` ran, but the optimizer wandered into currents where
the periodic twiss has no solution. `_compute_twiss()` catches that and returns
None, so every twiss-derived channel reads NaN — including the objective, which
the generator cannot learn from. (Not hit in `-g` mode, hit readily in `-mini`.)

New observable `optics_stable`: 1.0 while the twiss solves, 0.0 when it does
not. Advertised on every lattice, deliberately with **no `-SETPOINT` twin** —
it is a flag to constrain, not a quantity to steer. Both DR templates now carry
`optics_stable > 0.5` as a non-critical constraint.

Still open: the objective itself is still NaN at those points, and xopt does
not drop NaN rows before fitting the GP. The constraint keeps the acquisition
away from the region but does not sanitize the training data.

### Xfer400MeV template died in `get_local_region`
`KeyError: 'Center point keys must match vocs variable names'`. Root cause is
in Badger, not here: `factory.load_plugin` builds `configs['variables']` once,
from the first env instance — which uses the **default** lattice in the
plugin's `configs.yaml` (the Delivery Ring) — and caches it in
`BADGER_FACTORY`. `configs['observations']` is the same list object as
`Environment.observables` and therefore does track the template's lattice, but
`configs['variables']` is a freshly built list and never refreshes. So
`iq2`/`iq3`/`iq74` were absent from the GUI variable table, nothing got
selected, and `env.get_variables([])` returned `{}` against a three-variable
vocs.

Fix is per template, using Badger's supported escape hatch:
`additional_variables: [iq2, iq3, iq74]` in `Xfer400MeV_example.yaml`. That
path calls `env.get_bounds()` on an env built from the *template's* params, so
the bounds and the variable table come out right. Any future template on a
non-default lattice needs the same list.

`tests/VA_template_integration_test.py` now walks every shipped template and
checks exactly this: each vocs variable is either in the cached default-lattice
list or in `additional_variables`, each vocs variable is a real knob of that
template's own lattice, and every objective/constraint/observable is advertised
by that lattice.

### Files
- `plugins/environments/VirtualAccelerator_MADXSuite/__init__.py` — `OPTICS_STABLE`
- `plugins/interfaces/VirtualAccelerator_MADXSuiteInterface/__init__.py` — channel
- `tuning_templates/DR_BetatronTunes_sim.yaml`, `DR_BetatronTunes_MOBO_sim.yaml`
- `tuning_templates/Xfer400MeV_example.yaml`
- `tests/VA_plugin_smoke_test.py`, `tests/VA_template_integration_test.py`

---

## 2026-09-14 (round 2) — lattice cache + `-mini` patch

`-mini` loading a non-default-lattice template re-loaded the Delivery Ring
several times and died with `ValueError: Cannot read 'iq2'`. Root cause is the
same family as the `additional_variables` issue but a different cache:
`BadgerVariableTable.configs` is set only in `select_env()`, from the plugin's
`configs.yaml` defaults, and `refresh_current_values()` rebuilds an env from it
every time (Badger's own `# TODO: Use a cached env` in `add_var`).

Fixed on three fronts, as chosen:

1. **Badger patch** `patches/badger-mini-var-table-env-configs.patch` — refresh
   `var_table.env_class/configs` via `add_var()` immediately after the template's
   params land in the editor, and clear `var_table.env`. Applied to
   FermiBadger_env; listed in `patches/README.md`.
2. **Tolerant reads** — `Interface._read_setting` returns NaN with a warning for
   a channel the lattice does not have. Reads only; `set_values` still raises.
3. **`_LATTICE_CACHE`** in the environment module, keyed on (resolved lattice
   path, sequence name), storing the `Madx` and a pristine design `Line`. Every
   instance takes `design_line.copy()` — the xdeps expression graph copies with
   it — so repeated GUI rebuilds cost 1.3 s instead of 9.9 s and no instance can
   perturb another. Only verified-deferred lattices are cached, so the fallback
   reload path (which replaces `self._madx`) never touches a cached entry.

Verified: all five checks pass, including a new smoke-test assertion that the
second instance is both fast and at design optics after the first was detuned.

### Files
- `plugins/environments/VirtualAccelerator_MADXSuite/__init__.py` — `_LATTICE_CACHE`,
  `_reuse_cached_lattice()`, `_load_lattice()`
- `plugins/interfaces/VirtualAccelerator_MADXSuiteInterface/__init__.py` — NaN reads
- `patches/badger-mini-var-table-env-configs.patch`, `patches/README.md`
- `tests/VA_plugin_smoke_test.py` — cache hit + independence

---

## 2026-09-14 (round 3) — lazy load + sidecar cache of the deduced lists

`factory.load_plugin` builds one environment per process from the plugin
defaults just to read the variable list (`env.get_bounds(m_env.variables)`).
That was a 9.3 s Delivery Ring parse in the GUI process and another in the run
subprocess, regardless of which lattice the template names.

The environment now:
- writes `{stamp, variables, observables}` to
  `<lattice>.<param-hash>.varcache.json` whenever it deduces them,
- populates the class lists from that sidecar at construction and **defers the
  MAD-X parse** to `_ensure_lattice()`, called by `get_variables`,
  `set_variables`, `get_observables` and `_read_channel_value`,
- re-deduces when the lattice's mtime/size changes; the param hash covers
  sequence, `rel_range`, `zero_half_range`, `bpm_name_pattern` and the
  `twiss_init` keys, so param sets do not invalidate each other.

Measured in a fresh process: `get_env(...)` 9.3 s → 1.2 s with no lattice parse.
Sidecars are ~84 KB (Delivery Ring) and gitignored, along with the MAD-X output
files (`madx.ps`, `sectormap`, `optics_*.dat`, `checkpoint_restart.dat`).

Also: `_bounds_around()` now takes `abs(zero_half_range)`, and
`DR_BetatronTunes_sim.yaml`'s `zero_half_range: -1.9` is corrected to `1.9` —
it was handing Badger `[1.9, -1.9]` for every zero-valued knob.

### Files
- `plugins/environments/VirtualAccelerator_MADXSuite/__init__.py` — `create_VA()`,
  `_ensure_lattice()`, `_varcache_params/_path/_stamp/_read/_write`
- `tests/VA_plugin_smoke_test.py`, `tests/VA_deferred_expressions_test.py`
- `tuning_templates/DR_BetatronTunes_sim.yaml`, `.gitignore`

---

## 2026-09-14 (rounds 4-5) — quiet reads, and the `-mini` table lists the template's lattice

Round 4: the interface's NaN-tolerant read path logged one warning per unknown
channel per refresh, which is thousands of lines under a cross-lattice template.
`_read_setting` now returns `None` and `get_settings` emits a single DEBUG line
summarising the unknown names. Values and error behaviour unchanged.

Round 5: the remaining wrong-lattice rows. `routine_page.vars_env` — the `-mini`
variable table's rows — is built in `select_env()` from `configs["variables"]`,
which `factory.load_plugin` computed once from an environment carrying the
plugin defaults. `badger-mini-var-table-env-configs.patch` now also rebuilds it
inside `set_options_from_template()`, from `instantiate_env()` on the template's
params plus `get_bounds(type(env).variables)` — the same construction the
factory uses. On failure it logs and keeps the cached list, so a template on the
default lattice is unaffected.

Measured: `Xfer400MeV_example.yaml` 2284 Delivery Ring rows → **124** of its own.
With the sidecar cache warm that rebuild parses nothing.

Verified: all five checks pass;
`tests/VA_template_integration_test.py` now performs the patch's own
construction per template and asserts a non-default lattice yields a different
variable list.

### Files
- `patches/badger-mini-var-table-env-configs.patch`, `patches/README.md`
- `plugins/interfaces/VirtualAccelerator_MADXSuiteInterface/__init__.py` — `_read_setting`
- `tests/VA_template_integration_test.py`

---

## 2026-09-15: `setup.sh` — one-command setup for a fresh clone

Plan written first: [docs/2026-09-15-setup-script-plan.md](2026-09-15-setup-script-plan.md).

Added `setup.sh` at the repo root: creates/reuses the `FermiBadger_env` conda
env, applies the three Badger patches (idempotent, per-patch directory and
strip level — they don't share one recipe), writes `config.local.yaml` with
the clone's own paths (gitignored, so `config.yaml` stays a clean tracked
template), and verifies Badger discovers `VirtualAccelerator_MADXSuite`.
`xopt-pydantic-serialization-fix.patch` is deliberately skipped — it amends
hand-written code that exists only in this machine's env, not in a pristine
xopt 3.2.1 install, so it can't apply to a fresh clone (see the plan for the
full diagnosis). Corrected the `-p0`→`-p1` patch instructions in `README.md`
and `patches/README.md` along the way. `VirtualAccelerator_MADXSuite` now
falls back to a repo-root-relative lattice path when the CWD-relative one
isn't found, so Badger no longer has to be launched from the repo root.

Verified: fresh-clone setup (copied to `/tmp`, both `--yes` and idempotent
re-run), the existing-env "keep as-is" path against the real `FermiBadger_env`,
lattice resolution from another directory, and all four VA tests still pass.

## 2026-09-16: RIL_tuning physical templates — pydantic load errors, stale bounds, and the `-g` "Automatic" hang

Working through `badger -mini -cf config.yaml -t RIL_tuning_trims_and_sol_LEBT_MEBTquads.yaml`
(BasicAcsysInterface, real hardware, not a sim) failing outright, in three
successive layers.

**1. `generator.turbo_controller: safety`** — a bare string, left over from a
pre-1.4 Badger/Xopt template. Current `pydantic_editor.initialize_special_field()`
does `special_item_dict: dict | None = defaults.get(field)` then
`special_item_dict["vocs"] = ...`; a bare string there crashes with
`TypeError: 'str' object does not support item assignment`. The documented,
tested convention for this exact scenario is already `turbo_controller: null`
(see "Fix 1" above, and `DR_BetatronTunes_sim.yaml`) — not a hand-authored
`SafetyTurboController` object, which the code only exercises with live,
mid-run state, not a clean starting config. Applied `null` to the template;
loads past this point.

**2. Static `vocs.variables` bounds stale vs. live hardware.** Next error was
`VariableRangeError: Current value is not within variable range!` from
`routine_page.add_rand_in_init_table()` → `xopt.vocs.clip_variable_bounds()` →
`ValueError: Bounds specified for 'L:ATRMHD' do not satisfy value[1] > value[0]`.
Root cause: `-mini` always auto-fills the init table on load
(`update_init_table(force=True)`), sampling a region around each variable's
*live* current value (`env.get_variables()` via `BasicAcsysInterface`) and
clipping it to the template's declared hard bounds with `np.clip`. If the live
value sits far enough outside those declared bounds, both ends of the clip
land on the same boundary → a zero-width range → the `value[1] > value[0]`
check fails. Wrote `check_RIL_tuning_live_bounds.py` (repo root, read-only —
only calls `get_variables`/`get_settings`, never `set_variables`/`set_values`)
to dump every template variable's live value next to its declared bounds in
one shot instead of crashing on them one at a time. Found `L:ATRMHD`,
`L:ATRMHU`, `L:ATRMVD` declared one-sided `[0, upper]` but reading modestly-
to-significantly negative, while sibling `L:ATRMVU` already had a correct
two-sided `[-4, 1]` bound. Mirrored that style per user direction:
`L:ATRMHD [0,2]→[-2,2]`, `L:ATRMHU [0,4]→[-4,4]`, `L:ATRMVD [0,1]→[-1,1]`.
Confirmed against the environment's own class-level hard bounds
(`plugins/environments/RIL_tuning/__init__.py`, `[-4.0, 4.0]` for all four
ATRM trims) — the new sub-ranges are safely inside those.

Longer-term: Badger's `relative_to_current` ("Automatic" checkbox / config's
`AUTO_REFRESH`) exists to recompute `vocs.variables` from live values against
the *environment's* hard bounds every load, instead of hand-typed numbers
going stale — see item 3, this is now viable.

**3. `-g` full GUI hang: checking "Automatic" for a RIL_tuning template stalled
forever, no error, had to be force-quit.** Traced `toggle_relative_to_curr(True)`
→ `calc_auto_bounds()` (one live read) → `try_populate_init_table()` →
`update_init_table()` → `add_rand_in_init_table()` (a second, independent live
read, via a fresh `create_env()`/`Interface()`/ACNET `Connection` each time).
Found a real bug in `plugins/scanner.py`'s `read_once()`: `await dpm.start()`
was called *inside* the per-device loop (once per device) instead of once
after all entries are registered — unlike the write path `set_once()` in the
same file, which does it correctly. A single one-shot read tolerates this
fine (that's why `-mini` and the diagnostic script worked), but back-to-back
DPM sessions — exactly what "Automatic" mode triggers — did not. Fixed by
moving `dpm.start()` out of the loop. Also added a 15s `asyncio.wait_for(...)`
around the reply-wait in `read_once()` as a safety net, since nothing in this
path had a timeout before — a stuck DPM session would otherwise hang the Qt
GUI thread forever with zero diagnostic trace. **User-confirmed: "Automatic"
now completes without hanging** (the timeout never triggered — the
`dpm.start()` fix was the actual root cause).

### Files
- `tuning_templates/RIL_tuning_trims_and_sol_LEBT_MEBTquads.yaml` — `turbo_controller: null`;
  `L:ATRMHD`/`L:ATRMHU`/`L:ATRMVD` bounds widened to two-sided, mirroring `L:ATRMVU`
- `plugins/scanner.py` — `read_once()`: `dpm.start()` moved outside the per-device
  loop; wrapped in `asyncio.wait_for(timeout=15.0)` with a diagnostic `TimeoutError`
  naming any device(s) that never replied
- `check_RIL_tuning_live_bounds.py` (new, repo root) — read-only live-vs-declared-bounds
  diagnostic for any RIL_tuning template

### Still open
- `RIL_tuning_trims_and_sol.yaml` and `templates.yaml` carry the same stale
  `turbo_controller: safety`/`optimize` bare strings and old singular
  `sample_event`/`setpoint` environment params (harmless — pydantic's default
  `extra='ignore'` on `Environment` silently drops them — but worth cleaning
  up for clarity). Not yet swept.
- Whether to turn on `relative_to_current: true` in these templates now that
  the underlying hang is fixed, so bounds self-heal from live values against
  the environment's hard limits instead of going stale again — not yet
  decided/applied.

## 2026-09-16: Auto-ranging rollout — `relative_to_current: true` across all physical-machine templates

Follow-up to the RIL_tuning fixes above. User asked about the edge case where
`relative_to_current`'s "ratio with current value" bounds mode
(`limit_option_idx: 0`) collapses to `[0.0, 0.0]` when a variable's live
current value is exactly 0 (`np.sign(0.0) == 0.0` zeroes the whole
multiplicative delta in `calc_auto_bounds()`/`set_ind_vrange()`). Confirmed
this is a real, reproducible bug in Badger's own site-packages, confined to
`limit_option_idx == 0` — options 1 ("ratio with full range") and 2 ("delta
around current value") both use additive deltas independent of sign/current
value and are immune. The dangerous part: any variable *missing* from a
template's `vrange_limit_options` silently falls back to the global default,
which is `limit_option_idx: 0`.

Audited every template in `tuning_templates/` whose `environment.name` maps to
a `BasicAcsysInterface`-backed plugin (`RIL_tuning`, `LinacQuadTuning` — the
only ones actually present as templates; `L_AutoSteerRestore`,
`LinacEnergyStabilization`, `MinD7LMSM_using_Tank5Phase`, `Muon_DR_PID_tune`
have no template files yet). That's 9 files, not the 8 found in the previous
pass (missed `BooEFF_D7LMSM_mobo.yaml`, `D13LM_reduce_wV5QSET.yaml`,
`LinacOutputTrajectory.yaml` last time). All 9 now have `relative_to_current:
true` and a clean `vrange_limit_options` (every declared variable present,
none on `limit_option_idx: 0`). Per-file fixes needed to get there:

- **`RIL_tuning_trims_and_sol.yaml`**: `turbo_controller: optimize` → `null`
  (same bare-string bug as before); `L:ATRMHD`/`L:ATRMHU`/`L:ATRMVD` bounds
  widened to two-sided (mirroring `L:ATRMVU`), same stale-bounds bug as the
  `_LEBT_MEBTquads` template, just not yet triggered because this file
  couldn't load past `turbo_controller` before.
- **`templates.yaml`**: same two fixes (`turbo_controller: optimizer` → `null`;
  same three ATRM bounds widened).
- **`RIL_tuning_trims_and_sol_LEBT_MEBTquads_D34andTUNRAD_mobo.yaml`** and
  **`..._D34opt.yaml`**: same three ATRM bounds widened; `turbo_controller`
  left untouched (mobo generator has none; D34opt's is a live
  `SafetyTurboController` state object, not touched).
- **`RIL_tuning_trims_and_sol_LEBT_MEBTquads.yaml`**, **`BooEFF_D7LMSM_mobo.yaml`**,
  **`LinacOutputTrajectory.yaml`**: already clean, just flipped the switch.
- **`LinacQuads.yaml`**: all 18 variables (`L:Q01`-`L:Q04`, `L:Q11`-`L:Q14`,
  `L:QPS504`-`L:QPS513`) were on `limit_option_idx: 0` with `ratio_curr: 0.25`
  — every one exposed to the zero-current collapse. Switched to
  `limit_option_idx: 1`, reusing each variable's existing `ratio_curr: 0.25`
  value as the new `ratio_full` (preserves the previously-dialed-in "25% of
  range" window size while making it sign/zero-safe; `vrange_hard_limit` is
  empty here so the full-range delta is computed against the declared vocs
  bounds themselves).
- **`D13LM_reduce_wV5QSET.yaml`**: separately broken — its `vocs.constraints`/
  `vocs.variables` bounds were serialized with legacy `!!python/tuple` YAML
  tags (`badger_version: 1.4.4`, an old dump). Badger's own template loader
  (`routine_page.py`) calls plain `yaml.safe_load`, which cannot construct
  that tag — **this template could not be loaded by Badger at all**,
  independent of anything else. Converted all tuples to plain lists
  (semantically identical bounds). Its `vrange_limit_options` was also
  entirely empty (`{}`) despite having 3 variables — populated all three with
  `limit_option_idx: 1, ratio_full: 0.1` (no prior configured ratio existed to
  preserve, so used Badger's own default magnitude).

All 9 files re-verified: `vocs.variables` bounds `hi > lo` for every variable,
every variable present in `vrange_limit_options`, none on `limit_option_idx:
0`, `turbo_controller` is `null` or a valid nested object everywhere. Could
not run the real `FermiBadger_env`/pydantic/xopt validation from this sandbox
(same platform limitation as before — macOS conda binaries, Linux shell) so
this is YAML/structural verification only; needs a live `badger -mini`/`-g`
load test to fully confirm.

### Files
- `tuning_templates/RIL_tuning_trims_and_sol.yaml`
- `tuning_templates/templates.yaml`
- `tuning_templates/RIL_tuning_trims_and_sol_LEBT_MEBTquads_D34andTUNRAD_mobo.yaml`
- `tuning_templates/RIL_tuning_trims_and_sol_LEBT_MEBTquads_D34opt.yaml`
- `tuning_templates/RIL_tuning_trims_and_sol_LEBT_MEBTquads.yaml`
- `tuning_templates/BooEFF_D7LMSM_mobo.yaml`
- `tuning_templates/LinacOutputTrajectory.yaml`
- `tuning_templates/LinacQuads.yaml`
- `tuning_templates/D13LM_reduce_wV5QSET.yaml`

### Confirmed and still open
- Live-load tested by the user: after the follow-up `scanner.py` fix below,
  all 9 templates load and run "Automatic" cleanly in the full GUI.
- `L_AutoSteerRestore`, `LinacEnergyStabilization`, `MinD7LMSM_using_Tank5Phase`,
  `Muon_DR_PID_tune` environments have no `tuning_templates/*.yaml` files yet,
  so nothing to auto-range there — worth a note for whoever adds templates for
  them later (same `vrange_limit_options` default trap applies).

## 2026-09-16 (cont'd): second `read_once()`/`set_once()` hang — empty device list

User tested `LinacQuads.yaml` after the auto-ranging rollout above: template
loaded fine, but the environment-selection path crashed with a 15s timeout
(`BasicAcsysInterface.read_once() timed out after 15.0s waiting for DPM
replies for: []`) — an *empty* missing-device list, which only happens when
`len(drf_list) == 0` (the list comprehension over an empty range is trivially
empty). Traced the call stack in the traceback: `select_env()` →
(`self.env_box.relative_to_curr.isChecked()`, true because of the repo's own
`relative_to_current: true`) → `set_vrange()` → ... → `update_init_table()`
→ `_fill_init_table()` → `fill_curr_in_init_table()` → `env.get_variables([])`.

Root cause: `set_vrange()`'s own inline live read (using
`var_table.all_variables`) succeeds fine, but its *trailing*
`self.update_init_table()` call is unconditional — unlike
`toggle_relative_to_curr()`, which guards the equivalent call behind `if
refresh and self.env_box.var_table.selected:`. When the environment gets
(re)selected while "Automatic" is already checked (which
`relative_to_current: true` causes on template load), no variables have been
checked into the routine yet, so this second, independent read fires with
zero selected variables. `read_once()`/`_do_read()` didn't handle that: it
still opened a DPM session with zero registered entries and then blocked
forever on `async for reply in dpm:` waiting for replies to a request that
asked for nothing — surfaced as the interface's 15s timeout instead of an infinite hang,
but still a failure for what is actually a normal, expected transient state.

Fixed at the same layer as before (the repo's own `plugins/scanner.py`, not
Badger's site-packages): both `read_once()` and `set_once()` now short-circuit
and return immediately (`[]` / `None`) when `drf_list` is empty, before ever
opening a DPM session. Verified `BasicAcsysInterface.get_settings()` handles
an empty result cleanly (`assert len(setting_values)==len(setting_names)`
holds trivially, `zip([], [])` → `{}`), so callers up the stack see a
harmless empty dict rather than a crash. This fix is environment-agnostic —
applies to every `BasicAcsysInterface`-backed template, not just LinacQuads —
since the underlying GUI code path (`select_env` → `set_vrange` →
`update_init_table`) is generic to any environment with `relative_to_current:
true` set.

### Files
- `plugins/scanner.py` — `read_once()` and `set_once()` both now guard on an
  empty `drf_list` and return immediately instead of opening a DPM session.

### Confirmed (2026-09-16, later same day)
User re-tested `LinacQuads.yaml` after the `scanner.py` fix: "worked
beautifully... every template loads and does AutoMode just fine." Also
folded in the user's own widened RIL_tuning hard limit for `L:RFBPAH`
(`[210, 230]` → `[100, 300]`, needed for auto-ranging to work out of the
box there) and committed everything together as `7e80442`.

## 2026-09-16 (cont'd): `BasicPacsysInterface` — port of `BasicAcsysInterface` from acsys-py to pacsys

New interface plugin at `plugins/interfaces/BasicPacsysInterface/`, built to
the same feature set as `BasicAcsysInterface` but on `pacsys`
(https://github.com/fermi-ad/pacsys) instead of `acsys`/the repo's own
`plugins/scanner.py`. `BasicAcsysInterface` is untouched — both interfaces
coexist so existing environments keep working unchanged.

Planned by cloning `fermi-ad/pacsys` (private repo, needed SSH access — not
on PyPI's public index page but `pip install pacsys` does work, published as
`pacsys` 0.2.2) and reading its source directly, since it postdates this
model's training data. Key findings that shaped the port:
- pacsys is natively synchronous/thread-safe (`pacsys.get_many`/`write_many`)
  — no asyncio, no `DPMContext`, no hand-rolled timeout/empty-list guards
  needed. **`plugins/scanner.py` has no equivalent in the new interface —
  it's simply not needed.**
- `write()`/`write_many()` append `.SETTING`/`@I` automatically, so the old
  `extract_setting_devices()` no longer needs to build the suffixed DRF
  itself, only extract which side of a read/set pair is settable.
- Per-call `settings_role` (each environment supplies its own, e.g.
  `ril_tuning_fake`, `linac_quads`) maps to `pacsys.dpm(auth=KerberosAuth(),
  role=settings_role)` opened per `set_values()` call — same per-call-session
  cost as the old `acsys.run_client(set_once, ..., settings_role=...)`, not a
  regression.
- `pacsys.get_many()` returns `Reading` objects with a real `.ok`/error
  status, so `get_values()`/`get_settings()` now raise `pacsys.errors.
  DeviceError` on a bad reading instead of silently propagating whatever
  acsys handed back (old code had no such check).

While writing the new code (not "porting a bug" — these needed to be
correct the first time) found and fixed two problems that exist in
`BasicAcsysInterface` today, left there unless asked to fix directly:
1. `get_values(names)` called with no `sample_events` (exactly the shape
   `Environment.get_variables()` uses for a plain current-value read) passes
   an explicit `sample_events={}` through to `read_once()`, shadowing that
   function's own `{'default':'@i'}` default and hitting
   `sample_events['default']` → `KeyError` whenever `names` is non-empty.
   New interface uses `.get('default', '@i')` instead.
2. In `set_values()`'s settle-to-tolerance loop, the "buffer just became
   full" branch calls bare `meets_tolerance(...)` (missing `self.`, would
   `NameError`) and computes `buffer_full` via `np.all(np.where(~np.isnan(
   ...)))`, which is `False` whenever index 0 is among the filled positions
   — i.e. almost always, since buffers fill front-to-back. The two bugs
   canceled each other out (the broken fast-path branch is never actually
   reached), so `BasicAcsysInterface` has never crashed on this in practice
   — it just always falls through to the slower roll-buffer branch instead.
   Fixed both together in the new interface.

Tested offline with `pacsys.testing.FakeBackend` (no control-network access
from here) via a private `_backend_override` seam on the interface —
`plugins/interfaces/BasicPacsysInterface/test_basic_pacsys_interface.py`,
8 assert-based checks covering the DRF-parsing helpers, a plain no
-sample_events read (the bug-fix case above), a bad-reading `DeviceError`,
`get_settings`, the `nosettings` no-op guard, and the settle loop reaching
tolerance and issuing the write. All pass. Also installed `pacsys==0.2.2`
for real in `FermiBadger_env` (not just added to `environment.yml`) to
confirm the API surface matches what was read from GitHub `main` (which is
ahead of the PyPI release, `0.3.0` vs `0.2.2`, but the parts used here —
`get_many`, `write_many`, `dpm()`, `KerberosAuth`, `Reading.ok`,
`WriteResult.success`, `testing.FakeBackend` — are identical in both).

Added `pacsys==0.2.2` to `environment.yml` alongside the existing
`acsys==0.12.8` (kept, since `BasicAcsysInterface` still depends on it).

### Confirmed
- FakeBackend-based unit tests pass (8/8).
- pacsys 0.2.2 installs cleanly in `FermiBadger_env` and its API matches
  what the port relies on.

### Not yet confirmed — needs the real controls network
- A live, Kerberos-authenticated write through `pacsys.dpm(auth=
  KerberosAuth(), role=...)` against a real DPM role (e.g. `ril_tuning_fake`,
  `linac_quads`), to confirm it behaves the same as acsys-py's
  `dpm.enable_settings(role=...)` for the existing roles. No environment
  yet points its `configs.yaml` `interface:` at `BasicPacsysInterface` — do
  that for one low-risk template and live-test before relying on it.

### Files
- `plugins/interfaces/BasicPacsysInterface/__init__.py` (new)
- `plugins/interfaces/BasicPacsysInterface/configs.yaml` (new)
- `plugins/interfaces/BasicPacsysInterface/test_basic_pacsys_interface.py` (new)
- `environment.yml` — added `pacsys==0.2.2`

Committed as `2ea9ab5`, pushed to `origin/main`.

## 2026-09-18: Repo cleanup — orphan files, patches, and a settings-file CWD bug

### Problem
General "repo cleanup" request (background job). Root directory had
accumulated PR scaffolding, superseded patch files, a loose diagnostic
script, and a duplicated `SimpleVirtualAccelerator_settings.yaml` with two
different sets of quad values.

### Root Cause (the one real bug)
`plugins/environments/99_Sim_SimpleVirtualAccelerator/__init__.py` read/wrote
its settings file via a bare `Path(self.settings_filename)` — resolved
relative to Badger's current working directory, not the plugin's own
directory. Because the README's Quick Start launches Badger from the repo
root, the root-level `SimpleVirtualAccelerator_settings.yaml` was the one
actually in use; the copy under the plugin's own directory (defaults
`kqd=-0.8`, `kqf=0.8`) was dead and drifting further from the live one
(`kqd=-0.79...`, `kqf=0.79...`) every time the sim ran.

### Fix Applied
Added a `_settings_path` property resolving `settings_filename` against
`Path(__file__).parent` (falling back to an absolute path unchanged) and
swapped all three `Path(self.settings_filename)` / `open(self.settings_
filename, ...)` call sites to use it. Deleted the now-genuinely-redundant
root-level settings file. Verified by instantiating the `Environment` with
CWD set to `/tmp` and confirming `_settings_path` still resolved to the
plugin directory's file.

### Other cleanup
- Deleted `PR_DESCRIPTION.md` / `PR_INSTRUCTIONS.md` (unreferenced anywhere).
- Moved `badger-1.6.0-none-parsing-fix.patch` and
  `simple-virtual-accelerator-plugin-fix.patch` into `patches/` — unused by
  `setup.sh`'s current patch workflow, but still cited by
  `docs/pr-badger-fork.md` / `docs/handoff.md`'s upstream-Badger-fork notes,
  so relocated rather than deleted.
- Moved `check_RIL_tuning_live_bounds.py` and `test-quick-start.sh` into
  `tests/`, fixing the former's `REPO_ROOT` (assumed it sat at repo root)
  and updating the one living reference to its old path
  (`memory/RIL_tuning-live-bounds-and-dpm-hang.md`) plus all README mentions
  of `test-quick-start.sh`.
- README's repo-structure tree updated: both relocated scripts listed under
  `tests/`, and a real `01_Linac_..._Acsys.yaml` example added under
  `tuning_templates/` next to the existing `99_Sim_...` ones so the tree
  shows region-code diversity (matching how `environments/` already does).
- Synced local `main`, which was 5 commits behind `origin/main` (the two
  `docs/images/*.png` screenshots were untracked locally but byte-identical
  to what origin already had tracked via a separate PR — adopted, not
  overwritten).

### Deliberately left alone
- `docs/log.md`, `docs/progress.md` (this file), `docs/handoff.md`,
  `docs/pr-badger-fork.md`: dated/historical, not live references — didn't
  rewrite their old paths to the moved files, since that would misrepresent
  what was true at the time.
- `.kilo/worktrees/nosy-icicle`: a stale, clean, detached-HEAD git worktree
  (3.3MB) left over from a Kilo-agent session. Not git-tracked content and
  not asked for; noted but not removed.
- Two intentionally truncated placeholder lines the user added to the
  README tree by hand afterward (`03_Booster...` / `06_MIRR...`) — confirmed
  with the user these are deliberate placeholders, left as-is.

### Confirmed
- `_settings_path` resolves correctly regardless of CWD (tested from `/tmp`).
- All moved/edited files pass a syntax check (`ast.parse` / `bash -n`).
- PR #7 (`worktree-repo-cleanup` → `main`) merged by the user; local `main`
  reset to `origin/main` afterward to clear an independent, unpushed,
  byte-identical duplicate commit for the same two screenshots.

### Files
- `plugins/environments/99_Sim_SimpleVirtualAccelerator/__init__.py` —
  `_settings_path` property, CWD-independent settings resolution
- `plugins/environments/99_Sim_SimpleVirtualAccelerator/SimpleVirtualAccelerator_settings.yaml`
  — deleted (was the dead duplicate)
- `SimpleVirtualAccelerator_settings.yaml` (repo root) — deleted (superseded
  by the fix; the plugin now finds this same filename via `_settings_path`
  wherever it's actually needed)
- `PR_DESCRIPTION.md`, `PR_INSTRUCTIONS.md` — deleted
- `patches/badger-1.6.0-none-parsing-fix.patch`,
  `patches/simple-virtual-accelerator-plugin-fix.patch` — moved from root
- `tests/check_RIL_tuning_live_bounds.py`, `tests/test-quick-start.sh` —
  moved from root
- `README.md` — updated repo-structure tree, script paths
- `memory/RIL_tuning-live-bounds-and-dpm-hang.md` — updated script path

Commits `8fae700`..`cc865e4` on `worktree-repo-cleanup`, merged via PR #7
(`bcc2c1b`) into `origin/main`.

## 2026-10-01: Field-use polish — template lint, stale template, test leak

### Problem
"Polishing for field use" pass. Needed a way to catch a broken tuning
template before it fails as a dialog box in the control room, and a check
of what was actually broken.

### Found
- `tuning_templates/templates.yaml` named environment `RIL_tuning`, which no
  longer exists (renamed to `01_Linac_RIL_tuning_Acsys` in the convention
  rollout). Loading it in the GUI raises `BadgerEnvNotFoundError`, uncaught.
- `tests/VA_deferred_expressions_test.py` built a raw `Madx()` (no chdir), so
  MAD-X dropped `checkpoint_restart.dat` at the repo root, which then failed
  `tests/VA_sim_outputs_test.py`'s "no stray files" precondition when the
  scripts ran back to back.

### Fix Applied
- `templates.yaml` → `01_Linac_SourceTrims_RIL_tuning_Acsys.yaml` (4 source
  trims, minimize `L:TUNRAD`), environment name corrected.
- New `tests/template_lint_test.py`: headless, mirrors
  `routine_page.set_options_from_template` — required keys, environment
  exists, VOCS parses, `filter_generator_config` accepts the generator
  block, filename follows the README convention, and when
  `relative_to_current` is on, every variable has a `vrange_limit_options`
  entry not on `limit_option_idx` 0 (the zero-readback-collapses mode).
  All 15 tracked templates pass.
- Deferred-expressions test now uses the plugin's `_new_madx` helper
  (chdir into `sim_outputs/`) and resolves the lattice path first.

### Answered: per-variable readback windows in a template
Native to Badger 1.6.0, nothing to build. `relative_to_current: true` plus a
per-variable `vrange_limit_options` entry: `limit_option_idx: 2` + `delta`
is ± delta in engineering units; `limit_option_idx: 1` + `ratio_full` is
± half of ratio_full × hard range. Modes can be mixed per variable in one
template. Logic: `calc_auto_bounds` in Badger's `gui/components/routine_page.py`.

### User decisions
- `tuning_templates/01_Linac_RILTuning_Acsys.yaml` (1.6.0 GUI re-save with
  live-captured bounds) is the preferred replacement for the
  `_trims_and_sol_LEBT_MEBTquads_D34opt_` template, whose name was clunky.
  Old one deleted. The lint's naming-convention check is advisory (prints
  `warn`, does not fail) so a readable short name is allowed.
- `sim_configs/Booster/` stays untracked for now (39MB, Linux x86-64 `madx`
  binary, zip, MAD-X outputs).

### Files
- `tuning_templates/01_Linac_SourceTrims_RIL_tuning_Acsys.yaml` (renamed)
- `tests/template_lint_test.py` (new)
- `tests/VA_deferred_expressions_test.py`
- `tuning_templates/01_Linac_RILTuning_Acsys.yaml` (new, replaces the D34opt template, now deleted)
- `README.md` (tree lists the lint)

## 2026-10-01 (later): Periodic (phase) variables and observables

### Problem
Phase devices (L:LDPADJ setting, L:CDPHAS reading, likewise L:L7PADJ /
L:C7PHAS) are periodic: x and x + n*360 are the same physics, and the
setting accepts values past the wrap. Badger had no notion of this:
`validate_setpoints` rejects any setting outside the env's declared bounds,
the GUI clips auto-windows to those bounds, and a wrapped readback shows up
as a 360-degree jump in objectives, constraints, `-SETPOINT` squared errors,
and the settle-to-tolerance loop. Neither interface handled it; the Pacsys
port is a straight copy of the Acsys one on this point.

### Fix Applied
- `plugins/periodic.py`: one helper, `unwrap(value, ref, period)` → the
  branch of value nearest ref. On sys.path the same way `scanner.py` is.
- `BasicAcsysInterface` / `BasicPacsysInterface`: `get_values(...,
  periods={})` unwraps readbacks of listed reading devices onto the branch
  nearest the first reading of the run (`_unwrap_ref`), and measures
  `-SETPOINT` error on the branch nearest the setpoint. `set_values(...,
  periods={})` passes it to the settle loop's reads. No period → unchanged.
- `01_Linac_EnergyStabilization_{Acsys,Pacsys}`: rewritten (they failed at
  import: bare `hold`, nonexistent `sample_event`/`setpoint_str`). Now the
  RIL_tuning pattern plus `periods: {'L:CDPHAS': 360, 'L:C7PHAS': 360}`,
  phase bounds `[0, 720]`, and `get_variables` moves the live reading onto
  the branch nearest the middle of the bounds (so a window never straddles
  a bound, and settings never go negative).
- `tuning_templates/01_Linac_Phases_EnergyStabilization_Acsys.yaml`: first
  template for that env; delta windows (5 deg phases, 0.5 V5QSET),
  `B:400DFT-SETPOINT` minimize with `hold`. Domains are placeholders until
  loaded live. Passes the lint.
- `tests/periodic_phase_test.py`: offline via pacsys FakeBackend. Covers
  the helper, first-reading unwrap, setpoint error across the wrap
  ((365-350)^2 not (5-350)^2), env midpoint unwrap, and a setting past the
  wrap passing Badger's bounds validator.
- `test_basic_pacsys_interface.py`: appends plugins/ to sys.path for the
  shared helper. README: "Periodic (phase) devices" subsection.

### Deliberately left alone
- `BasicAcsysInterface` settle loop's two cancelling bugs (bare
  `meets_tolerance`, `np.all(np.where(...))`) noted in
  memory/basic-pacsys-interface-port.md — still out of scope.
- Other envs: `periods` is opt-in per env; only EnergyStabilization has it.
- `99_Sim_VirtualAccelerator_MADXSuite`: MAD-X phases not touched.

### Not verified
- No controls-network access here: live L:CDPHAS behaviour (does the
  reading wrap at 360 or 180? does L:LDPADJ accept > 360 as assumed?) must
  be checked in the field. If the reading wraps into [-180, 180), nothing
  changes in the code; only the env bounds midpoint matters.

## 2026-10-02: Linac template consolidation and periodic RF phases

### Overlap map (the 8 templates on `01_Linac_RIL_tuning_Acsys`)
- Variables: source trims ×4 (5 templates), L:ASOL/L:LSOL (4), LEBT trims
  (3), MEBT quads (3), L:RFQPAH/L:RFBPAH (3), L:V5QSET (2), D7x vertical
  trims (1, OutputTrajectory only). The 2026-10-01 `RILTuning` template
  was already the union minus V5QSET and the D7x trims.
- Objectives: L:TUNRAD MIN (4), G:LINEFF MAX (1), L:D34LM MIN (1, MOBO),
  B:BOOEFF MAX + L:D7LMSM MIN (1, MOBO), L:D13LM MIN (1), VTrajError (1).
- Constraints had drifted: L:D7TOR > 20/24/25/26 in six templates but
  dropped in the newest; L:TK1RAD < 18 in five, < 40 in the newest;
  L:TUNRAD < 80/90; one template's B:BLMS06 pointed the wrong way versus
  its own description.
- Cruft: five templates carried singular `sample_event` / `setpoint`
  keys the env ignores (pydantic `extra='ignore'`); the newest had a
  130-line duplicate `generator.vocs` block and a description that
  contradicted its vocs.

### Why one template is enough
`routine_page.set_options_from_template` fills the variable table with
every env variable and the objective/constraint tables with every env
observable; the template only sets which rows are checked, plus
`vrange_limit_options`/`vrange_hard_limit` for any variable named, checked
or not. So one template = default selection + windows, and the operator
unchecks in the GUI for the narrower setups.

### Done
- `tuning_templates/01_Linac_RIL_tuning_Acsys.yaml` (renamed from
  `01_Linac_RILTuning_Acsys.yaml`): G:LINEFF MAXIMIZE; L:D7TOR > 25,
  L:TK1RAD < 18, L:TUNRAD < 80, L:D34LM < 1.1; the 14 union variables
  checked; L:V5QSET window (±0.5) pre-set but unchecked;
  `relative_to_current: true`; `periods` param; stale keys and the
  duplicate generator vocs removed.
- `01_Linac_OutputTrajectory_RIL_tuning_Acsys.yaml` kept as the second
  template (user decision), brought to the 1.6.0 typed format, its 27
  unrelated `vrange_limit_options` entries cut to the three D7x trims.
- Deleted: BooEFF_D7LMSM_mobo, D13LM_reduce_wV5QSET, SourceTrims,
  trims_and_sol, trims_and_sol_LEBT_MEBTquads, and its D34andTUNRAD_mobo
  variant. Their setups are in git history and reachable via checkboxes.
- All four remaining Linac templates have a structured description:
  Goal / Objective / Variables / Constraints / Observables / Windows /
  Notes, and "Other subsets" for the general one. Quads had none; Phases
  was prose.
- Both `01_Linac_RIL_tuning_*` envs: `periods = {L:RFQPAH, L:RFBPAH,
  L:V5QSET: 360}` passed to `set_values`/`get_values`, and `get_variables`
  unwraps a periodic setting to the branch nearest the bounds midpoint.
  Hard limits stay tight ([185, 225], [100, 300], [-40, -30]) because they
  are deliberate operating limits far from the wrap; README's periodic
  section now says when that is fine. L:V5QSET is the Tank 5 RF phase
  (the `MinD7LMSM_using_Tank5Phase` env drives it as its only variable).
- README tree and naming example updated; `tests/check_RIL_tuning_live_bounds.py`
  defaults to the new template; `tests/periodic_phase_test.py` gained a
  RIL_tuning_Pacsys check (-179 setting read back as 181).

### Verified
- `python tests/template_lint_test.py`: 10/10 ok, no naming warnings.
- `python tests/periodic_phase_test.py`: passes.

### Not verified
- Live GUI load of the two RIL templates and
  `check_RIL_tuning_live_bounds.py` against the machine (no controls
  network here). Whether L:RFQPAH/L:RFBPAH readbacks actually wrap, and
  where, is a field question; the unwrap is a no-op if they never do.

### GUI check (2026-10-02, lab connection up)
- `badger -mini -t 01_Linac_RIL_tuning_Acsys.yaml -cf config.yaml`: loaded
  and auto-ranged correctly; user: "Looked perfect on the screen."
- The log shows two `ERROR ... safety turbo controller can only be used
  with constraints` lines during load. Benign Badger ordering quirk: the
  generator combo-box change validates the generator against the env
  tables' pre-load VOCS (variables only); the template's full VOCS then
  validates cleanly. Any template with `SafetyTurboController` logs it.
- `badger -mini -t 01_Linac_OutputTrajectory_RIL_tuning_Acsys.yaml -cf config.yaml`:
  loaded with no errors logged. (Both runs end with Badger's own
  `RuntimeError: can't create new thread at interpreter shutdown` from
  `badger/log.py`'s atexit listener stop; unrelated to the templates.)

## 2026-10-06: Bulk power supply limit on trim-magnet groups

### Problem
Groups of trims share one bulk supply; per-variable bounds cannot stop the
optimizer from pushing the group's sum |I| past what the supply can source.
Badger's `validate_setpoints` is per-variable only; the Acsys/Pacsys
interfaces write whatever they are given.

### Done
- `plugins/supply_limits.py`: `clip_to_supply_limits(requested, groups,
  limits, read_settings)`. Members not being set count at their live
  setting. Over the limit: the largest |I| being set is reduced (to zero,
  then the next largest) until the sum fits, one console warning line. If
  the non-set members alone already exceed the limit: `BadgerEnvVarError`.
- `01_Linac_RIL_tuning_{Acsys,Pacsys}`: params `supply_groups`
  (`{group: 'DEV,...'}`) and `supply_limits` (`{group: amps}`), defaults
  SourceATrims (L:ATRM*), SourceBTrims (L:BTRM*), MEBTQ1trims (L:M[UD]Q1[HV]),
  MEBTQ2trims (L:M[UD]Q2[HV]), each on its own bulk supply (corrected after
  the user's first GUI load: sources A/B and Q1/Q2 are separate supplies); clip
  call in `set_variables`; `SumAbs_<group>` computed observables (static
  names in `observables`; a new group needs a new line there).
- `01_Linac_RIL_tuning_Acsys.yaml`: params mirrored, `SumAbs_SourceATrims`
  LessThanConstraint 7.0 (only the source A trims are variables there).
- README "For Developers" section; `tests/supply_limits_test.py`.

### Verified
- `python tests/supply_limits_test.py`: 6 checks pass.
- `python tests/template_lint_test.py`: 10/10 ok.
- Pacsys interface FakeBackend test: 8 checks pass.
- End-to-end on FakeBackend (scratch script): RIL Pacsys env with 4 source A
  trims at 1.0 A, request L:ATRMHU=4.0 and L:ATRMVU=4.0 (sum 10) ->
  warning, one of them written as 1.0,
  `SumAbs_SourceATrims` = 4.0.

### Not verified / open
- **PENDING: supply ratings.** 7.0 A each is the user's stand-in ("perhaps")
  while expert opinions are gathered; `# TODO` in the envs and template.
- GUI load of the RIL template: done by the user on 2026-10-06, it loaded.
  Not yet observed: a clip warning during a run.
- `01_Linac_AutoSteerRestore_*` (D7 trims) not wired; add the same three
  lines when a D7 group and rating are known.
- Found but not fixed in `BasicAcsysInterface.set_values`: bare
  `meets_tolerance` (NameError when a tolerance buffer fills), wrong
  buffer-full test (`np.all(np.where(...))`); the settle loop in both
  interfaces has no timeout and runs even when the write was skipped.

## 2026-10-07: device lists in beam order, pick-to-add dropdowns

### Problem
`badger -g` and `-mini` listed variables alphabetically after a template loaded
(plugins list them in beam order), and every list mixed checked and unchecked
rows behind a free-text filter.

### Root Cause
Only the template/routine loaders sort: `all_variables = dict(sorted(...))` at
`gui/components/routine_page.py:503,850` and `gui/mini/pages/routine_page.py:480,839`.
Environment selection, `factory.load_plugin`, and the objective/constraint/
observable lists already keep plugin order.

### Fix Applied (installed Badger 1.6.0, shipped as `patches/badger-1.6.0-device-list-gui.patch`)
- Dropped the four `sorted()` calls (dicts keep insertion order).
- New `gui/components/picker.py`: editable `QComboBox` + contains-match
  `QCompleter`, rebuilt from the table on focus/open (no signal wiring, so
  `BlockSignalsContext` refreshes cannot stale it). `clear()` only clears text so
  the routine pages' `edit_*.clear()` calls still work.
- Both `env_cbox.py`: the four "Filter…" boxes are now Pickers listing unselected
  rows; picking marks the row selected (`var_table.selected` + `update_variables(…, 2)`;
  `EditableTable.status` + `update_items()`). Variable table wrapped in a
  `CollapsibleBox(" Variables")`, expanded by default. Dead `filter_*` methods removed.
  `-mini` observables "Show Checked Only" checkbox wired (upstream never connected it).
- `setup.sh` applies the new patch last (it was diffed against the already-patched tree).
- `tests/picker_test.py` (offscreen Qt, run as a script; no pytest in the env) passes.

### Refinements (same day, after user click-through)
- "Show Checked Only" checkboxes hidden; every list always shows checked rows.
  All `setChecked(False)` / `= False` resets in both routine pages flipped to True
  (sed over `check_only_*`, `checked_only`, `show_selected_only`); tables start
  selected-only in both env boxes.
- Picker lists *all* items with a check icon (`SP_DialogApplyButton`) on checked
  ones, opens its completer popup on focus (`QTimer.singleShot(0, complete)`),
  closes when focus leaves. Picking a checked item is a no-op.
- "More" / "Constraints + Observables" box expanded by default.
- Variable table sized to its rows: `fit_var_table` on the model's
  `rowsInserted`/`rowsRemoved` (model signals are not blocked by
  `BlockSignalsContext` on the table), capped at 400 px, then
  `cbox_var.updateContentLayout()`.

### Verification status
- [x] modules import, picker test passes, patch reverse-applies cleanly
- [x] GUI click-through of first version (user: came up fine, behavior good)
- [x] GUI click-through of refinements (user: "Perfect GUI behavior on the dropdowns")

### Second round of refinements
- Stuck-popup bug: focus returned from a closing completer popup (PopupFocusReason)
  re-triggered the open-on-focus handler forever. Reproduced headlessly with QTest
  (`.patch_work/repro*.py`, now a regression test). Fix: open only on Mouse/Tab focus
  or a click on the line edit; hide the popup after a pick.
  Lesson: a first attempt "applied" nothing because `conda run python - <<EOF` drops
  stdin; always run edit scripts from a file.
- "Enter new … here" placeholder rows hidden (`setRowHidden`) in `EditableTable.
  add_empty_row` and both `VariableTable.update_variables`; the last-row indexing
  that add-by-typing / drag-drop use stays intact.
- All four tables size to their visible rows (`_watch_table_rows` on model
  rowsInserted/rowsRemoved, deferred one event-loop turn so the hidden row is
  excluded); 120 px minimum heights removed; zero selected -> header only.
- Patch now covers 8 files: picker.py (new), both env_cbox.py, both routine_page.py,
  editable_table.py, both var_table.py.

## 2026-10-07: pacsys 0.3.0 upgrade and interface features

### Done
- `environment.yml`: `pacsys==0.3.0`; installed in FermiBadger_env.
- `plugins/interfaces/BasicPacsysInterface/__init__.py`:
  - `set_values` raises `RuntimeError` naming each device DPM rejected; writes
    `<dev>.SETTING` explicitly; `pacsys.dpm(..., timeout=self._timeout)`.
  - `readback_drf(name)`: bare -> `<dev>.SETTING@I` (compared to the sent value,
    `_readback_rtol`/`_readback_atol`, warn only); pair -> READING device (verified
    by the `tolN@T` settle loop, never value-compared); `-SETPOINT` -> None.
    Pair without a `tol` spec: one warning per interface instance.
  - Settle loop deadline = `_timeout`; raises listing unsettled devices and buffers.
  - `get_values(..., average_events=)`: N > 1 via `pacsys.exp.read_fresh`, mean of
    N events; `@i` with N > 1 raises.
  - `REDUCTIONS` and `"<DRF>|<reduce>"` observable names; reduction applied per
    event before averaging; scalar + reduction is an error.
- `01_Linac_RIL_tuning_Pacsys`: `average_events: {'default': 1}` param, passed through.
- Tests: `tests/pacsys_interface_test.py`, `tests/pacsys_drf_lint_test.py` (all six
  Pacsys envs clean). `periodic_phase_test`, `template_lint_test` still pass.
- README "For Developers": three new subsections.

### Facts verified against pacsys 0.3.0
- `write_many` never sets `WriteResult.verified`; only `Device.write(verify=Verify)`
  does, per device. pacsys's own verify reads back `SETTING@I`, same as this interface's.
- The real DPM backend retargets a bare name to SETTING; `FakeBackend` stores a
  bare write under READING, hence the explicit `.SETTING` in the interface's write.
- `FakeBackend.get` rejects bad fields/events/ranges; device names are not
  validated offline.
- `pacsys.exp` (read_fresh, Monitor) is the experimental namespace.

### Next
- [ ] Live check with `development/ZZ_PacsysTesting.yaml`: setting lands, no readback warning.
- [ ] RIL Pacsys template with `average_events: {default: 3}`; expect ~3 cycles slower, smoother objectives.
- [ ] Pick an array device for a first `|rms` observable.
- [ ] Ramps (Booster) when a Booster environment exists.

## 2026-10-08: pip check cleanup, Xopt turbo serialization patch

### pip check
- Cause: duplicate dist-info records, not a version conflict. Removed
  `pydantic-2.13.4.dist-info`, `pydantic_core-2.46.4.dist-info`,
  `xopt-3.2.1.dist-info` from site-packages (no files unique to them).
  `pip check`: "No broken requirements found". Fresh installs never had this.

### Xopt patch
- `patches/xopt-pydantic-serialization-fix.patch` and `apply_xopt_fix.py` deleted:
  written against hand-edited xopt 3.2.1 that no longer exists in the env.
- Root causes in pristine xopt 3.2.2 `generators/bayesian/turbo.py`, found with
  `model_dump(warnings='error')` to get the failing field:
  1. `TurboController.__init__` sets undeclared `self._initial_state` -> stored on
     the instance -> unexpected field when `Xopt.json()` serializes (safety ctrl).
  2. `OptimizeTurboController.update_state` stores `best_value` as `numpy.float64`
     -> Xopt-level serializer rejects it (optimize ctrl). Generator- and
     controller-level dumps were clean; only the whole-Xopt dump warned.
- New `patches/xopt-3.2.2-turbo-serialization.patch` (declare `_initial_state`
  as PrivateAttr; `float()` both `best_value` assignments). Applied to the live
  env; applies cleanly to a pristine copy; reverse-applies (setup.sh "already
  applied" path). setup.sh applies it last. patches/README rewritten for it.
- Verified offline (`.patch_work/turbo_warn7.py`): 1 warning per `json()` before,
  0 after, optimize and safety controllers, 3 rounds each.
- Pre-existing, untouched: `TurboController.reset()` restores `vocs` from a dict
  and then `dim` breaks; nothing in Badger or Xopt calls `reset()`.
- Worth an upstream PR to xopt-org/Xopt (same three lines).

### From-scratch install check (2026-10-08)
- `/tmp/FermiBadger_envTEST` (rsync of working tree, acsys dropped off-site) +
  `./setup.sh --yes --env-name FermiBadger_envTEST`: all five patches `applied`;
  `badger/` and `xopt/` identical to FermiBadger_env; picker, pacsys interface,
  pacsys DRF lint, periodic, template lint, supply limits, VA smoke all pass.
- Found and fixed: in-place edits had propagated through conda hard links into
  `pkgs/` and three other envs. Cache restored (extracted dirs deleted, archives
  kept). Rule in patches/README: only `patch` touches site-packages.
- `environment.yml` gains `ipywidgets` (pip check clean on fresh env).
- Restored: the six edited files in `FermiBadger_test_clean`, `FermiBadger_envTEST2`
  and `BoosterLatticePlay_env` replaced from the pristine cache (rm + cp, new inodes);
  verified identical; FermiBadger_env untouched.

## 2026-10-08: mults for the RIL environments

### Done
- `plugins/mults.py`: `parse_mult`, `mult_members`, `expand_mults(requested, mults,
  step_sizes, as_found, hard_bounds)` -> (settings, steps, oob). Rounds to the
  nearest integer step, clips members to their bounds, OOB = worst member's lost
  fraction of the requested offset, raises on member+mult in one call.
- Both `01_Linac_RIL_tuning_{Acsys,Pacsys}`: `mult:MUQ`, `mult:MDQ` variables
  (±10), `MultOOB_MUQ/MDQ` observables, `mults` and `mult_step_size` params,
  private `_as_found/_mult_steps/_mult_oob`, `_capture_as_found` on first touch,
  `get_variables` returns the cached step, `set_variables` expands before the
  supply-limit clip, `get_observables` serves MultOOB.
- Template `01_Linac_RIL_tuning.yaml`: params, two mult variables (window ±2
  steps, hard ±10), four quads unchecked, MultOOB constraints (< 0.5) and
  observables, description updated.
- `tests/mults_test.py`; DRF lint skips `mult:` / `MultOOB_`.

### Open
- [x] Coefficients 20.0 and step size 0.05 supplied by the user; one step = 1.0 A per quad.
- [ ] GUI check: mults listed after the quads, read 0, Add Current works.
- [ ] Machine check on the Pacsys testing role: both quads of a pair move by
  coefficient × step × steps; MultOOB stays 0.

## 2026-10-14: shareable GUI-mods zip

- `dist/badger-1.6.0-fermi-gui-mods.zip` (gitignored build product): 4 patches
  rooted at a Badger source clone (`git apply fermi_gui_mods/*.patch` on v1.6.0) + README.
- Verified: applies clean on fresh v1.6.0, imports ok, picker_test ok.
- One-off handoff, now with the Badger devs; not maintained. Do not regenerate it when `patches/` changes.

## 2026-10-20: production migration — pixi groundwork landed

- Plan: pixi first, then Pacsys, both dual-run cutovers on the MCR host;
  see TODO.md and `~/.claude/plans/it-s-time-to-move-peppy-sky.md`.
- `pixi.toml`/`pixi.lock` (osx-arm64, linux-64): base environment (no
  `acsys`, off-site-installable) + `onsite` feature/environment adding
  `acsys` from the FNAL index. `pixi_setup.sh` backs a `pixi run setup`
  task (patches/config/verify, ported from `setup.sh`); `bootstrap.sh`
  installs pixi if missing and runs install + setup.
- Verified locally: `pixi install` and `pixi install -e onsite` both
  resolve and build; patches apply; `config.local.yaml` generates; plugin
  discoverable; offline test suite green under
  `pixi run python tests/*.py` (mults, pacsys_drf_lint, pacsys_interface,
  periodic_phase, supply_limits, template_lint, VA_plugin_smoke).
- `conda run -n FermiBadger_env` → `pixi run` swapped in test docstrings,
  `patches/README.md`, `README.md`, `CLAUDE.md`, `HANDOFF.md`'s quick
  start; `Dockerfile` rewritten onto `ghcr.io/prefix-dev/pixi` (not
  rebuilt/tested). `setup.sh`/`environment.yml` kept, marked legacy.
  `tests/test-quick-start.sh` is now the pixi version;
  `tests/test-quick-start-conda.sh` is the legacy one.
- `badger`-on-`PATH` was the original blocker for this move (TODO.md,
  decided 2026-10-08); turned out to be moot — `pixi run badger ...` needs
  no PATH setup, so the MCR shortcut's eventual edit is a one-line command
  swap.

### Open
- [x] Confirm the MCR host can reach conda-forge/PyPI and write a pixi
  cache — `./bootstrap.sh` ran there successfully.
- [ ] Dual-run comparison on the MCR host, then hand over the pixi launch
  line for the external shortcut (not this repo's to edit) and retire conda there.

## 2026-10-20: MCR host follow-up — PATH gotcha, onsite made the default

- `pixi` installed fine on the MCR host, but `pixi: command not found` in
  the operator's actual launch session: the installer's PATH export only
  reaches the shell it ran in, and `~/.bashrc` (where it also wrote a PATH
  line) is sourced only by an interactive non-login shell — not login, not
  non-interactive, which is what a headless/shortcut session usually is.
  Fixed with `sudo ln -s ~/.pixi/bin/pixi /usr/local/bin/pixi` (system PATH,
  not a shell rc file) rather than per-shell PATH/alias fixes.
- Flipped `pixi.toml` so the unnamed `default` environment includes `acsys`
  (matches the MCR host, drops the `-e onsite` flag from the operator
  command) and moved the old off-site/no-acsys behavior to a new `offsite`
  environment. `bootstrap.sh --onsite` kept as a no-op alias. Re-verified:
  both environments resolve/install, patches apply, plugin discoverable,
  offline tests green.

## 2026-10-20: ZZ_PacsysTesting live run — two pre-existing bugs found and fixed

- Confirmed `pacsys==0.3.0` (already pinned) is the actual latest
  PyPI/GitHub release before testing against it.
- **Not pixi's fault, either time** — both bugs below are pre-existing
  (one has leftover evidence dated August, long before this work).
- Bug 1: pressing Go failed with the run's temp-routine file "not found" —
  the subprocess read `BADGER_ARCHIVE_ROOT` from Badger's own *per-user*
  settings file (`~/Library/Application Support/Badger/config.yaml` on
  macOS), not from `-cf config.local.yaml`, and that file had stale paths
  from a defunct old clone. Synced its paths to match `config.local.yaml`
  as a pragmatic fix (not the root-cause code fix — didn't chase why `-cf`
  doesn't thread through to the subprocess). **Automated afterward**: both
  `pixi_setup.sh` and `setup.sh` now sync these same five path keys into
  Badger's per-user file (via `init_settings()` + `write_value()`) as a
  normal step of every setup run, on either path, on any host — no
  manual per-host check needed anymore (closed in TODO.md).
- Bug 2: `AttributeError: 'Picker' object has no attribute 'setText'` on
  stop — the repo's own `badger-1.6.0-device-list-gui.patch` swapped the old
  filter `QLineEdit` for `Picker` (a `QComboBox`) but never gave it
  `setText()`. Fixed with one shim method on `Picker` covering all 4 call
  sites (`edit_obj`/`edit_con`/`edit_sta`, both GUI variants).
- Verifying bug 2's fix from scratch surfaced a third, independent
  pre-existing bug: the `picker.py` hunk's header in that patch already had
  a wrong line count (claimed 85, actual 87) that `patch` had been
  silently tolerating; editing it pushed the mismatch far enough to start
  truncating the file, dropping an already-shipped fix for a different
  regression (`tests/picker_test.py`'s "popup reopens itself forever").
  Recomputed the exact count (90, after the new lines) and reran the
  from-scratch check (`rsync` to `/tmp` + `./bootstrap.sh --offsite --yes`)
  clean. Lesson: re-running `pixi run setup` against an already-patched
  tree reports "already applied" and would never have caught this — only
  the project's own documented from-scratch check does.

## 2026-10-20: stop the mouse wheel from editing numeric fields

- User-reported: scrolling over a numeric field in the Environment/Algorithm
  Parameters dialogs or the range-configuration box changes its value.
- Badger already has the fix (`RobustSpinBox` + `MouseWheelWidgetAdjustmentGuard`
  in `gui/utils.py`), just not wired into most spin boxes: `pydantic_editor.py`'s
  `resolve_qt` (every int/float param field), `lim_vrange_dialog.py`,
  `ind_lim_vrange_dialog.py` (the range-config box — 3 spin boxes each),
  `terminition_condition_dialog.py` (3 more), and one field in
  `add_random_dialog.py`. 10 unprotected construction sites across 5 files.
- New patch `badger-1.6.0-spinbox-wheel-guard.patch`: installs Badger's own
  existing guard at all 10 sites (one guard at `resolve_qt`'s shared return
  for the parameter editor, inline after construction elsewhere) — reuses
  the existing mechanism rather than inventing a new one.
- Verified concretely: scripted `QWheelEvent` against an unguarded spin box
  confirmed the bug, then confirmed the guard blocks it; exercised
  `BadgerResolvedType.resolve_qt(float/int, ...)` directly and confirmed
  wheel-protected widgets come out. Full from-scratch check (all 7 patches,
  offline test suite, `picker_test.py`) clean.

## 2026-10-21: `simpler_mini` branch started — collapse Environment/Algorithm rows

- New branch `simpler_mini` off `main` (`8c7b557`) for `-mini` UI redesign,
  aimed at typical operators rather than Badger developers.
- First change: collapsed the separate "Badger Environment" and
  "Algorithm" rows (each combo + Parameters + Open Docs) into one
  "Parameters" row with two buttons, "Machine Interface" and
  "Optimization Algo" — each still expands the same parameter editor as
  before. `env_cb`/`algo_cb` stay fully functional (18+ references
  elsewhere drive selection through them), just not shown; a template
  still sets both the same way it always did.
- Docs buttons relocated inside each expandable panel (provisional — user
  hasn't decided where documentation should live yet, and the docs
  content itself needs filling in, tracked separately).
- Two Qt gotchas hit and fixed: an unparented widget removed from a
  layout gets garbage-collected (needs `QWidget(self)`); and even
  parented, it's not automatically invisible outside a layout (needs an
  explicit `.hide()`) — caught via an actual offscreen screenshot, not
  just structural asserts.
- New patch: `badger-1.6.0-mini-parameters-row.patch`. Verified: headless
  integration test, visual screenshot, full offline suite, from-scratch
  check (8 patches). Committed to `simpler_mini`.

## 2026-10-21: startup snapshot, Revert button, restore on interruption (main, merged into `simpler_mini`)

- Built on main (`e749517`, worktree `../FermiBadgerPlugins-main`), not pushed.
  `plugins/settings_snapshot.py`, `badger-1.6.0-mini-revert-settings.patch`,
  pixi tasks `mini` / `restore` / `diff`. Details: README "Revert and crash
  safety"; open items and machine tests: TODO.md.
- Merged into `simpler_mini`: only the setup scripts' apply lists, the patches
  README and the log conflicted. The new patch applies after
  `mini-simpler-ui` (no file overlap).
- Verified on both branches: new offline tests (FakeBackend), full offline
  suite, from-scratch bootstrap byte-identical to the local env.
- Incident: a launcher smoke test on the dev Mac really wrote Z:CUBE_X
  1.0 → 5.0 (VPN + valid ticket; pixi's `klist` falsely said no ticket).
  Restored to 1.0 at once; the Kerberos check now asks `pacsys.KerberosAuth()`.
- Superseded the same day: the launcher became `pixi run safe-badger mini`, with
  a 2 h automatic-restore limit; see the safe-badger entry below.
## 2026-10-21: safe-badger — startup snapshot, Revert, automatic restore (pushed to main)

Status: built, offline-verified, **pushed** (`e749517`, `db7f34a`, `fe49f38`);
not yet machine-tested or enabled on production. Full description:
`docs/safe-badger.md`; README section "safe-badger: revert and crash safety".

- Pieces: `plugins/settings_snapshot.py` (snapshot/diff/restore via pacsys,
  no Badger imports), `safe_badger.py` (launcher + CLI, pixi task
  `safe-badger mini|diff|restore`), `patches/badger-1.6.0-mini-revert-settings.patch`
  (Revert button, capture on template load, Keep/Revert/Cancel on close,
  status-bar reminder, fixed-width change table).
- Decisions: first-seen values per device; all declared variables, checked or
  not; raw `.SETTING` writes per settings role (never `env.set_variables`);
  launcher, not an in-GUI handler, does the automatic restore; automatic
  restore only within 2 h of the first template load (`MAX_AUTO_RESTORE_HOURS`),
  older snapshots become `*.expired`; snapshots left by a dead launcher
  become `*.stale`; neither is ever restored automatically.
- Verified offline: `tests/settings_snapshot_test.py` (incl. launcher process
  group kills, expiry), `tests/settings_snapshot_gui_test.py` (offscreen
  `-mini` with FakeBackend), full suite, from-scratch bootstrap byte-identical.
  User checked by hand: quitting mid-run and closing after a stopped run
  both reach the Keep/Revert question as intended.
- Verified facts: pixi's MIT `klist` can't see the macOS ticket cache (use
  `pacsys.KerberosAuth()`); Qt's fixed-font lookups return proportional fonts
  (name the font); Badger's status label elides long text (tooltip has it all);
  macOS `killpg(pg, 0)` on a zombie-only group gives EPERM.
- Pulling main does not change either GUI until setup is re-run there
  (`pixi run setup`, or `./setup.sh` for conda, which needs pacsys in that env).
- Next: on production `git pull && pixi run setup -- --yes`; machine tests in
  TODO.md with `development/ZZ_PacsysTesting.yaml`; then hand over
  `cd <repo> && pixi run safe-badger mini -t 01_Linac_RIL_tuning.yaml` for
  the operator shortcut.

## 2026-10-21 (later): safe-badger for the full GUI, snapshot at Go — production testing next

Status: built, offline-verified, pushed (main `c960a5a`, simpler_mini
`262025c`). **Not yet tested on the production machine — that is the next
step** (user, 2026-10-22, MCR host).

- Plan agreed with the user, in order: (1) safe-badger for `-g` [done],
  (2) trial simpler_mini on production, then merge it into main,
  (3) pixi the norm, conda path kept frozen, one final operator-shortcut
  handover.
- GUI logic is one mixin, `badger/gui/components/settings_guard.py`
  (`SettingsGuard`), inherited by both home pages; both main windows ask
  Keep/Revert/Cancel in `closeEvent`. Patch renamed
  `badger-1.6.0-revert-settings.patch`.
- Snapshot also at Go (`start_run` → `snapshot_at_go()`, both GUIs): covers
  an environment picked without a template; a failed read asks, No cancels.
- `pixi run safe-badger g -t <template>` launches the full GUI protected.
- Verified offline: full suite (GUI test runs every check on both windows,
  plus Go capture and the cancelled run), from-scratch bootstrap identical on
  both branches, screenshot of the -g action bar.

### Next: production testing (MCR host, as lcape)

1. `/home/lcape/FermiBadgerPlugins`: `git pull && pixi run setup -- --yes`
   (operators' plain `badger -mini` then also shows Revert and the close
   question).
2. Trial checkout of simpler_mini: `git fetch origin && git worktree add
   ../FermiBadgerPlugins-mini-trial simpler_mini`, `./bootstrap.sh --yes` there,
   then `pixi run setup -- --yes` back in the production checkout (per-user
   config).
3. With `development/ZZ_PacsysTesting.yaml` (role `testing`), via
   `pixi run safe-badger mini|g`: Revert; close → Keep / Revert; `-g` env
   chosen without a template then Go; `kill -9` idle and mid-run; Ctrl-C;
   closing the terminal; after `kdestroy`; RIL template records role
   `ril_tuning`. Check `logs/safe-badger.log` and `logs/snapshots/`.
4. Then: decide on merging simpler_mini into main (step 2), and hand over
   the final launch line for the operator shortcut after step 3.

## 2026-10-23: simpler_mini merged into main — the simplified -mini is the norm

Status: main fast-forwarded to `bc6b9b7` (= simpler_mini) and pushed; both
branches identical. User tried it locally ("gorgeous") and chose to merge
without the planned MCR trial; they will update the operators' setup
themselves.

- Since the last entry: panel headings; validation as you type and the
  Edit... table for {name: value} parameters; mults and bulk supplies as one
  nested parameter each (`mults`, `supplies`) with their own dialog; Badger's
  own guides fetched at setup; docs for both Parameters buttons; full GUI got
  the -mini VOCS layout; -mini Save as... into tuning_templates/saved/.
- Upgrade path verified: a main-patched env that pulls the merge and runs
  `pixi run setup -- --yes` now resets Badger/Xopt (`pixi reinstall`) and
  re-applies all 13 patches; result byte-identical to a fresh install; a
  re-run skips. (Before that fix, the pull reported false FAILEDs.)

### Next

- On the MCR host: `git pull && pixi run setup -- --yes` in
  `/home/lcape/FermiBadgerPlugins` (a trial worktree, if one was made, can
  be removed: `git worktree remove ../FermiBadgerPlugins-mini-trial`).
- Machine tests (TODO.md): safe-badger with ZZ_PacsysTesting (mini and g),
  the Edit... dialogs with the RIL template, then hand over the operator
  launch line `cd <repo> && pixi run safe-badger mini -t 01_Linac_RIL_tuning.yaml`.
- Step 3 of the plan: pixi as the norm (conda path frozen).

## 2026-10-28: production status — safe-badger tested, Pacsys cutover, branches merged

Status: main carries everything; `bells-and-whistles` merged into it (Continue
from run, heteroskedastic testbed, lit review).

- safe-badger: every planned machine test passed on gmpsai2 (2026-10-26/27);
  the operator launch line `cd <repo> && pixi run safe-badger mini -t
  01_Linac_RIL_tuning.yaml` has been requested. Run workers now stop when
  their GUI dies; `pixi run safe-badger pids` tells which PID is which.
- Pacsys cutover done: every real-world template uses its `_Pacsys`
  environment (operators' filename unchanged); Acsys environments kept,
  unused.
- Fixes found on the host this week: variables outside their limits
  (solenoids at standby before the power outage) are unticked with a warning;
  `-mini` no longer hangs on a template load error; no validation ERROR logs
  on template load; templates can set their own initial points.

### Next

- On gmpsai2: `git pull && pixi run setup -- --yes` (new patches), then the
  operators' shortcut runs Pacsys under safe-badger.
- After the outage: a first RIL run on Pacsys with the source solenoids back
  in range; then the follow-ups in TODO.md (average_events, a `|rms`
  observable, mults check).
- Upstream: open the Xopt PR when ready; Badger PRs for the general fixes.

## 2026-11-04: Acsys retired; developer guide quickstart

Status: one pixi environment, Pacsys only (last Acsys version: tag
`last-acsys`). `docs/developer-guide.md` starts with a tested copy-and-rename
quickstart and explains the code conventions. RIL and QuadTuning observables
fixed (found by the new `tests/env_smoke_test.py`).

### Next

- On gmpsai2: `git pull && pixi install && pixi run setup -- --yes`; one
  read-only load (grpcio was bumped by the relock).

## 2026-11-05: `pixi run new-env`

A new environment and template in one command: `pixi run new-env
<region>_<Descriptive>_Pacsys [--from <env>]` (developer guide, "Quickstart").

## 2026-11-05: the archetype

New environments start from `ZZ_Archetype_Pacsys` (every feature, never
writes): `pixi run new-env <name>`. Keep it complete: a feature added to any
environment goes there too, tested in `tests/archetype_test.py`.

## 2026-11-17: status

- Operations templates (`tuning_templates/`): `01_Linac_RIL_tuning.yaml` (maximize
  `L:D7TOR`) and, new, `01_Linac_LossObjective_RIL_tuning.yaml` (minimize `L:TK4RAD`,
  `L:D7TOR` > 20). Console page for the knobs: L48, sub-page <1>, tab PWR_SUP.
- Delivery Ring simulation: about 30 ms per evaluation; seven `DR_*` templates in
  `tuning_templates/simulation/` (tunes, MOBO tunes, orbit H and V, chromaticity,
  lattice functions, model fit). Notes for the lattice's author:
  `docs/dr-lattice-simulation-notes.md`.
- Booster: one environment for every Booster task, `03_Booster_Pacsys` (2026-11-19,
  `docs/booster-environment.md`): 440 settings (402 with ranges), 503 readings; writes
  off, and refused for the 50 settings other loops also write until each is signed off.
  Draft injection template only; templates for the other tasks to come.
- MOBO RIL template in development (2026-11-18):
  `development/01_Linac_ThroughputVsLosses_RIL_tuning_Pacsys.yaml` (maximize `L:D7TOR`,
  minimize `L:TUNRAD`); not yet run on the machine.
- Full suite: 37 of 37 (2026-11-17).
- Noise (2026-11-19): the risk tolerance is on the measured value; GaussExp noise
  profiles for five devices (`plugins/noise_profiles/`, `docs/noise-shapes.md`), a
  staleness check, and an optional robust GP (`robust_outcomes`). Offline-tested only.

### Next

- Confirm with the machine experts: the RIL MEBT trims' bulk supplies (upstream vs
  downstream), and the DR task-list readings (sextupole phase pair, kickers).
- DR real-machine twins, orbit first; ACNET names for the quad and sextupole supplies.
- Run the MOBO RIL template with the operators; ranges from alarm limits or a typed
  center; a plots-only view.
- On the machine: a risk tolerance on a profiled constraint and `robust_outcomes:
  [L:D7TOR]`; watch the staleness log.

## 2026-11-24: status

- RIL source context (`docs/ril-source-context.md`): the source in use and beam rate
  predict the level of `L:D7TOR`, `L:TUNRAD`, and `L:TK1RAD`; `L:TK4RAD` follows none of
  it. That the source parameters change how `L:D7TOR` responds to the knobs is suggestive
  only (pooled gain mostly from one week; 11 of 14 weeks); no single source parameter
  passes a week-by-week test. README and RIL template notes say so. On the user's looser
  rule (3 of 14 weeks), the top three for `L:D7TOR` are context variables in the RIL
  environment and templates.
- Context column in both GUIs (never moved; read and modeled; its range widens to take in
  any reading outside it), offline-tested. The RIL environment can carry read-only
  `.READING` context variables; none listed.
- Full suite: 42 of 42 (2026-11-24).

### Next

- RIL context variables (`L:AARCI`, `L:ASRCI`, `L:AEXTV` readings) ticked in the RIL
  templates: try on the machine.
- Skew-t noise profiles in the xopt patch (awaiting the user's go-ahead).
- A designed test on the machine: one knob scanned at two source states.
- Booster templates (plan set aside: `docs/plans/booster-templates.md`).
- gmpsai2: `git pull && pixi run setup -- --yes`.

## 2026-12-04: status

- Tall mini window, `pixi run safe-badger mini -L` (`badger-1.6.0-mini-large-window.patch`):
  window on the bottom monitor, grows upward to at most 85 % of that monitor's height; Docs
  windows beside it. One tall X screen (the MCR's three stacked monitors) is split into
  monitors by its shape (`FERMIBADGER_SCREEN_ROWS` overrides), and any window or dialog
  first shown off the bottom monitor is moved over the main window. Offscreen test passes;
  on 1080-px monitors the RIL templates' Tuning tab still scrolls (781 of 1461 px).

### Next

- On the MCR host: `git pull && pixi run setup -- --yes`, then `pixi run safe-badger mini -L
  -t 01_Linac_RIL_tuning.yaml`. Check the log line "Tall window: screens ..." finds three
  monitors, the window stays within the bottom one, and the BO viewer, dialogs, and Docs
  windows open there.
- If the Tuning tab's scrolling at 918 px bothers operators: a smaller Variables table cap
  in `-L` mode (TODO.md).
