"""Offline smoke test of a Pacsys environment: pacsys's FakeBackend, with 0.1% noise on
its readings (tests/noisy_fake.py), stands in for ACNET, so nothing is read from or
written to a real device.

For each environment: read a few plain variables, set one to its low hard limit
(checking the value written), and read a few plain observables. Mults, read/set pairs, arrays
and computed observables need their own test (see tests/mults_test.py,
tests/periodic_phase_test.py, tests/env_fixes_test.py).

Run from the repo root:
    pixi run python tests/env_smoke_test.py                          # every Pacsys environment
    pixi run python tests/env_smoke_test.py 01_Linac_MyTask_Pacsys   # just yours
"""
import contextlib
import importlib
import io
import sys
from pathlib import Path

sys.path.insert(0, "plugins")
from noisy_fake import NoisyFakeBackend  # noqa: E402  readings carry 0.1% noise
from pydantic import ValidationError  # noqa: E402
from interfaces.BasicPacsysInterface import Interface  # noqa: E402


def plain(name):  # an ordinary setting: no pair, mult, array, reduction, -SETPOINT, or
    # .READING (a context variable: read, never set; tests/env_fixes_test.py covers it)
    return (name[1:2] == ":" and not any(c in name for c in ",[|") and "-SETPOINT" not in name
            and not name.endswith(".READING"))


def smoke(env_name):
    E = importlib.import_module(f"environments.{env_name}").Environment
    try:
        env = E(interface=Interface(), settings_role="testing")  # any role: the fake accepts it
        writes = True
    except ValidationError:  # an environment that never writes (the archetype)
        env, writes = E(interface=Interface()), False
    fb = env.interface._backend_override = NoisyFakeBackend()
    env.interface._timeout = 1.0

    variables = [v for v in E.variables if plain(v)]
    for dev in variables:  # all of them: a BulkPS clip reads the other members
        lo, hi = E.variables[dev]
        fb.set_reading(f"{dev}.SETTING", (lo + hi) / 2)  # start mid-range; an environment
        fb.set_reading(f"{dev}@i", (lo + hi) / 2)        # may read either the setting or the reading
    # reads: any three; the write: the first one the environment does not guard (a
    # table-driven environment refuses its guarded settings, plugins/device_table.py)
    unguarded = [v for v in variables if v not in getattr(E, "guarded", {})]
    variables = variables[:3]
    observables = [o for o in E.observables if plain(o)][:3]
    events = getattr(env, "sample_events", {})
    for dev in observables:
        event = events.get(dev, events.get("default", "@i"))  # the interface's default
        fb.set_reading(dev + event, 1.0)  # keyed by the DRF read, event included

    with contextlib.redirect_stdout(io.StringIO()):
        if variables:
            got = env.get_variables(variables)
            assert sorted(got) == sorted(variables), got
            target = unguarded[0] if unguarded else None
            if target:
                lo = E.variables[target][0]
                env.set_variables({target: lo})
                written = fb.get_written_value(f"{target}.SETTING")
                assert written == (lo if writes else None), (target, written, lo, writes)
        if observables:
            got = env.get_observables(list(observables))
            assert sorted(got) == sorted(observables), got
            assert all(abs(v - 1.0) < 0.01 for v in got.values()), got  # 1.0 +- 0.1% noise
    print(f"ok    {env_name}  ({len(variables)} vars, {len(observables)} obs{'' if writes else ', never writes'})")


names = sys.argv[1:] or sorted(p.parent.name for p in Path("plugins/environments").glob("*/configs.yaml")
                               if "BasicPacsysInterface" in p.read_text())
for n in names:
    smoke(n)
print("ENV SMOKE TEST PASSED")
