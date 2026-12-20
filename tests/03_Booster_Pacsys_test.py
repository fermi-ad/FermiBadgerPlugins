"""Offline check of 03_Booster_Pacsys, on pacsys's FakeBackend with 0.1%
noise on its readings (tests/noisy_fake.py; settings stay exact): nothing reaches ACNET.
When you change or delete a feature in the environment, change or delete its lines here;
a failure names the line.

Run from the repo root:
    pixi run python tests/03_Booster_Pacsys_test.py
"""
import contextlib
import importlib
import io
import sys

sys.path.insert(0, 'plugins')
from noisy_fake import NoisyFakeBackend  # noqa: E402  readings carry 0.1% noise
from interfaces.BasicPacsysInterface import Interface  # noqa: E402

NAME = '03_Booster_Pacsys'
MOD = importlib.import_module(f'environments.{NAME}')
E = MOD.Environment


def quiet(fn, *a, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


env = E(interface=Interface())
assert env.settings_role == 'nosettings'

# --- the device table (devices.csv): every variable has a range; the earlier injection
# draft's devices are all here; cavity phases only as read/set pairs (setpoint written,
# measured phase read); L:C7PHAS is periodic; B:VIMIN writes are off
C7 = 'L:C7PHAS,L:L7PADJ,tol3@1.0'
assert len(E.variables) >= 400 and all(lo < hi for lo, hi in E.variables.values())
for dev in (C7, 'L:CDPHAS,L:LDPADJ,tol3@1.5', 'B:VIMIN', 'B:VIMAX', 'B:MH1', 'B:MH2', 'B:MV1', 'B:MV2'):
    assert dev in E.variables, dev
for dev in ('L:C7PHAS', 'L:L7PADJ', 'L:CDPHAS', 'L:LDPADJ'):  # only through their pairs
    assert dev not in E.variables, dev
assert E.variables[C7] == [55.3169, 91.7778]  # L:L7PADJ's row
for dev in ('L:C7PHAS', 'L:CDPHAS', 'B:BOOEFF', 'G:LINEFF', 'WorstLossNorm', *MOD._WORST_LOSS_DEVICES):
    assert dev in E.observables, dev
assert not set(E.variables) & set(E.observables)
assert env.periodic_devices.get('L:C7PHAS') == 360.0
assert env.allow_auto_written == []
assert {'B:VIMIN', C7} <= MOD._AUTO_WRITTEN and 'B:MH1' not in MOD._AUTO_WRITTEN
fb = env.interface._backend_override = NoisyFakeBackend()
env.interface._timeout = 5.0
object.__setattr__(env, 'settings_role', 'testing')  # a writing role, for the fake only

# --- get_variables: plain settings, and a pair's setting (not its reading, 78 deg away)
settings = {C7: 84.3, 'B:VIMIN': 103.0, 'B:VIMAX': 967.0,
            'B:MH1': 351.0, 'B:MH2': 695.0, 'B:MV1': 375.0, 'B:MV2': 365.0}
for dev, val in settings.items():
    fb.set_reading(f'{dev.split(",")[1] if "," in dev else dev}.SETTING', val)
fb.set_reading('L:C7PHAS', 162.5)
got = quiet(env.get_variables, list(settings))
assert got == settings, got  # settings: exact

# --- set_variables: a setting another loop also writes (B:VIMIN; L:L7PADJ by its table
# flag) is refused unless allow_auto_written names it, and nothing of that request is written
try:
    quiet(env.set_variables, {'B:VIMIN': 104.0, C7: 85.0, 'B:MH1': 352.0})
    raise AssertionError('auto-written settings were not refused')
except RuntimeError as error:
    assert 'B:VIMIN' in str(error) and C7 in str(error), error
assert not fb.writes, fb.writes
quiet(env.set_variables, {'B:MH1': 352.0})
w = fb.get_written_value
assert w('B:MH1.SETTING') == 352.0
object.__setattr__(env, 'allow_auto_written', ['B:VIMIN', C7])  # the hardware owner's sign-off
quiet(env.set_variables, {'B:VIMIN': 104.0, C7: 85.0})  # the pair settles on L:C7PHAS
assert w('B:VIMIN.SETTING') == 104.0
assert w('L:L7PADJ.SETTING') == 85.0 and not any('C7PHAS' in x[0] for x in fb.writes), fb.writes

# --- get_observables: readings plus the computed WorstLossNorm (max over the
# calibrated devices of (reading - baseline) / scale); only requested names return.
# WorstLossNorm pulls every device in _WORST_LOSS_DEVICES, so all 49 need a reading.
for dev in MOD._WORST_LOSS_DEVICES:
    baseline, _ = MOD._WORST_LOSS_BASELINE_SCALE.get(dev, (0.01, 0.0))
    fb.set_reading(dev, baseline)  # at its own baseline: contributes ~0 to the max
fb.set_reading('B:BOOEFF', 93.0)
fb.set_reading('G:LINEFF', 0.9)
fb.set_reading('B:BLMS12', 0.509)  # baseline 0.009, scale 0.001 -> norm = 500: the spike
fb.set_reading('B:BLML05', 0.02)  # uncalibrated (n < 20): read, but excluded from the max

names = ['B:BOOEFF', 'G:LINEFF', 'B:BLMS01', 'B:BLMS12', 'B:BLML05', 'WorstLossNorm']
asked = list(names)
out = quiet(env.get_observables, asked)
assert asked == names and sorted(out) == sorted(names), out  # list untouched; nothing extra
assert abs(out['B:BOOEFF'] - 93.0) < 93.0 * 0.01, out
assert abs(out['WorstLossNorm'] - 500.0) < 5.0, out  # B:BLMS12's spike dominates the max
# worst_loss_scale, when given, replaces the built-in table: only its monitors count
object.__setattr__(env, 'worst_loss_scale', {'B:BLMS01': [0.005, 0.001]})  # reads 0.015 -> 10
out = quiet(env.get_observables, ['WorstLossNorm'])
assert list(out) == ['WorstLossNorm'] and abs(out['WorstLossNorm'] - 10.0) < 0.2, out
print(f'{NAME} TEST PASSED')
