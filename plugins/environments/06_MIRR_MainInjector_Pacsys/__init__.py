# The Main Injector: every device a Main Injector tuning template may use (variables, objectives,
# constraints, observables), read from devices.csv beside this file. That table is built by
# scripts/make_mirr_devices.py from the fermi-ad/ad-lattices device atlas (device names),
# the device database (units, setting limits), and 90 days of data-logger settings
# (docs/mirr-environments.md has the sources and rules). Everything here is a DRAFT:
# devices and ranges are unconfirmed until the hardware owners sign off.
#
# SAFETY: settings another loop also writes, and ramp tables (devices.csv columns
# auto_written, ramp_table), are refused unless allow_guarded names them; the environment
# reads only (settings_role 'nosettings') until a template names a writing role. See
# plugins/device_table.py.
import os

from device_table import TableEnvironment, load

_VARIABLES, _OBSERVABLES, _GUARDED = load(os.path.join(os.path.dirname(__file__), "devices.csv"))


class Environment(TableEnvironment):
    name = "06_MIRR_MainInjector_Pacsys"
    variables = _VARIABLES
    observables = _OBSERVABLES
    guarded = _GUARDED
