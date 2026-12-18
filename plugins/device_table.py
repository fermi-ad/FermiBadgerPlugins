"""Environments whose devices are listed in a devices.csv beside them (the Main Injector
and Recycler environments, 06_MIRR_*_Pacsys, tables built by scripts/make_mirr_devices.py;
the Linac's 01_Linac_Pacsys, by scripts/make_linac_devices.py, which uses load()
only):
load the table, and a base class that reads settings, writes them, and reads
observables, through the pacsys interface.

SAFETY: set_variables refuses to write a guarded setting unless allow_guarded names it,
after its hardware owner signs off. Guarded: one whose logged value changes on more than
10 % of its readings, likely also written by another loop (table column auto_written),
and one whose setting is a ramp table with more than its first element in use (column
ramp_table): a bare .SETTING reads and writes element 0 only, which in a ramp is just its
first entry. An environment reads only (settings_role 'nosettings') until a template
names a writing role.
"""
import csv
from typing import ClassVar, Dict, List

from badger import environment
from badger.errors import BadgerNoInterfaceError


# where a variable's hard limits came from; 'none' (no usable range) leaves it out.
# hand: set by hand in the environment before its table existed (01_Linac_Pacsys);
# booster: copied from the Booster table for a device both environments hold.
# settings: from the setting's own write history (the Linac, 2026-12-17)
RANGE_SOURCES = ("logged", "db", "hand", "booster", "settings")


def load(path):
    """(variables {device: [lo, hi]}, observables [device], guarded {device: reason}) from
    a devices.csv; variables without a usable range (range_source 'none') are left out."""
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    variables = {r["device"]: [float(r["lo"]), float(r["hi"])] for r in rows
                 if r["role"] == "variable" and r["range_source"] in RANGE_SOURCES}
    observables = [r["device"] for r in rows if r["role"] == "observable"]
    guarded = {r["device"]: "also written by another loop" for r in rows
               if r.get("auto_written") == "True"}
    guarded |= {r["device"]: "a ramp table (Badger writes element 0 only)" for r in rows
                if r.get("ramp_table") == "True"}
    return variables, observables, guarded


class TableEnvironment(environment.Environment):
    guarded: ClassVar[dict] = {}  # {device: reason}; a subclass sets it from its table

    settings_role: str = "nosettings"
    debug: bool = False
    sample_events: Dict[str, str] = {}
    average_events: Dict[str, int] = {"default": 1}
    allow_guarded: List[str] = []  # SAFETY: see the module docstring

    def get_variables(self, variable_names: list[str]) -> dict:
        if not self.interface:
            raise BadgerNoInterfaceError
        return self.interface.get_settings(variable_names, debug=self.debug)

    def set_variables(self, settable_devices: dict[str, float]):
        if not self.interface:
            raise BadgerNoInterfaceError
        refused = sorted(set(settable_devices) & set(self.guarded) - set(self.allow_guarded))
        if refused and self.settings_role != "nosettings":
            # RuntimeError, not BadgerError: that one opens a Qt dialog, which a run worker lacks
            raise RuntimeError("; ".join(f"{d}: {self.guarded[d]}" for d in refused)
                               + ". Badger may not write these until allow_guarded names them "
                               "(the hardware owner's sign-off).")
        self.interface.set_values(settable_devices, settings_role=self.settings_role,
                                  debug=self.debug)

    def get_observables(self, observable_names: list[str]) -> dict:
        if not self.interface:
            raise BadgerNoInterfaceError
        requested = list(observable_names)  # never change the caller's list
        result = self.interface.get_values(requested, sample_events=self.sample_events,
                                           average_events=self.average_events, debug=self.debug)
        return {n: result[n] for n in requested}
