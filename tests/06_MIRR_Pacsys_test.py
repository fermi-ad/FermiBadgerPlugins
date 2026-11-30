"""Offline check of the Main Injector and Recycler environments (06_MIRR_MainInjector_Pacsys,
06_MIRR_Recycler_Pacsys; shared code in plugins/device_table.py), on pacsys's
FakeBackend with 0.1% noise on its readings (tests/noisy_fake.py; settings stay exact):
nothing reaches ACNET. When you change or delete a feature, change or delete its lines
here; a failure names the line.

Run from the repo root:
    pixi run python tests/06_MIRR_Pacsys_test.py
"""
import contextlib
import csv
import importlib
import io
import sys

sys.path.insert(0, 'plugins')
from noisy_fake import NoisyFakeBackend  # noqa: E402  readings carry 0.1% noise
from interfaces.BasicPacsysInterface import Interface  # noqa: E402


def quiet(fn, *a, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


for NAME, P, knob, bpm, dcct in (('06_MIRR_MainInjector_Pacsys', 'I', 'I:H606', 'I:HP606', 'I:BEAM'),
                                 ('06_MIRR_Recycler_Pacsys', 'R', 'R:H606', 'R:HP606', 'R:BEAM')):
    E = importlib.import_module(f'environments.{NAME}').Environment
    rows = list(csv.DictReader(open(f'plugins/environments/{NAME}/devices.csv')))
    env = E(interface=Interface())
    assert env.settings_role == 'nosettings' and env.allow_guarded == []

    # --- the device table: correctors are variables with a range, readings observables;
    # every name carries the ring's prefix; excluded devices (not in the database) are unused
    assert len(E.variables) > 150 and all(lo < hi for lo, hi in E.variables.values())
    assert all(d.startswith(f'{P}:') for d in [*E.variables, *E.observables])
    assert knob in E.variables and bpm in E.observables and dcct in E.observables
    assert not set(E.variables) & set(E.observables)
    excluded = {r['device'] for r in rows if r['role'] == 'excluded'}
    assert not excluded & (set(E.variables) | set(E.observables))
    assert set(E.guarded) <= {r['device'] for r in rows if r['role'] == 'variable'}

    fb = env.interface._backend_override = NoisyFakeBackend()
    env.interface._timeout = 5.0
    object.__setattr__(env, 'settings_role', 'testing')  # a writing role, for the fake only

    # --- get_variables: plain settings, exact
    fb.set_reading(f'{knob}.SETTING', 0.5)
    assert quiet(env.get_variables, [knob]) == {knob: 0.5}

    lo, hi = E.variables[knob]
    v1, v2, v3 = (lo + f * (hi - lo) for f in (0.25, 0.5, 0.75))  # within its range
    # --- set_variables: written; a guarded setting (another loop also writes it, or a ramp
    # table) is refused unless allow_guarded names it, and nothing of that request is written
    Open = type('Open', (E,), {'guarded': {}})
    quiet(Open(interface=env.interface, settings_role='testing').set_variables, {knob: v1})
    assert fb.get_written_value(f'{knob}.SETTING') == v1
    if P == 'I':  # the real table: I:H606's setting is a ramp table (elements 1-127 in use)
        assert 'ramp table' in E.guarded.get(knob, ''), E.guarded.get(knob)
        n = len(fb.writes)
        try:
            quiet(env.set_variables, {knob: v2})
            raise AssertionError('a ramp-table setting was written')
        except RuntimeError as error:
            assert 'ramp table' in str(error), error
        assert len(fb.writes) == n, fb.writes
    Guarded = type('Guarded', (E,), {'guarded': {knob: 'a test reason'}})
    g = Guarded(interface=env.interface, settings_role='testing')
    before = len(fb.writes)  # fb.writes is a fresh copy each time: compare counts
    try:
        quiet(g.set_variables, {knob: v3})
        raise AssertionError('a guarded setting was not refused')
    except RuntimeError as error:
        assert knob in str(error) and 'a test reason' in str(error), error
    assert len(fb.writes) == before, fb.writes
    object.__setattr__(g, 'allow_guarded', [knob])  # the hardware owner's sign-off
    quiet(g.set_variables, {knob: v3})
    assert fb.get_written_value(f'{knob}.SETTING') == v3

    # --- get_observables: only the requested names, the caller's list untouched
    fb.set_reading(bpm, 1.5)
    fb.set_reading(dcct, 40.0)
    asked = [bpm, dcct]
    out = quiet(env.get_observables, asked)
    assert asked == [bpm, dcct] and sorted(out) == sorted(asked), out
    assert abs(out[dcct] - 40.0) < 0.4, out
    print(f'{NAME}: {len(E.variables)} variables, {len(E.observables)} observables, '
          f'{len(excluded)} excluded, {len(E.guarded)} guarded')
print('06_MIRR_Pacsys TEST PASSED')
