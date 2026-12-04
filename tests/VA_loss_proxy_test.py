"""Offline check of the simulation environment's loss stand-in (added 2026-11-30), on the
Delivery Ring lattice in the repo: the columns 'loss', 'lossx', 'lossy' (Gaussian beam
fraction outside an element's half-aperture at the closed orbit) and the statistics
'total' and 'sumsq'.

- without 'apertures', a loss channel says what it needs;
- at one element, the value equals the Gaussian tail computed by hand from its twiss;
- an orbit offset toward the aperture raises the loss there; elements without an
  aperture read 0;
- 'total' and 'sumsq' are the sum and the sum of squares of the per-element values;
- 'mismatch_x(<element>)' is 0 against its own optics and B - 1 by hand against others.

Run from the repo root:
    pixi run python tests/VA_loss_proxy_test.py
"""
import contextlib
import importlib
import io
import os
import sys

import numpy as np
from scipy.special import ndtr

sys.path.insert(0, "plugins")
from interfaces.VirtualAccelerator_MADXSuiteInterface import Interface  # noqa: E402

DR = "sim_configs/local/DeliveryRing/mu2e-dr-lattice-v2026.09.29.madx"
if not os.path.exists(DR):
    print("SKIPPED: the Delivery Ring lattice is not public; copy it from ad-lattices with `pixi run python scripts/copy_dr_lattice.py`")
    sys.exit(0)
E = importlib.import_module("environments.99_Sim_VirtualAccelerator_MADXSuite").Environment
EX, EY, DP, AX, AY = 2.5e-6, 2.5e-6, 1e-3, 0.010, 0.008
QUADS = "^q_dq"


def env(**kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return E(interface=Interface(), lattice_filename=DR,
                 sequence_name="full", **kw)


try:
    env().get_observables([f"total(loss@{QUADS})"])
    raise AssertionError("a loss channel without apertures was read")
except ValueError as error:
    assert "apertures" in str(error), error

e = env(apertures={QUADS: [AX, AY]}, emittance_norm_x=EX, emittance_norm_y=EY, dp_rms=DP)
tw = e._compute_twiss(False)
q = next(n for n in tw.name if n.startswith("q_dq"))
ref = e._line.particle_ref
bg = float(ref.p0c[0] / ref.mass0)


def by_hand(pos, beta, disp, emit, half):
    s = np.sqrt(emit / bg * beta + (disp * DP) ** 2)
    return ndtr(-(half - pos) / s) + ndtr(-(half + pos) / s)


fx = by_hand(tw["x", q], tw["betx", q], tw["dx", q], EX, AX)
fy = by_hand(tw["y", q], tw["bety", q], tw["dy", q], EY, AY)
got = e.get_observables([f"{q}.lossx", f"{q}.lossy", f"{q}.loss"])
assert np.isclose(got[f"{q}.lossx"], fx, rtol=1e-9, atol=0), (got, fx)
assert np.isclose(got[f"{q}.lossy"], fy, rtol=1e-9, atol=0), (got, fy)
assert np.isclose(got[f"{q}.loss"], 1 - (1 - fx) * (1 - fy), rtol=1e-9, atol=0), got

stats = e.get_observables([f"total(loss@{QUADS})", f"sumsq(loss@{QUADS})", "total(loss@^p_dhp)"])
per = np.array([e.get_observables([f"{n}.loss"])[f"{n}.loss"] for n in tw.name if n.startswith("q_dq")])
assert np.isclose(stats[f"total(loss@{QUADS})"], per.sum()), (stats, per.sum())
assert np.isclose(stats[f"sumsq(loss@{QUADS})"], np.square(per).sum()), stats
assert stats["total(loss@^p_dhp)"] == 0.0, stats  # BPMs have no aperture here

before = e.get_observables([f"total(lossx@{QUADS})"])[f"total(lossx@{QUADS})"]
off = env(apertures={QUADS: [AX, AY]}, emittance_norm_x=EX, emittance_norm_y=EY, dp_rms=DP,
          machine_errors={"q_dq303.shift_x": 0.002})
after = off.get_observables([f"total(lossx@{QUADS})"])[f"total(lossx@{QUADS})"]
assert after > 10 * before, (before, after)
print(f"{q}: loss {got[f'{q}.loss']:.3e} (by hand {1 - (1 - fx) * (1 - fy):.3e}); "
      f"horizontal total {before:.2e} -> {after:.2e} with a 2 mm quad offset")

# mismatch: against the element's own optics 0; against beta doubled, B - 1 by hand
b, a = float(tw["betx", q]), float(tw["alfx", q])
same = env(setpoints={f"{q}.betx": b, f"{q}.alfx": a})
assert abs(same.get_observables([f"mismatch_x({q})"])[f"mismatch_x({q})"]) < 1e-9
other = env(setpoints={f"{q}.betx": 2 * b, f"{q}.alfx": a + 0.5})
b0, a0 = 2 * b, a + 0.5
expect = 0.5 * (b * (1 + a0 ** 2) / b0 - 2 * a * a0 + (1 + a ** 2) / b * b0) - 1
assert np.isclose(other.get_observables([f"mismatch_x({q})"])[f"mismatch_x({q})"], expect), expect
print("VA LOSS PROXY TEST PASSED")
