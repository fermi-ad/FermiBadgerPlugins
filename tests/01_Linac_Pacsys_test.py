"""Offline check of 01_Linac_Pacsys's device table (enlarged 2026-12-17) and its
write guard, on pacsys's FakeBackend with 0.1% noise on its readings (tests/noisy_fake.py;
settings stay exact): nothing reaches ACNET. Mults, bulk supplies, periodic phases, and
the -SETPOINT observables have their own tests (mults_test, periodic_phase_test, ...).
When you change or delete a feature in the environment, change or delete its lines here;
a failure names the line.

Run from the repo root:
    pixi run python tests/01_Linac_Pacsys_test.py
"""
import contextlib
import importlib
import io
import sys

sys.path.insert(0, 'plugins')
sys.path.insert(0, 'scripts')
from noisy_fake import NoisyFakeBackend  # noqa: E402  readings carry 0.1% noise
from interfaces.BasicPacsysInterface import Interface  # noqa: E402
from make_linac_devices import HAND, OBSERVABLES_TODAY  # noqa: E402
from settings_snapshot import devices_for  # noqa: E402

NAME = '01_Linac_Pacsys'
MOD = importlib.import_module(f'environments.{NAME}')
E = MOD.Environment


def quiet(fn, *a, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


env = E(interface=Interface())
assert env.allow_auto_written == []

# --- the table: every variable has a range; the devices set by hand before the table keep
# their ranges; the new families are there; today's observables all remain
assert len(E.variables) > 300 and all(lo < hi for lo, hi in E.variables.values())
for dev, (lo, hi) in HAND.items():
    assert E.variables[dev] == [lo, hi], (dev, E.variables[dev])
assert E.variables['L:RFQPAH'] == [145.0, 225.0]  # widened 2026-12-17 (user)
C7, V4 = 'L:C7PHAS,L:L7PADJ,tol3@1.0', 'L:V4SQ,L:V4QSET,tol3@0.1'  # read/set pairs
for dev in ('L:QPS412', 'L:QPS101', 'L:Q22', C7, V4, 'L:RFBPAN', 'B:Q3', 'B:MV1', 'mult:MUQ',
            'L:AARCI.READING', 'L:QPS112.READING', 'L:QPS413.READING'):
    assert dev in E.variables, dev
for dev in ('L:C7PHAS', 'L:L7PADJ', 'L:V4QSET'):  # only through their pairs
    assert dev not in E.variables, dev
for dev in (*OBSERVABLES_TODAY, 'L:C7PHAS', 'L:V4SQ', 'L:RFQPHS', 'L:RFQPN', 'L:RFBMON', 'L:D73BPV-SETPOINT', 'B:VPQ2-SETPOINT', 'W_SumLosses',
            'VTrajError_SumSqBPM_calc', 'MultOOB_MUQ'):
    assert dev in E.observables, dev
assert not set(E.variables) & set(E.observables)
for dev in ('L:RFQPAH', 'L:RFBPAN', C7, 'L:C1PHAS'):  # the reading too: the settle loop unwraps it
    assert env.periodic_devices.get(dev) == 360.0, dev
# Revert covers a pair's setting device and the tied L:RFBPAN
snap = devices_for(E.variables, 'ril_tuning')
assert 'L:L7PADJ' in snap and 'L:RFBPAN' in snap and 'L:C7PHAS' not in snap
# guarded: the autosteer trims named in the e-log (end of the Linac; 116 MeV, which skips D03)
assert set(MOD._GUARDED) == {f'L:D{n}TM{p}' for n in ('01', '02', '04', '72', '73', '74')
                             for p in 'HV'}, sorted(MOD._GUARDED)
# no off state (about 0) in a quad's range, and every phase range on its database branch
assert E.variables['L:Q23'][0] > 100 and E.variables['L:QPS121'][0] > 100, E.variables['L:Q23']
L0 = E.variables['L:C0PHAS,L:L0PADJ,tol3@0.5']
assert 200 < L0[0] < L0[1] < 450, L0

fb = env.interface._backend_override = NoisyFakeBackend()
env.interface._timeout = 5.0
object.__setattr__(env, 'settings_role', 'testing')  # a writing role, for the fake only

# --- set_variables: an auto-written setting is refused unless allow_auto_written names it,
# and nothing of that request is written
try:
    quiet(env.set_variables, {'L:D73TMV': -2.0, 'L:QPS412': 101.0})
    raise AssertionError('auto-written settings were not refused')
except RuntimeError as error:
    assert 'L:D73TMV' in str(error) and 'L:QPS412' not in str(error), error
assert not fb.writes, fb.writes
quiet(env.set_variables, {'L:QPS412': 101.0})
assert fb.get_written_value('L:QPS412.SETTING') == 101.0
object.__setattr__(env, 'allow_auto_written', ['L:D73TMV'])  # the hardware owner's sign-off
quiet(env.set_variables, {'L:D73TMV': -2.0})
assert fb.get_written_value('L:D73TMV.SETTING') == -2.0

# --- tied: L:RFBPAN is written with L:RFBPAH, whichever is selected; both at once is refused
quiet(env.set_variables, {'L:RFBPAH': 161.0})
assert fb.get_written_value('L:RFBPAN.SETTING') == 161.0 == fb.get_written_value('L:RFBPAH.SETTING')
quiet(env.set_variables, {'L:RFBPAN': 162.0})
assert fb.get_written_value('L:RFBPAH.SETTING') == 162.0
n_writes = len(fb.writes)
try:
    quiet(env.set_variables, {'L:RFBPAH': 161.0, 'L:RFBPAN': 161.0})
    raise AssertionError('both tied settings were accepted')
except RuntimeError as error:
    assert 'L:RFBPAN' in str(error), error
assert len(fb.writes) == n_writes, fb.writes

# --- a pair writes its setting and settles on its reading (0.1% noise on 163: within 1.0)
fb.set_reading('L:C7PHAS', 163.0)
quiet(env.set_variables, {C7: 85.0})
assert fb.get_written_value('L:L7PADJ.SETTING') == 85.0
assert not any('C7PHAS' in w[0] for w in fb.writes), fb.writes
# --- L:D7TOR held near a target (Tank 4 quad template): its -SETPOINT is the squared error
object.__setattr__(env, 'setpoints', {'defaults': None, 'L:D7TOR': 20.5})
object.__setattr__(env, 'sample_events', {'default': '@I'})
fb.set_reading('L:D7TOR', 20.8)
got = quiet(env.get_observables, ['L:D7TOR-SETPOINT'])['L:D7TOR-SETPOINT']
assert 0.04 < got < 0.15, got  # (20.8 - 20.5)^2 = 0.09; 0.1% noise on 20.8: +-4 sigma
# --- the 400 MeV autosteer: the worst trim's |reading - nominal| / tolerance, and the worst
# position's |reading - target| / tolerance (setpoints hold the nominals and targets)
object.__setattr__(env, 'setpoints', {'defaults': None, 'L:D73TMV': 0.0, 'L:D74TMH': 1.62,
                                      'L:D74VPA': 2.87, 'L:Q2HPA': 0.383})
object.__setattr__(env, 'autosteer_trim_tol', {'L:D73TMV': 4.0, 'L:D74TMH': 2.0})
object.__setattr__(env, 'autosteer_position_tol', {'L:D74VPA': 0.5, 'L:Q2HPA': 0.5})
for dev, val in (('L:D73TMV', -3.6), ('L:D74TMH', 2.12), ('L:D74VPA', 2.97), ('L:Q2HPA', 0.183)):
    fb.set_reading(dev, val)
got = quiet(env.get_observables, ['AutosteerTrimLoad', 'AutosteerPositionError'])
assert set(got) == {'AutosteerTrimLoad', 'AutosteerPositionError'}, got  # the inputs stay internal
assert abs(got['AutosteerTrimLoad'] - 0.9) < 0.01, got       # D73TMV: 3.6 / 4 (D74TMH: 0.5 / 2)
assert abs(got['AutosteerPositionError'] - 0.4) < 0.01, got  # Q2HPA: 0.2 / 0.5 (D74VPA: 0.1 / 0.5)
# --- settle_seconds: a wait after each write (the autosteer answers about once a minute)
import time  # noqa: E402
object.__setattr__(env, 'settle_seconds', 0.3)
t0 = time.monotonic()
quiet(env.set_variables, {'L:QPS412': 102.0})
assert time.monotonic() - t0 >= 0.3
object.__setattr__(env, 'settle_seconds', 0.0)
# --- W_SumLosses: sum of (weight * (1 + reading - zero))^2; no zeros given: nothing subtracted
object.__setattr__(env, 'w_sumsq', {'L:D12LM': 1.0, 'L:D13LM': 2.0})
fb.set_reading('L:D12LM', 0.5)
fb.set_reading('L:D13LM', 0.25)
assert env.w_sumsq_zero == {}
w_sum = quiet(env.get_observables, ['W_SumLosses'])['W_SumLosses']
assert abs(w_sum - (1.5 ** 2 + 2.5 ** 2)) < 0.05, w_sum
object.__setattr__(env, 'w_sumsq_zero', {'L:D13LM': 0.25})
w_sum = quiet(env.get_observables, ['W_SumLosses'])['W_SumLosses']
assert abs(w_sum - (1.5 ** 2 + 2.0 ** 2)) < 0.05, w_sum
print(f'{NAME} TEST PASSED')
