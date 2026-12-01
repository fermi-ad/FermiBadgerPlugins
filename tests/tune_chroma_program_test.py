"""Offline check of 99_Sim_TuneChromaProgram (a stand-in for tuning tune and chromaticity
programs along a cycle): the resonance set; the loss terms respond as built (a tune on a
resonance line loses most; clear of the lines, more chromatic spread loses more;
chromaticity below the threshold removes the instability loss); per-snapshot losses add up to the total; settings
round-trip; and the problem has a clear optimum far below the as-found loss.

Run from the repo root:
    pixi run python tests/tune_chroma_program_test.py
"""
import importlib
import sys

import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, "plugins")
M = importlib.import_module("environments.99_Sim_TuneChromaProgram")
E = M.Environment

assert sorted(M.LINES) == sorted([(0, 1, 1), (0, 2, 2), (0, 3, 3), (1, 0, 1), (1, 1, 2), (1, 2, 3),
                                  (2, 0, 2), (2, 1, 3), (3, 0, 3)]), M.LINES
assert len(E.variables) == 60 and len(E.observables) == 19  # 15 $E3 breakpoints

e = E()
names = [f"loss_{j:02d}" for j in range(1, 16)]
o = e.get_observables(["loss_total", "loss_resonance", "loss_instability", "loss_chromaticity", *names])
assert np.isclose(o["loss_total"], o["loss_resonance"] + o["loss_instability"] + o["loss_chromaticity"])
assert np.isclose(o["loss_total"], sum(o[n] for n in names))

# instability: chromaticity well below its threshold everywhere removes it
e.set_variables({f"ch{p}_{i:02d}": -15.0 for p in "xy" for i in range(1, 16)})
assert e.get_observables(["loss_instability"])["loss_instability"] < 1e-3 * o["loss_instability"]
# resonance: the vertical tune on the third-integer line loses far more than clear of it;
# clear of it, more chromatic spread reaches the lines and loses more (on the line, it
# moves particles off it)
def res(qy, ch):
    env = E(qy0=qy, dq_sc_max=0.0)
    env.set_variables({f"chy_{i:02d}": ch for i in range(1, 16)})
    return env.get_observables(["loss_resonance"])["loss_resonance"]


assert res(24.333, -7.5) > 10 * res(24.42, -7.5), (res(24.333, -7.5), res(24.42, -7.5))
assert res(24.42, -15.0) > 3 * res(24.42, -7.5)
assert res(24.333, -15.0) < res(24.333, -7.5)

# round trip
e.set_variables({"dqx_03": 0.01})
assert e.get_variables(["dqx_03", "chy_07"]) == {"dqx_03": 0.01, "chy_07": -15.0}

# a clear optimum: a direct search from the as-found program
e = E()
keys = list(E.variables)
bounds = [E.variables[k] for k in keys]
x0 = np.array([e.get_variables([k])[k] for k in keys])
f = lambda x: (e.set_variables(dict(zip(keys, x))), e.get_observables(["loss_total"])["loss_total"])[1]  # noqa: E731
start = f(x0)
best = minimize(f, x0, method="Powell", bounds=bounds, options={"maxfev": 6000}).fun
print(f"as found {start:.3f}, direct search {best:.4f}")
assert best < 0.5 * start, (start, best)
# calibrated so the optimum is where operators run $E3: horizontal about -5 early, -6 late
b = dict(zip(keys, minimize(f, x0, method="Powell", bounds=bounds, options={"maxfev": 12000}).x))
assert -5.5 < b["chx_01"] < -4.0 and -6.8 < b["chx_15"] < -5.3, (b["chx_01"], b["chx_15"])
assert -10.5 < b["chy_15"] < -9.0, b["chy_15"]
print("TUNE CHROMA PROGRAM TEST PASSED")
