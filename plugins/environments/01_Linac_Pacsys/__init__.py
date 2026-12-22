# The Linac's environment, from the ion sources to the 400 MeV line, and the operations
# environment for RIL tuning (enlarged and renamed from 01_Linac_RIL_tuning_Pacsys 2026-12-17).
# Its conventions (mults, BulkPS, periodic devices,
# -SETPOINT observables, averaging, computed observables) are explained in
# docs/developer-guide.md; new environments start from ZZ_Archetype_Pacsys instead.
#
# Devices: devices.csv beside this file, built by scripts/make_linac_devices.py from the
# fermi-ad/ad-tools Linac and 400 MeV line catalogs, the device database, 90 days of logged
# settings, and the Booster table for shared devices; the devices set by hand before the table
# keep their ranges (range_source hand). docs/linac-environment.md has the sources and rules.
#
# SAFETY: settings another loop also writes (devices.csv column auto_written: the autosteer
# trims L:D01, D02, D04, D72-D74 TMH/V) are refused unless allow_auto_written names them, the
# hardware owner's sign-off (user, 2026-12-17: today's devices included). Mult members are
# checked after the mult is expanded.
#
# Read/set pairs: the cavity and tank phases are variables named "READING,SETTING,tolN@T"
# (written to the setpoint, settled on the measured phase; BasicPacsysInterface).
# Tied settings (TIED): L:RFBPAN is written with L:RFBPAH, or the buncher regulator misbehaves.
import csv
import os
import time

from badger import environment
from badger.errors import BadgerNoInterfaceError
from typing import Dict, List
from periodic import unwrap
from supply_limits import (BulkPSLimits, OBSERVABLE_PREFIX as BULK_PS_PREFIX, bulk_ps_observable,
                           bulk_ps_observables, clip_to_bulk_ps_limits)
from mults import Mult, expand_mults, is_mult, mult_name, mult_members, OOB_PREFIX
from device_table import load
from pydantic import AliasChoices, Field, PrivateAttr

# Bulk power supplies: each feeds a few trims and trips off if they draw too much
# together. Sources A and B and MEBT Q1 and Q2 each have their own bulk supply; the two
# sources must not interfere. Source A's supply limits the sum of the positive currents
# and, separately, the magnitude of the sum of the negative ones, to 8 A each; the
# others limit the sum of |I|, rated 7.0 A (confirmed 2026-10-28). Module level so the observables below
# can be listed from it.
_BULK_PS = {
    'SourceATrims': {'positive': 8.0, 'negative': 8.0,
                     'devices': ['L:ATRMHU', 'L:ATRMVU', 'L:ATRMHD', 'L:ATRMVD']},
    'SourceBTrims': {'limit': 7.0, 'devices': ['L:BTRMHU', 'L:BTRMVU', 'L:BTRMHD', 'L:BTRMVD']},
    'MEBTQ1trims':  {'limit': 7.0, 'devices': ['L:MUQ1H', 'L:MUQ1V', 'L:MDQ1H', 'L:MDQ1V']},
    'MEBTQ2trims':  {'limit': 7.0, 'devices': ['L:MUQ2H', 'L:MUQ2V', 'L:MDQ2H', 'L:MDQ2V']},
}

# Context variables, for Badger's Context column (read every step and modeled, never moved):
# ion-source parameters that matter to the RIL objectives. Each is a reading, named with its
# property (e.g. "L:AEXTSV.READING"): set_variables refuses a .READING name and
# safe-badger's snapshot skips it, so nothing here can write an ion-source device. Range:
# the 0.5th-99.5th percentiles of logged 5-minute medians with beam, while that source fed
# the RIL (scripts/ril_context_study.py --ranges), rounded outward; a reading outside it
# widens it. Which: the top three source parameters for L:D7TOR by forward selection on
# held-out weeks, the user's rule (better in at least 3 of 14 weeks, pooled R2 up at least
# 0.01; docs/ril-source-context.md). Each source's own; a template ticks Context for the
# source in use.
#
# Also drift-tube quad supplies that wander, step, or drop out (e-log, 2026-10 to 12;
# docs/linac-environment.md): a template that tunes their neighbors reads them as context,
# so a jump during a run is modeled, not blamed on the knobs. Range: the alarm nominal
# +- (alarm tolerance + 2 A), alarm blocks read 2026-12-22, rounded to 0.1 A (a judgment,
# untested); a reading outside it widens it, as above.
_CONTEXT = {
    "L:AARCI.READING": [11.41, 11.80],     # source A arc current
    "L:ASRCI.READING": [1.895, 1.907],     # source A source heater current
    "L:AEXTV.READING": [-33.32, -32.52],   # source A extractor volts (kV)
    "L:BARCI.READING": [12.80, 13.09],
    "L:BSRCI.READING": [2.001, 2.008],
    "L:BEXTV.READING": [-33.28, -33.11],
    "L:QPS112.READING": [211.0, 227.0],    # jumps, several a shift (2026-12-18)
    "L:QPS114.READING": [205.0, 215.0],    # drifted to its limit (2026-12-15)
    "L:QPS233.READING": [115.3, 126.3],    # steps (2026-12-16)
    "L:QPS302.READING": [150.8, 160.8],    # steps and drift (2026-11-21, 22)
    "L:QPS305.READING": [126.7, 136.7],    # fell 2.7 A (2026-12-15)
    "L:QPS406.READING": [129.5, 139.5],    # drops out to zero (2026-12-04)
    "L:QPS407.READING": [135.0, 145.0],    # regulation cards replaced (2026-12-07)
    "L:QPS413.READING": [177.4, 187.4],    # toggles into alarm (2026-11-20 to 12-11)
    "L:QPS417.READING": [144.9, 156.9],    # noisy readback (2026-12-08)
}

_TABLE = os.path.join(os.path.dirname(__file__), "devices.csv")
_VARIABLES, _OBSERVABLES, _GUARDED = load(_TABLE)
with open(_TABLE, newline="") as _f:  # phases, settings and readings: {device: period}
    _PERIODIC = {r["device"]: float(r["period"]) for r in csv.DictReader(_f) if r.get("period")}
# {follower: (leader, offset)}: a write to either writes both, follower = leader + offset.
# L:RFBPAN (nominally the decommissioned NTF beam's buncher phase) must match L:RFBPAH for the
# buncher regulator to work (user, 2026-12-17: something broke; they used to be independent).
# Operators kept it 0.3-0.5 deg above (27 settled states, 2026-11-17 to 12-16); 0.0 is the
# user's "same value": change the offset here if the regulator wants the operators' 0.4.
TIED = {"L:RFBPAN": ("L:RFBPAH", 0.0)}


class Environment(environment.Environment):
    name = "01_Linac_Pacsys"
    variables = { # Also may be taken as Observables
        **_VARIABLES,
        # Mults (console-style knobs): integer step count in the knob's range; each member quad is
        # written as as_found + coefficient * step * steps (see mults).
        "mult:MUQ": [-10, 10],
        "mult:MDQ": [-10, 10],
        **_CONTEXT,
    }
    observables = [ # Also used as Constraints and Observables
        *_OBSERVABLES,
        "L:D73BPV-SETPOINT", "L:D74BPV-SETPOINT", "B:VPQ2-SETPOINT", # for the live data.
        "L:D7TOR-SETPOINT",  # throughput held near a target (Tank 4 quad template)
        "AutosteerTrimLoad", "AutosteerPositionError",  # the 400 MeV autosteer (see below)
        "VTrajError_SumSqBPM_calc", 
        "W_SumLosses", 
        "DummySumSq",
        # Each bulk supply's budget(s): BulkPS_<group> (sum |I|), or BulkPS_<group>_Pos and
        # _Neg for one with separate + and - limits. Listed from the defaults in _BULK_PS.
        *bulk_ps_observables(_BULK_PS),
        # fraction of the last mult step lost to a member's hard bounds (0 good, 1 = member could not move)
        "MultOOB_MUQ", "MultOOB_MDQ",
    ]
    #sample_event:  str = '@e,52,e,0'
    sample_events: Dict[str, str] = {'default':'@e,52,e,0', 'B:BOOEFF': '@e,1f,e,0'}
    # {reading device or 'default': N}: an observable is the mean of N fresh events (N > 1
    # needs a streaming sample event, not @i). Costs N cycles per evaluation; smoother objectives.
    average_events: Dict[str, int] = {'default': 1}
    settings_role: str = 'ril_tuning_fake'
    allow_auto_written: List[str] = []  # SAFETY: see the module comment
    # seconds to wait after each write before the readings are taken: for a loop that answers
    # slowly (the 400 MeV autosteer moves its trims about once a minute). 0: no wait.
    settle_seconds: float = 0.0
    debug:         bool= False
    # {reading device: period} for phase-like devices, in the device's own units.
    # Renamed from 'periods' 2026-11-05; the old name still loads (saved templates, past runs).
    periodic_devices: Dict[str, float] = Field({'L:RFQPAH': 360.0, 'L:RFBPAH': 360.0, 'L:RFBPAN': 360.0,
                                                'L:V5QSET': 360.0, **_PERIODIC},
        validation_alias=AliasChoices('periodic_devices', 'periods'))
    # Bulk power supplies (see _BULK_PS above). set_variables clips the largest current in a
    # budget toward zero to stay under its limit; each budget is also an observable.
    BulkPS_Limit: BulkPSLimits = _BULK_PS
    # Mults: {name: {step: size, members: {DEV: coefficient}}}. Variable mult:<name> is the integer
    # step count; member = as_found + coefficient * step * steps, clipped to the member's bounds with
    # the lost fraction reported as MultOOB_<name>. Operators adjust steps and members here.
    # Coefficients 20.0 and step size 0.05 confirmed by the user on 2026-10-08.
    mults: Dict[str, Mult] = {
        'MUQ': {'step': 0.05, 'members': {'L:MUQ1': 20.0, 'L:MUQ2': 20.0}},
        'MDQ': {'step': 0.05, 'members': {'L:MDQ1': 20.0, 'L:MDQ2': 20.0}}}
    _as_found:   dict = PrivateAttr(default_factory=dict)   # member settings at first touch of a mult (run start)
    _mult_steps: dict = PrivateAttr(default_factory=dict)   # {name: int} last step count applied
    _mult_oob:   dict = PrivateAttr(default_factory=dict)   # {name: lost fraction} from the last step
    # The 400 MeV autosteer (page L8; the e-log's "Linac autosteer"): about once a minute it moves
    # its trims L:D72-74TM* to hold six supercycle-averaged positions on their targets, and
    # stops when a position is out of its tolerance (e-log 272429, 290491).
    # AutosteerTrimLoad: the worst trim's |reading - nominal| / tolerance (1 = at its alarm
    # limit; nominal in setpoints, tolerance here; both from the trims' alarm blocks, 2026-12-17).
    # AutosteerPositionError: the worst position's |reading - target| / tolerance (targets in
    # setpoints: the control file's, 148 on 2026-12-17; tolerances: PLACEHOLDERS, 0.5 mm: the
    # program's own are not exposed as devices; ask its keeper).
    autosteer_trim_tol: Dict[str, float] = {'L:D72TMH': 2.0, 'L:D72TMV': 2.0, 'L:D73TMH': 2.9,
                                            'L:D73TMV': 4.0, 'L:D74TMH': 2.0, 'L:D74TMV': 2.0}
    autosteer_position_tol: Dict[str, float] = {'L:D73HPA': 0.5, 'L:D73VPA': 0.5, 'L:D74HPA': 0.5,
                                                'L:D74VPA': 0.5, 'L:Q2HPA': 0.5, 'L:Q2VPA': 0.5}
    #setpoints:     Dict[str, float] = {'defaults': None}
    setpoints:     Dict[str, float | None] = {'defaults': None,
                           'L:D73BPH':  1.2,
                           'L:D73BPV': -0.53,
                           'L:D74BPH':  0.341,
                           'L:D74BPV': -1.7,
                           'B:HPQ2':    1.348,
                           'B:VPQ2':  16.2,
                           # the autosteer's trims' nominal (alarm blocks) and positions' targets
                           # (control file 148), 2026-12-17: see autosteer_trim_tol
                           'L:D72TMH': -1.007, 'L:D72TMV': 0.7129, 'L:D73TMH': 0.0006,
                           'L:D73TMV': 0.0, 'L:D74TMH': 1.62, 'L:D74TMV': -0.5261,
                           'L:D73HPA': 1.209, 'L:D73VPA': -0.520, 'L:D74HPA': 0.284,
                           'L:D74VPA': 2.87, 'L:Q2HPA': 0.383, 'L:Q2VPA': 16.32}
    w_sumsq:       Dict[str, float] = {"L:DELM18": 1., "L:D00LM": 1., "L:D0VLM": 1.,
                           "L:D11LM": 1., "L:D12LM": 1., "L:D13LM": 1., "L:D14LM": 1.,
                           "L:D21LM": 1., "L:D22LM": 1., "L:D23LM": 1., "L:D24LM": 1.,
                           "L:D31LM": 1., "L:D32LM": 1., "L:D33LM": 1., "L:D34LM": 1.,
                           "L:D41LM": 1., "L:D42LM": 1., "L:D43LM": 1., "L:D44LM": 1.,
                           "L:D51LM": 1., "L:D52LM": 1., "L:D53LM": 1., "L:D54LM": 1.,
                           "L:D61LM": 1., "L:D62LM": 1., "L:D63LM": 1., "L:D64LM": 1.,
                           "L:D71LM": 1., "L:D72LM": 1., "L:D73LM": 1., "L:D74LM": 1.,
                           "L:DELM15": 1., "L:DELM13": 1., "L:DELM1": 1., "L:DELM12": 1., "L:DELM11": 1., "L:DELM5": 1., "L:DELM6": 1., "L:DELM7": 1.,
                           "L:DELM8": 1., "L:DELM2": 1., "L:DELM3": 1., "L:DELM9": 1., "L:DELM4": 1.}
    # W_SumLosses: each monitor's reading without beam, subtracted before (1 + reading) is weighted and
    # squared. Empty: nothing subtracted, as before. Several monitors read 0.1-1.3 CNT without beam
    # (2026-12-19), which otherwise makes up most of the sum.
    w_sumsq_zero:  Dict[str, float] = {}

    
    def _capture_as_found(self, mult_vars):
        # as-found settings of every mult member, read once per run (first touch of any mult)
        if not mult_vars or self._as_found: return
        self._as_found = dict(self.interface.get_settings(mult_members(self.mults), debug=self.debug))

    def get_variables(self, variable_names: list[str]) -> dict:
        if not self.interface:
            raise BadgerNoInterfaceError
        if self.debug: print ('RIL_tuning asking for variables:', variable_names)
        # Interface BasicPacsysInterface handles (read,set) pairs and optional tolerances.
        mult_vars = [n for n in variable_names if is_mult(n)]
        self._capture_as_found(mult_vars)
        values = {v: float(self._mult_steps.get(mult_name(v), 0)) for v in mult_vars}
        readings = [n for n in variable_names if n.endswith('.READING')]  # context variables
        device_names = [n for n in variable_names if not is_mult(n) and n not in readings]
        if device_names:
            values.update(self.interface.get_settings(device_names, debug=self.debug))
        if readings:
            values.update(self.interface.get_values(readings, debug=self.debug))
        # A periodic setting may be reported on another branch (e.g. -179 for 181);
        # move it onto the branch nearest the middle of the declared bounds.
        for name in variable_names:
            if name in self.periodic_devices:
                lo, hi = self.variables[name]
                values[name] = unwrap(values[name], (lo + hi) / 2, self.periodic_devices[name])
        return values

    def set_variables(self, settable_devices: dict[str, float]):
        if not self.interface:
            if self.debug: print ("not self.interface: {self.interface}.")
            raise BadgerNoInterfaceError
        refused = [n for n in settable_devices if n.endswith('.READING')]
        if refused:
            # RuntimeError, not BadgerError: that one opens a Qt dialog, which a run worker lacks
            raise RuntimeError(f"{', '.join(refused)}: readings, never written; tick Context "
                               "for them in the variable table.")
        mult_vars = [n for n in settable_devices if is_mult(n)]
        if mult_vars:
            self._capture_as_found(mult_vars)
            settable_devices, steps, oob = expand_mults(settable_devices, self.mults,
                                                        self._as_found, self.variables)
            self._mult_steps.update(steps)
            self._mult_oob.update(oob)
        settable_devices = dict(settable_devices)
        for follower, (leader, offset) in TIED.items():
            if follower in settable_devices and leader in settable_devices:
                raise RuntimeError(f"{follower} is written with {leader} (same value); select "
                                   "only one of them in the variable table.")
            if leader in settable_devices:
                settable_devices[follower] = settable_devices[leader] + offset
            elif follower in settable_devices:
                settable_devices[leader] = settable_devices[follower] - offset
        refused = sorted((set(settable_devices) & set(_GUARDED)) - set(self.allow_auto_written))
        if refused and self.settings_role != "nosettings":
            # RuntimeError, not BadgerError: that one opens a Qt dialog, which a run worker lacks
            raise RuntimeError(f"{', '.join(refused)}: also written by another loop (autosteer, "
                               "autotune, or regulation); Badger may not write them until the "
                               "template's allow_auto_written names them (the hardware owner's "
                               "sign-off).")
        settable_devices = clip_to_bulk_ps_limits(settable_devices, self.BulkPS_Limit,
                                                 lambda devs: self.interface.get_settings(devs, debug=self.debug))
        # Interface BasicPacsysInterface handles (read,set) pairs and optional tolerances.
        self.interface.set_values(settable_devices, settings_role=self.settings_role,
                                  periods=self.periodic_devices, debug=self.debug)
        if self.settle_seconds > 0 and self.settings_role != "nosettings":
            time.sleep(self.settle_seconds)

    def get_observables(self, observable_names: list[str]) -> dict:        
        if not self.interface:
            raise BadgerNoInterfaceError
        requested = list(observable_names)  # the caller's list stays as it was
        observable_names = list(observable_names)
        calc_these = []
        if 'VTrajError_SumSqBPM_calc' in observable_names: # Ensure the inputs to the calc will be read
            for input_dev in ["L:D73BPV-SETPOINT", "L:D74BPV-SETPOINT", "B:VPQ2-SETPOINT"]:
                if not input_dev in observable_names: observable_names.append(input_dev)

        autosteer = {'AutosteerTrimLoad': self.autosteer_trim_tol,
                     'AutosteerPositionError': self.autosteer_position_tol}
        for calc, tols in autosteer.items():  # computed below from -SETPOINT errors
            if calc in observable_names:
                observable_names.remove(calc)
                observable_names += [f'{d}-SETPOINT' for d in tols if f'{d}-SETPOINT' not in observable_names]

        if 'W_SumLosses' in observable_names: # Ensure the inputs to the calc will be read
            for input_dev in list(self.w_sumsq.keys()):
                if not input_dev in observable_names: observable_names.append(input_dev)
            observable_names.remove('W_SumLosses') # computed below, not read

        bulk_ps_names = [n for n in observable_names if n.startswith(BULK_PS_PREFIX)]
        for n in bulk_ps_names: observable_names.remove(n)
        oob_names = [n for n in observable_names if n.startswith(OOB_PREFIX)]
        for n in oob_names: observable_names.remove(n)

        get_these_observables = []
        for observable_name in observable_names:
            if observable_name.count("_calc") > 0: calc_these.append(observable_name)
            else: get_these_observables.append(observable_name)
            
        if self.debug: print ('get_observables() will ask for values of ', get_these_observables)
        # Interface BasicPacsysInterface handles (read,set) pairs and optional tolerances.
        result = self.interface.get_values(get_these_observables,
                                           sample_events=self.sample_events,
                                           setpoints   =self.setpoints,
                                           periods     =self.periodic_devices,
                                           average_events=self.average_events,
                                           debug=self.debug)
        if len(calc_these)>0:
            if 'VTrajError_SumSqBPM_calc' in calc_these:
                sumsqerror = 0.0
                for sqerror in ["L:D73BPV-SETPOINT", "L:D74BPV-SETPOINT", "B:VPQ2-SETPOINT"]:
                    sumsqerror += result[sqerror]
                result['VTrajError_SumSqBPM_calc'] = sumsqerror
        if "W_SumLosses" in requested and len(self.w_sumsq.keys())>0:
            sumsq = 0.0
            for dev_read, weight in self.w_sumsq.items():
                if dev_read not in result.keys(): print (f'Unable to find {dev_read} among the read-back results: {list(result.keys())}')
                sumsq += pow(weight * (1.0+result[dev_read]-self.w_sumsq_zero.get(dev_read, 0.0)), 2.0) # Add unity, then scale by the weight, then square and add to the sum.
            result['W_SumLosses'] = sumsq
        for calc, tols in autosteer.items():  # the worst |reading - setpoint| / tolerance
            if calc in requested:
                result[calc] = max(result[f'{d}-SETPOINT'] ** 0.5 / tol for d, tol in tols.items())
        for name in bulk_ps_names:
            result[name] = bulk_ps_observable(self.BulkPS_Limit, name,
                                              lambda devs: self.interface.get_settings(devs, debug=self.debug))
        for name in oob_names:
            result[name] = self._mult_oob.get(name[len(OOB_PREFIX):], 0.0)

        # Only what was asked for: not the inputs read just for a calculation
        return {name: result[name] for name in requested if name in result}







