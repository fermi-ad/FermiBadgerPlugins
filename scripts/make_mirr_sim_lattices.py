"""Build local simulation lattices for Main Injector / Recycler tuning tasks from a checkout
of fermi-ad/ad-lattices (internal). The lattices are not public, so the output goes to
sim_configs/local/ (gitignored); only this script and the templates are in the repo.

Recycler trajectory (sim_configs/local/Recycler/rr_trajectory.madx): the Recycler MAD-X
model (sections/recycler/models/madx), flattened to one file at full precision (the
simulation environment rewrites '=' to ':=' in that one file only, so CALLed files would
stay frozen), plus closed 3-bump knobs. New term, 3-bump: three consecutive correctors of
one plane kicked so the orbit moves only between the first and the last. Knob bump_<c>
(mm): the bump's displacement at its middle corrector c. Kicks solved from the model's
own orbit response: the three kicks that give 1 mm at c and zero position and angle just
after the last corrector (the thin-kick formula from betas and phases leaked 0.5 % outside
the bump here: the correctors have length). Bumps are centered on every
other corrector of each plane (an untested choice that gives about 106 knobs; centering on
every corrector would give twice as many, overlapping). Only orbit correctors with an ACNET
name in the atlas's device map (R:Hnnn, R:Vnnn, R:VCnnn) are used, not the kickers MAD-X
also types hkicker (K104B, ...). Each bump's closure is checked: a 1 mm bump must leave
the orbit outside it below CLOSURE_TOL.

Also writes the template tuning_templates/simulation/RR_Trajectory_sim_VirtualAccelerator_MADXSuite.yaml:
the bumps as variables, hidden machine errors (random transverse quad offsets, seeded,
--errors-rms-mm: 0.5 mm gives 2.1 mm (x) and 1.3 mm (y) rms orbit, peaks 5.3 mm), and the
loss stand-in of the simulation environment (Gaussian beam fraction outside a nominal
aperture at every gradient magnet and quad; APERTURE and the beam's EMITTANCE and DP are
untested choices, the aperture not from the machine) as objective and observables, with
sector sums standing in for the total loss monitors (TLMs).

Recycler tunes and chromaticities along the $E3 cycle: writes the template
tuning_templates/simulation/RR_TunesChroma_sim_TuneChromaProgram.yaml for the environment
99_Sim_TuneChromaProgram, with the model's second-order chromaticity (from tunes at
dp = +-DP2: (Q+ - 2 Q0 + Q-) / DP2^2) and amplitude detuning (xtrack, with nafflib). The
reference tunes and starting programs are the environment's own, from the logbook's R2
screenshots (the model's tunes are 0.02-0.04 off). Only those two numbers come from the
lattice; the losses are that environment's stand-in.

MI-8 line matching into the Recycler (sim_configs/local/MI8/mi8_matching.madx, the
ad-lattices MI-8 line MAD-X model flattened; template
tuning_templates/simulation/MI8_RRMatching_sim_VirtualAccelerator_MADXSuite.yaml): the beam
enters with the optics transported from measured Booster values (the alternative start
recorded in the model's driver, 2022) instead of the design start; the six last
electromagnetic quads (k1_q47 ... k1_q52) re-match it. Target: the line's own design
optics at its end, MI101 (computed from the design start), which by design feed the
Recycler. Not the Recycler's optics at its injection Lambertson LAM102 directly: the line
model ends about 13 m upstream, and that gap (a half-quad and the shared enclosure) is not
modeled; the Recycler's optics carried back 13 m as a drift do not agree with the
line's design end (the alphas differ).

Run from the repo root:
    pixi run python scripts/make_mirr_sim_lattices.py [--ad-lattices ~/Development/ad-lattices]
        [--errors-seed 1] [--errors-rms-mm 0.5]
"""
import argparse
import csv
import os
import re

import numpy as np
from cpymad.madx import Madx

OUT = "sim_configs/local/Recycler/rr_trajectory.madx"
TEMPLATE = "tuning_templates/simulation/RR_Trajectory_sim_VirtualAccelerator_MADXSuite.yaml"
MAGNETS = r"^(g|h?s?qt?)\d"  # gradient magnets (arcs) and quads: where the loss stand-in counts
APERTURE = [0.047, 0.021]  # m, half-apertures: nominal, NOT from the machine (untested)
EMITTANCE = [2.5e-6, 2.5e-6]  # m, rms normalized (about 15 pi mm mrad at 95 %; untested)
DP = 1e-3  # rms momentum spread (untested)
TUNES_TEMPLATE = "tuning_templates/simulation/RR_TunesChroma_sim_TuneChromaProgram.yaml"
DP2 = 1e-3  # momentum offset for the second-order chromaticity
MI8_OUT = "sim_configs/local/MI8/mi8_matching.madx"
MI8_TEMPLATE = "tuning_templates/simulation/MI8_RRMatching_sim_VirtualAccelerator_MADXSuite.yaml"
MI8_END = "mi101"
MI8_KNOBS = ["k1_q47", "k1_q48", "k1_q49", "k1_q50", "k1_q51", "k1_q52"]
# the model's design start, and the start transported from measured Booster values (2022)
MI8_DESIGN = dict(betx=5.5524092898, bety=21.0591733175, alfx=0.3283174740, alfy=-0.0566326286,
                  dx=-1.6541329445, dy=0.0368862718)
MI8_MEASURED = dict(betx=5.779581, bety=23.426532, alfx=0.308652, alfy=0.176764, dx=-1.786105,
                    dpx=-0.037404, dy=0.289708, dpy=-0.006317)
SEQUENCE = "ring605_fodo"
CLOSURE_TOL = 1e-5  # m, orbit outside a 1 mm bump: 1 %; the sextupoles leave about 0.1 %


def load(ad_lattices):
    src = os.path.join(ad_lattices, "sections/recycler/models/madx/lattice")
    mad = Madx(stdout=False)
    mad.chdir(src)
    mad.call("recycler.madx")
    mad.use(sequence=SEQUENCE)
    devices = {}
    with open(os.path.join(ad_lattices, "sections/recycler/shared/device_map.csv")) as f:
        for r in csv.DictReader(f):
            if r["device"]:
                devices[r["element"].lower()] = r["device"]
    return mad, devices


def orbit(mad, kicks):
    """The closed orbit (x, px, y, py by element) with these corrector kicks."""
    for c, k in kicks.items():
        mad.elements[c].kick = k
    t = mad.twiss(sequence=SEQUENCE).dframe()
    for c in kicks:
        mad.elements[c].kick = 0.0
    return t


def bumps(mad, names, correctors, plane):
    """{knob: [(corrector, kick per mm), x3]} for bumps centered on every other corrector."""
    out, n, unit = {}, len(correctors), 1e-5
    for i in range(0, n, 2):
        trio = [correctors[i - 1], correctors[i], correctors[(i + 1) % n]]
        after = names[(names.index(trio[2]) + 1) % len(names)]
        # rows: position at the middle corrector, then position and angle after the last
        R = np.array([[t[plane][trio[1]], t[plane][after], t[f"p{plane}"][after]]
                      for t in (orbit(mad, {c: unit}) for c in trio)]).T / unit
        kicks = np.linalg.solve(R, [1e-3, 0.0, 0.0])
        out[f"bump_{trio[1]}"] = list(zip(trio, kicks))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ad-lattices", default=os.path.expanduser("~/Development/ad-lattices"))
    ap.add_argument("--errors-seed", type=int, default=1)
    ap.add_argument("--errors-rms-mm", type=float, default=0.5)
    a = ap.parse_args()
    mad, devices = load(a.ad_lattices)
    tw = mad.twiss(sequence=SEQUENCE).dframe()
    names = list(tw.index)
    knobs = {}
    for plane, kind in (("x", "hkicker"), ("y", "vkicker")):
        corr = [e for e in tw.index[tw.keyword == kind]  # orbit correctors, not the kickers
                if re.match(r"R:(H|V|VC)\d{3}$", devices.get(e.split(":")[0], ""))]
        knobs |= bumps(mad, names, corr, plane)

    # closure check, on the original lattice: each 1 mm bump alone
    worst = 0.0
    for knob, terms in knobs.items():
        t = orbit(mad, dict(terms))
        plane = "x" if knob.startswith("bump_h") else "y"
        idx = list(t.index)
        first, last = idx.index(terms[0][0]), idx.index(terms[2][0])
        inside = np.zeros(len(idx), bool)
        if first < last:
            inside[first:last + 1] = True
        else:  # wraps past the ring's start
            inside[first:] = True
            inside[:last + 1] = True
        leak = float(np.max(np.abs(t[plane].to_numpy()[~inside])))
        peak = float(t[plane][terms[1][0]])
        assert leak < CLOSURE_TOL and abs(peak - 1e-3) < 1e-5, (knob, leak, peak)
        worst = max(worst, leak)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    mad.input('set, format="25.17g";')
    mad.command.save(sequence=SEQUENCE, file=os.path.abspath(OUT), beam=True)
    lines = ["", "! 3-bump knobs (scripts/make_mirr_sim_lattices.py): bump_<c> mm at corrector c"]
    lines += [f"{k} = 0;" for k in knobs]
    terms = {}
    for knob, ts in knobs.items():
        for c, k in ts:
            terms.setdefault(c, []).append(f"({float(k):.17g})*{knob}")
    lines += [f"{c}, kick := {' + '.join(t)};" for c, t in terms.items()]  # "c->kick :=" stays 0 in MAD-X
    with open(OUT, "a") as f:
        f.write("\n".join(lines) + "\n")
    nh = sum(k.startswith("bump_h") for k in knobs)
    print(f"wrote {OUT}: {nh} horizontal and {len(knobs) - nh} vertical 3-bump knobs, "
          f"closure checked: worst leak {worst * 1e6:.2f} um outside a 1 mm bump")

    write_tunes_template(mad)
    write_matching(a.ad_lattices)
    rng = np.random.default_rng(a.errors_seed)
    quads = [e for e in tw.index[tw.keyword == "quadrupole"] if "[" not in e]  # not repeats
    errors = {f"{q}.shift_{ax}": float(f"{rng.normal(0, a.errors_rms_mm * 1e-3):.3e}")
              for q in quads for ax in ("x", "y")}
    write_template(sorted(knobs, key=lambda k: names.index(k.removeprefix("bump_"))), errors,
                   a.errors_rms_mm, a.errors_seed)
    print(f"wrote {TEMPLATE}: {len(knobs)} variables, {len(errors)} hidden quad offsets")


def inward(a, b):
    """[lo, hi] shrunk by a millionth of the span, so the template's range lies within the
    environment's own (computed from a value that can differ in its last bits)."""
    lo, hi = sorted([a, b])
    m = 1e-6 * (hi - lo)
    return [float(f"{lo + m:.10g}"), float(f"{hi - m:.10g}")]


def write_matching(ad_lattices):
    import yaml
    mad = Madx(stdout=False)
    mad.chdir(os.path.join(ad_lattices, "sections/mi8-line/models/madx/lattice"))
    mad.call("mi8.madx")
    mad.use(sequence="mi8")
    design = mad.twiss(sequence="mi8", **MI8_DESIGN).dframe().loc[MI8_END]
    real = mad.twiss(sequence="mi8", **MI8_MEASURED).dframe().loc[MI8_END]
    os.makedirs(os.path.dirname(MI8_OUT), exist_ok=True)
    mad.input('set, format="25.17g";')
    mad.command.save(sequence="mi8", file=os.path.abspath(MI8_OUT), beam=True)
    cols = ("betx", "alfx", "bety", "alfy", "dx", "dpx")
    target = {f"{MI8_END}.{c}": round(float(design[c]), 6) for c in cols}

    def bmag(b, a, b0, a0):
        return 0.5 * (b * (1 + a0 ** 2) / b0 - 2 * a * a0 + (1 + a ** 2) / b * b0)
    bx = bmag(real.betx, real.alfx, design.betx, design.alfx)
    by = bmag(real.bety, real.alfy, design.bety, design.alfy)
    objective = (f"sum(mismatch_x({MI8_END}),mismatch_y({MI8_END}),"
                 f"{MI8_END}.dx-SETPOINT,{MI8_END}.dpx-SETPOINT)")
    observables = [f"mismatch_x({MI8_END})", f"mismatch_y({MI8_END})",
                   *[f"{MI8_END}.{c}" for c in cols]]
    t = {
        "badger_version": "1.6.0",
        "name": "MI8_RRMatching_sim",
        "description": (
            "Goal: match the MI-8 line into the Recycler.\n"
            f"Objective: {objective}\n"
            f"  MINIMIZE: the betatron mismatch B - 1 in each plane at the line's end ({MI8_END}) vs. its\n"
            "  design optics, plus the squared errors of the dispersion and its slope there.\n"
            "Variables: the six last electromagnetic quads, k1_q47 ... k1_q52 (+-10 %).\n"
            "Constraints: optics_stable > 0.5.\n"
            f"Observables: mismatch_x({MI8_END}), mismatch_y({MI8_END}), and the optics at {MI8_END} (betx, alfx,\n"
            "  bety, alfy, dx, dpx).\n"
            "Machine errors (hidden): the beam enters with optics transported from measured Booster\n"
            "  values (the alternative start in the model's driver, 2022), not the design start: B - 1\n"
            f"  {bx - 1:.3f} (x), {by - 1:.3f} (y) at the end before matching.\n"
            "Target: the line's own design optics at its end, which by design feed the Recycler; the\n"
            "  13 m from there to the injection Lambertson LAM102 are not in the model.\n"
            "Notes: expected improvement, no TuRBO controller.\n"
            "  Needs the local lattice: pixi run python scripts/make_mirr_sim_lattices.py (from an\n"
            "  ad-lattices checkout; not public).\n"),
        "relative_to_current": False,
        "critical_constraint_names": [], "formulas": {}, "constraint_formulas": {},
        "observable_formulas": {}, "vrange_hard_limit": {}, "vrange_limit_options": {},
        "additional_variables": list(MI8_KNOBS),
        "generator": {"name": "expected_improvement", "max_travel_distances": None,
                      "numerical_optimizer": {"name": "LBFGS", "n_restarts": 5, "max_iter": 1000,
                                              "max_time": 2.0},
                      "turbo_controller": None},
        "initial_point_actions": [{"type": "add_curr"},
                                  {"type": "add_rand", "config": {"n_points": 3, "fraction": 0.1, "method": 0}}],
        "environment": {"name": "99_Sim_VirtualAccelerator_MADXSuite", "params": {
            "lattice_filename": MI8_OUT, "sequence_name": "mi8", "rel_range": 0.1,
            "zero_half_range": 0.1, "debug": False,
            "twiss_init": dict(MI8_MEASURED), "setpoints": target,
            "extra_observables": [objective, *observables]}},
        "vocs": {
            "variables": {k: inward(mad.globals[k] * 0.9, mad.globals[k] * 1.1) for k in MI8_KNOBS},
            "objectives": {objective: "MINIMIZE"},
            "constraints": {"optics_stable": ["GREATER_THAN", 0.5]},
            "observables": observables, "constants": {}},
    }
    with open(MI8_TEMPLATE, "w") as f:
        yaml.safe_dump(t, f, sort_keys=False, width=100)
    print(f"wrote {MI8_OUT} and {MI8_TEMPLATE}: before matching B - 1 = {bx - 1:.3f} (x), "
          f"{by - 1:.3f} (y); end dx {real.dx:.3f} vs design {design.dx:.3f} m")


def third_order_widths(line):
    """Relative third-order stop-band widths (mean 1) from the first-order driving terms of
    the lattice's sextupole components: |h3000|, |h1020| (normal), |h2010|, |h0030| (skew)."""
    import xtrack as xt  # noqa: F401
    tw = line.twiss(method="4d")
    idx = {n: i for i, n in enumerate(tw.name)}
    b2, a2, rows = [], [], []
    for n in line.element_names:
        e = line.element_dict[n]
        if type(e).__name__ == "Sextupole":
            b, a = e.k2 * e.length, getattr(e, "k2s", 0.0) * e.length
        elif hasattr(e, "knl") and len(e.knl) > 2:
            b, a = e.knl[2], e.ksl[2]
        else:
            continue
        if b or a:
            b2.append(b); a2.append(a); rows.append(idx[n])
    b2, a2, rows = np.array(b2), np.array(a2), np.array(rows, int)
    bx, by = tw.betx[rows], tw.bety[rows]
    px, py = 2 * np.pi * tw.mux[rows], 2 * np.pi * tw.muy[rows]
    h = {"width_3qx": abs(np.sum(b2 * bx ** 1.5 * np.exp(3j * px))) / 48,
         "width_qx2qy": abs(np.sum(b2 * bx ** 0.5 * by * np.exp(1j * (px + 2 * py)))) / 16,
         "width_2qxqy": abs(np.sum(a2 * bx * by ** 0.5 * np.exp(1j * (2 * px + py)))) / 16,
         "width_3qy": abs(np.sum(a2 * by ** 1.5 * np.exp(3j * py))) / 48}
    mean = np.mean(list(h.values()))
    return {k: round(float(v / mean), 3) for k, v in h.items()}


def write_tunes_template(mad):
    import yaml
    q = {}
    for dp in (-DP2, 0.0, DP2):
        mad.input(f"twiss, sequence={SEQUENCE}, deltap={dp!s};")  # cpymad takes no float deltap
        q[dp] = (mad.table.summ.q1[0], mad.table.summ.q2[0])
    ddq = [(q[DP2][i] - 2 * q[0.0][i] + q[-DP2][i]) / DP2 ** 2 for i in (0, 1)]
    import xtrack as xt  # amplitude detuning (needs nafflib)
    line = xt.Line.from_madx_sequence(mad.sequence[SEQUENCE], deferred_expressions=True)
    b = mad.sequence[SEQUENCE].beam
    line.particle_ref = xt.Particles(mass0=b.mass * 1e9, q0=1, p0c=b.pc * 1e9)
    line.build_tracker()
    det = line.get_amplitude_detuning_coefficients(nemitt_x=EMITTANCE[0], nemitt_y=EMITTANCE[1],
                                                   num_turns=256)
    widths = third_order_widths(line)
    import importlib
    import sys
    sys.path.insert(0, "plugins")
    E = importlib.import_module("environments.99_Sim_TuneChromaProgram").Environment
    names = list(E.variables)
    t = {
        "badger_version": "1.6.0",
        "name": "RR_TunesChroma_sim",
        "description": (
            "Goal: lower Recycler losses along the $E3 cycle (RR: reset for NuMI) by shaping its tune\n"
            "  and chromaticity programs.\n"
            "Objective: loss_total MINIMIZE, summed over the 15 breakpoints of the R2 page's $E3 tables\n"
            "  (0.01-0.84 s), each an 8 GeV ring (no ramp physics): resonance losses (the tune spread\n"
            "  from chromaticity, momentum spread, and space charge overlapping low-order resonance\n"
            "  lines) and instability losses (chromaticity above an intensity-dependent threshold). A\n"
            "  stand-in, not tracking; every number in the hidden machine is invented.\n"
            "Variables: 60: at each of the 15 breakpoints, the tune offsets dqx_nn, dqy_nn from the $E3\n"
            "  flat file (25.42, 24.425; -0.05 to 0.05) and the chromaticities chx_nn, chy_nn (-15 to\n"
            "  0). The run starts from the $E3 programs in use (tunes 2026-11-04, chromaticity\n"
            "  2026-11-03, read from the e-log's R2 screenshots).\n"
            "Constraints: none.\n"
            "Observables: the loss terms (loss_resonance, loss_instability, loss_chromaticity) and the\n"
            "  loss at each breakpoint, loss_01 ... loss_15 (loss vs. time).\n"
            "Model: from the Recycler MAD-X lattice (ad-lattices), second-order chromaticity "
            f"{ddq[0]:.1f},\n  {ddq[1]:.2f}, and amplitude detuning. Calibrated so that the optimum lies where operators run\n"
            "  $E3: a direct search reaches 0.038 from 0.112 for the programs in use, with chromaticity\n"
            "  horizontal -4.6 / -5.6 / -6.0 and vertical -5.9 / -8.4 / -9.8 early / mid / late\n"
            "  (operators: -5 then -5.5 to -6.3; -6.5 then -7.5 to -10). A fit of invented numbers to\n"
            "  one observed choice.\n"
            "Notes: expected improvement with the optimize TuRBO controller.\n"),
        "relative_to_current": False,
        "critical_constraint_names": [], "formulas": {}, "constraint_formulas": {},
        "observable_formulas": {}, "vrange_hard_limit": {}, "vrange_limit_options": {},
        "additional_variables": [],
        "generator": {"name": "expected_improvement", "max_travel_distances": None,
                      "numerical_optimizer": {"name": "LBFGS", "n_restarts": 5, "max_iter": 1000,
                                              "max_time": 2.0},
                      "turbo_controller": {"name": "OptimizeTurboController"}},
        "initial_point_actions": [{"type": "add_curr"},
                                  {"type": "add_rand", "config": {"n_points": 3, "fraction": 0.1, "method": 0}}],
        "environment": {"name": "99_Sim_TuneChromaProgram", "params": {
            "ddqx": round(float(ddq[0]), 3), "ddqy": round(float(ddq[1]), 3),
            **{k: round(float(det[k]), 2) for k in ("det_xx", "det_xy", "det_yx", "det_yy")},
            **widths}},
        "vocs": {
            "variables": {n: list(E.variables[n]) for n in names},
            "objectives": {"loss_total": "MINIMIZE"},
            "constraints": {},
            "observables": [o for o in E.observables if o != "loss_total"], "constants": {}},
    }
    with open(TUNES_TEMPLATE, "w") as f:
        yaml.safe_dump(t, f, sort_keys=False, width=100)
    print(f"wrote {TUNES_TEMPLATE}: Q {q[0.0][0]:.4f}, {q[0.0][1]:.4f}; second-order chromaticity "
          f"{ddq[0]:.1f}, {ddq[1]:.2f}")


def write_template(knobs, errors, rms_mm, seed):
    import yaml
    total = f"total(loss@{MAGNETS})"
    tlms = [f"total(loss@^(g|h?s?qt?){d}\\d\\d)" for d in "123456"]
    observables = [f"sumsq(loss@{MAGNETS})", f"max(loss@{MAGNETS})", *tlms,
                   "rms(x@^hp)", "rms(y@^vp)"]
    t = {
        "badger_version": "1.6.0",
        "name": "RR_Trajectory_sim",
        "description": (
            "Goal: lower Recycler losses by steering the trajectory with closed 3-bumps.\n"
            f"Objective: {total} MINIMIZE: the summed loss stand-in over the gradient\n"
            "  magnets and quads: the Gaussian beam fraction outside a nominal aperture "
            f"({APERTURE[0] * 1e3:g} x {APERTURE[1] * 1e3:g} mm\n"
            "  half), an optics proxy, not tracking, and not the machine's apertures.\n"
            f"Variables: {len(knobs)} closed 3-bumps bump_<c> (mm at corrector c), centered on every other\n"
            "  corrector of each plane, -5 to 5 mm.\n"
            "Constraints: optics_stable > 0.5.\n"
            "Observables: sum of squares and maximum of the local losses; per-sector sums (1xx ... 6xx)\n"
            "  standing in for the TLMs; RMS orbit in each plane.\n"
            f"Machine errors (hidden): every quad offset at random, {rms_mm} mm RMS per plane (seed {seed}); about\n"
            "  2 mm RMS orbit and 27 times the error-free loss.\n"
            "Notes: expected improvement with the optimize TuRBO controller.\n"
            "  Needs the local lattice: pixi run python scripts/make_mirr_sim_lattices.py (from an\n"
            "  ad-lattices checkout; not public).\n"),
        "relative_to_current": False,
        "critical_constraint_names": [], "formulas": {}, "constraint_formulas": {},
        "observable_formulas": {}, "vrange_hard_limit": {}, "vrange_limit_options": {},
        "additional_variables": list(knobs),  # the GUI offers them only so (another lattice's)
        "generator": {"name": "expected_improvement", "max_travel_distances": None,
                      "numerical_optimizer": {"name": "LBFGS", "n_restarts": 5, "max_iter": 1000,
                                              "max_time": 2.0},
                      "turbo_controller": {"name": "OptimizeTurboController"}},
        "initial_point_actions": [{"type": "add_curr"},
                                  {"type": "add_rand", "config": {"n_points": 3, "fraction": 0.1, "method": 0}}],
        "environment": {"name": "99_Sim_VirtualAccelerator_MADXSuite", "params": {
            "lattice_filename": OUT, "sequence_name": SEQUENCE, "rel_range": 0.1,
            "zero_half_range": 5.0, "debug": False,
            "apertures": {MAGNETS: APERTURE}, "emittance_norm_x": EMITTANCE[0],
            "emittance_norm_y": EMITTANCE[1], "dp_rms": DP,
            "machine_errors": errors, "extra_observables": [total, *observables]}},
        "vocs": {
            "variables": {k: [-5.0, 5.0] for k in knobs},
            "objectives": {total: "MINIMIZE"},
            "constraints": {"optics_stable": ["GREATER_THAN", 0.5]},
            "observables": observables, "constants": {}},
    }
    with open(TEMPLATE, "w") as f:
        yaml.safe_dump(t, f, sort_keys=False, width=100)


if __name__ == "__main__":
    main()
