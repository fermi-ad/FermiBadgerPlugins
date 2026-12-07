"""Least squares (scipy) toward the lattice author's Delivery Ring goals (2026-12-04), over
all 69 quad supplies (I_DQX, the extraction quad, out): tunes 9.650 / 9.735, harmonic-
sextupole phase advance 1050 deg (35 x 30), zero dispersion at the 41 straight-section BPMs,
and betx at the septum D_DESSA pushed toward 17 m, while the ring's beta and |Dx| maxima stay
within 10 % of the design and the kicker betas within 11 / 13.5 m.

Bounds: shunts 0..rating (HARDWARE, device database), the buses I_DQF/I_DQD/I_DQSS +-5 %,
I_DQ404 and the trims I_DQT* +-10 %. CAP weights the beta and |Dx| limits: 1 leaves them soft,
30 makes them nearly hard. make_dr_task_templates.py takes its LSQ_MOVE windows from two
fits (2026-12-07) run with the device-database maxima (e.g. 19.99939 A) instead of the
rounded ratings here. Rerun with this script (2026-12-07), betx at D_DESSA (design 9.51 m):
    CAP 30, 80 evaluations (344 s): 12.38 m (was 12.33), every other goal met but qx 9.6367
      (not converged); supplies within 1.4 A of the earlier fit.
    CAP 1, 60 evaluations (converged at 38, 179 s): 14.04 m (was 14.2), ring max betx 21.7 m,
      bety 17.5 m, kicker betx 11.8 m; a different solution from the earlier fit (I_DQS503
      24 A, not 3.7 A; I_DQT405 488 A, not 463 A), though the bounds moved by < 0.003 A.
The solution space is degenerate. The weights below are untested choices.

Run from the repo root (prints design and solution, writes {knob: {design, solution, lo, hi}}):
    pixi run python scripts/dr_lattice_lsq.py CAP MAX_EVALUATIONS OUT.json
"""
import json, re, sys, time
import numpy as np

LAT = 'sim_configs/local/DeliveryRing/mu2e-dr-lattice-v2026.09.29.madx'
# Shunt ratings (A) and supply limits: device database setting extrema (ACL
# `show D:Q<X>/db_extrema`, 2026-12-04); shunts only add current, so 0..rating;
# D:QT205 has none set (its supply is rated 2000 A).
SHUNT_RATINGS = {
    20: [101, 107, 108, 113, 115, 117, 119, 213, 215, 217, 219, 313, 315, 317, 319, 409, 413, 415,
         417, 419, 501, 509, 513, 607, 608, 609, 613, 615, 617, 619],
    30: [103, 104, 403, 503, 504, 604, 614],
    50: [102, 105, 106, 402, 406, 502, 505, 506, 602, 603, 605],
    80: [202, 203, 204, 206, 207, 208, 301, 302, 304, 305, 306, 307, 308]}
HARDWARE = {**{f'i_dqs{n}': [0.0, float(r)] for r, ns in SHUNT_RATINGS.items() for n in ns},
            'i_dqf': [0.0, 300.0], 'i_dqd': [0.0, 300.0], 'i_dqss': [0.0, 300.0],
            'i_dq404': [-1200.0, 1200.0], 'i_dqt205': [-2000.0, 2000.0],
            **{f'i_dqt{n}': [-600.0, 600.0] for n in (303, 405, 606)}}
STRAIGHTS = r'^p_d[hv]p[1-6]0[1-7]$'
TARGET_BX = 17.0


def main(cap, nfev, out):
    import xtrack as xt
    from cpymad.madx import Madx
    from scipy.optimize import least_squares
    sys.path.insert(0, 'plugins/environments/99_Sim_VirtualAccelerator_MADXSuite')
    import madx_deferred as md
    full, _ = md.to_deferred(open(LAT).read())
    mad = Madx(stdout=False); mad.input(full)
    seq = mad.sequence['full']
    line = xt.Line.from_madx_sequence(seq, deferred_expressions=True)
    line.particle_ref = xt.Particles(mass0=seq.beam.mass * 1e9, q0=1, p0c=seq.beam.pc * 1e9)
    tw0 = line.twiss(method='4d')
    names = list(tw0.name); idx = {n: k for k, n in enumerate(names)}
    straight = [idx[n] for n in names if re.match(STRAIGHTS, n)]
    dessa = [k for k, n in enumerate(names) if n.startswith('d_dessa')]
    kick = [k for k, n in enumerate(names) if n.startswith('d_dkk')]
    BX0, BY0, DX0 = tw0.betx.max(), tw0.bety.max(), np.abs(tw0.dx).max()
    knobs = sorted(HARDWARE); x0, lo, hi = [], [], []
    for v in knobs:
        c = float(line.vars[v]._value); a, b = HARDWARE[v]
        if v in ('i_dqf', 'i_dqd', 'i_dqss'): a, b = max(a, 0.95 * c), min(b, 1.05 * c)
        elif not v.startswith('i_dqs'): a, b = 0.9 * c, 1.1 * c
        x0.append(c); lo.append(a); hi.append(b)
    W = dict(q=100.0, phase=1.0, dx=1.0 / 0.005, bx=1.0, cap=cap)

    def twiss(x):
        for v, val in zip(knobs, x): line.vars[v] = val
        t = line.twiss(method='4d')
        return t, (t.mux[idx['m0_dsx502']] - t.mux[idx['m0_dsx602']]) * 360

    def resid(x):
        try:
            t, ph = twiss(x)
        except Exception:  # unstable optics
            return np.full(4 + len(straight) + 5, 1e3)
        r = [W['q'] * (t.qx - 9.650), W['q'] * (t.qy - 9.735), W['phase'] * (ph - 1050.0),
             W['bx'] * (t.betx[dessa].max() - TARGET_BX), *(W['dx'] * t.dx[straight])]
        return np.array(r + [W['cap'] * max(0, t.betx.max() - 1.1 * BX0), W['cap'] * max(0, t.bety.max() - 1.1 * BY0),
                             W['cap'] * 10 * max(0, np.abs(t.dx).max() - 1.1 * DX0),
                             W['cap'] * max(0, t.betx[kick].max() - 11.0), W['cap'] * max(0, t.bety[kick].max() - 13.5)])

    def report(x, label):
        t, ph = twiss(x)
        print(f'{label}: qx {t.qx:.4f} qy {t.qy:.4f} phase {ph:.2f} dx_straights rms {np.sqrt(np.mean(t.dx[straight]**2)):.4f} '
              f'betx@DESSA {t.betx[dessa].max():.2f} | ring max betx {t.betx.max():.1f} ({BX0:.1f}) bety {t.bety.max():.1f} '
              f'({BY0:.1f}) |Dx| {np.abs(t.dx).max():.2f} ({DX0:.2f}) | kickers betx {t.betx[kick].max():.1f} bety {t.bety[kick].max():.1f}')

    report(x0, 'design')
    t0 = time.time()
    sol = least_squares(resid, x0, bounds=(lo, hi), x_scale=np.maximum(np.subtract(hi, lo), 1e-3) / 10,
                        diff_step=1e-4, max_nfev=nfev)
    print(f'least squares: {sol.nfev} evaluations, {time.time() - t0:.0f} s, cost {sol.cost:.4g}, status {sol.status}')
    report(sol.x, 'solution')
    json.dump({k: dict(design=c, solution=v, lo=a, hi=b) for k, c, v, a, b in zip(knobs, x0, sol.x.tolist(), lo, hi)},
              open(out, 'w'), indent=1)
    print('wrote', out)


if __name__ == '__main__':
    main(float(sys.argv[1]), int(sys.argv[2]), sys.argv[3])
