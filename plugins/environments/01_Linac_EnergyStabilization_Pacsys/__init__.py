from typing import Dict
from badger import environment
from pydantic import AliasChoices, Field
from badger.errors import BadgerNoInterfaceError
from periodic import unwrap

class Environment(environment.Environment):
    name = "01_Linac_EnergyStabilization_Pacsys"
    # Read/set pairs: Badger writes the cavity phase setpoint (L:LDPADJ, L:L7PADJ) and waits
    # until N successive readings of the measured phase (L:CDPHAS, L:C7PHAS) lie within T.
    # A pair's value is its SETTING's: the measured phase is on another scale (L:C7PHAS
    # about 78 deg above L:L7PADJ, 2026-12-17), so a window around it would jump the setpoint.
    # T: the 99th percentile of the spread of 3 successive 1 s readings at rest (logger,
    # 2026-12-15 and 17; untested as a settling criterion; was 0.1 and 0.45, below the noise).
    # Bounds: one period, inside the setpoints' database limits (L:L7PADJ 0-500, L:LDPADJ
    # 0-450); a window near 0 or 360 is clipped there rather than crossing the wrap.
    variables = {
        "L:V5QSET": [-38., -32.],
        "L:CDPHAS,L:LDPADJ,tol3@1.5": [0., 360.],
        "L:C7PHAS,L:L7PADJ,tol3@1.0": [0., 360.],
    }
    observables = [
        "B:400DFT",
        "B:400DFT-SETPOINT",
        "B:400DF2",
        "B:400DF2-SETPOINT",
        "DummySumSq",
    ]
    sample_events: Dict[str, str] = {'default': '@e,15,e,0'}
    # 'hold' regulates to the first readback of the run; a number is an explicit target.
    setpoints:     Dict[str, float | str | None] = {'defaults': None, 'B:400DFT': 'hold', 'B:400DF2': 'hold'}
    # {reading device: period} for phase-like devices, in the device's own units.
    # Renamed from 'periods' 2026-11-05; the old name still loads (saved templates, past runs).
    periodic_devices: Dict[str, float] = Field({'L:CDPHAS': 360.0, 'L:C7PHAS': 360.0},
        validation_alias=AliasChoices('periodic_devices', 'periods'))
    settings_role: str = 'nosettings'
    debug:         bool = False

    def get_variables(self, variable_names: list[str]) -> dict:
        if not self.interface:
            raise BadgerNoInterfaceError
        # The current value of a read/set pair is its stored setting (L:LDPADJ, not the
        # measured L:CDPHAS: fixed 2026-12-17). A periodic one may be reported on another
        # branch; move it onto the branch nearest the middle of the declared bounds.
        values = self.interface.get_settings(variable_names, debug=self.debug)
        for name in variable_names:
            reading = self.interface.extract_reading_devices([name])[0]
            if reading in self.periodic_devices:
                lo, hi = self.variables[name]
                values[name] = unwrap(values[name], (lo + hi) / 2, self.periodic_devices[reading])
        return values

    def set_variables(self, settable_devices: dict[str, float]):
        if not self.interface:
            raise BadgerNoInterfaceError
        self.interface.set_values(settable_devices, settings_role=self.settings_role,
                                  periods=self.periodic_devices, debug=self.debug)

    def get_observables(self, observable_names: list[str]) -> dict:
        if not self.interface:
            raise BadgerNoInterfaceError
        return self.interface.get_values(observable_names, sample_events=self.sample_events,
                                         setpoints=self.setpoints, periods=self.periodic_devices,
                                         debug=self.debug)
