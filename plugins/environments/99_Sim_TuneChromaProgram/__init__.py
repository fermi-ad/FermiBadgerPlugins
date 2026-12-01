"""Tunes and chromaticities along a machine cycle (simulation; a stand-in, not tracking).

The tuning task (user, 2026-11-30): set the tune and chromaticity programs (both planes)
along a cycle to minimize losses, total or against time. Laid out as the Recycler's $E3
(RR: reset for NuMI) programs on its R2 page in 2026: tunes and chromaticities on the same
15 breakpoints from 0.01 to 0.84 s (T_SEC, read from the logbook's R2 screenshots;
docs/mirr-environments.md). Each breakpoint is a snapshot: an independent ring at fixed
energy (user's choice; no ramp physics).

At each snapshot a fixed sample of beam particles (seeded, the same every evaluation) has
tunes
    Q = Q_ref + dQ_set + drift(t) + xi dp + xi2 dp^2 / 2 + det 2J - dQ_sc(t) u
with Q_ref the program's reference tunes (the $E3 flat file), dQ_set the program's offset
at that breakpoint, dp the momentum deviation (Gaussian, dp_rms), u in [0, 1] how much of
the space-charge tune spread dQ_sc a particle feels, xi the machine's chromaticity (the
setting plus a hidden offset), and det 2J the amplitude detuning: 2Jx, 2Jy each exponential
with mean twice the geometric emittance (a Gaussian beam), det the lattice's coefficients
(xtrack's get_amplitude_detuning_coefficients, with nafflib; about 1e-4 of tune spread at
the default emittance). Two loss terms, each times the beam intensity I(t), which rises as
the slip-stacked batches arrive:
  resonance    the mean over particles of sum_lines exp(-(d / w)^2 / 2), d the
               particle's distance from a resonance line m Qx + n Qy = p (sum and
               single-plane resonances of orders 1-3; difference resonances couple, they
               do not lose beam), w the stop-band width of that order; the third-order
               widths scaled line by line by the lattice's driving terms (width_3qx, ...,
               their mean 1), so a line the sextupoles drive harder is wider
  instability  per plane, a logistic step when xi rises above a threshold that falls
               with intensity (head-tail; below transition, negative chromaticity is
               stable): too much chromaticity spreads the tunes onto resonances, too little
               lets the beam go unstable
  chromaticity a mild cost of strong chromaticity, chroma_cost (xi_x^2 + xi_y^2) / 100 per
               breakpoint, standing for what keeps operators from running more negative
               than needed (lifetime, emittance growth, dynamic aperture: not modeled).
               Without it, early in the fill both loss terms are near zero over a wide
               band and the chromaticity there is undetermined; operators run the least
               negative stable value ("decreased ... for stability")
The hidden machine (drift, chromaticity offsets, intensity, space charge, thresholds) is
what the optimizer must find. Every number in it is an invented, untested choice, labeled
in the parameters, calibrated (user, 2026-11-30: more realistic) so that the optimum falls
where operators run $E3 (2026): direct search gives horizontal -4.6 / -5.6 / -6.0 early /
mid / late (operators -5, then -5.5 to -6.3), vertical -5.9 / -8.4 / -9.8 (operators
-6.5, then -7.5 to -10). Fitting invented numbers to one observed choice: realistic in
outcome, not evidence for the mechanism. The reference tunes and
the starting programs come from the logbook; the second-order chromaticity and amplitude
detuning from the ad-lattices Recycler model (scripts/make_mirr_sim_lattices.py).
"""
from typing import Dict

import numpy as np
from badger import environment

# $E3 breakpoints (s), the R2 page's T-Sec column, 2026 ("6+6 slip stack 1.2/1.4 sec")
T_SEC = np.array([0.01, 0.0416, 0.1083, 0.175, 0.2417, 0.3084, 0.3751, 0.4418, 0.5085,
                  0.5752, 0.6419, 0.7086, 0.7419, 0.7752, 0.8419])
N = len(T_SEC)
N_PARTICLES = 400
ORDER_WIDTH = {1: 0.02, 2: 0.01, 3: 0.004}  # stop-band widths (untested)
ORDER_STRENGTH = {1: 1.0, 2: 0.5, 3: 0.2}  # relative strength of each order (untested)
# The starting programs, real $E3 files: tunes 2026-11-04 (offsets from the flat file
# 25.42 / 24.425), chromaticity 2026-11-03
START_DQX = [0.0] * 7 + [0.005] * 8
START_DQY = [0.0] * 8 + [0.015] * 7
START_CHX = [-5.0] * 7 + [-5.5] * 8
START_CHY = [-6.5] * 11 + [-10.0] * 4

# (m, n, order) of the resonances m Qx + n Qy = p that lose beam: orders 1-3, sum and
# single-plane (difference resonances couple the planes; they do not lose beam)
LINES = [(m, n, m + n) for m in range(4) for n in range(4) if 1 <= m + n <= 3]
_rng = np.random.default_rng(0)
_DP_UNIT = _rng.standard_normal(N_PARTICLES)  # momentum deviations in units of dp_rms
_U = _rng.random(N_PARTICLES)  # space-charge fraction felt
_J = _rng.exponential(size=(2, N_PARTICLES))  # 2Jx, 2Jy in units of 2 x geometric emittance


def _names(prefix):
    return [f"{prefix}_{i:02d}" for i in range(1, N + 1)]


class Environment(environment.Environment):
    name = "99_Sim_TuneChromaProgram"
    variables = {
        **{v: [-0.05, 0.05] for v in _names("dqx")},
        **{v: [-0.05, 0.05] for v in _names("dqy")},
        **{v: [-15.0, 0.0] for v in _names("chx")},
        **{v: [-15.0, 0.0] for v in _names("chy")},
    }
    observables = (["loss_total", "loss_resonance", "loss_instability", "loss_chromaticity"]
                   + [f"loss_{j:02d}" for j in range(1, N + 1)])

    # reference tunes: the $E3 flat file (logbook, 2026); the ad-lattices model's own are
    # 25.4421, 24.3905, 0.02-0.04 off
    qx0: float = 25.42
    qy0: float = 24.425
    # from the ad-lattices Recycler MAD-X model
    ddqx: float = 146.4  # second-order chromaticity
    ddqy: float = 12.70
    # amplitude detuning dQ/d(2J), 1/m (xtrack): xx, xy (dQx/d2Jy), yx, yy
    det_xx: float = 180.7
    det_xy: float = 377.3
    det_yx: float = 177.6
    det_yy: float = 380.4
    emittance_norm: float = 2.5e-6  # rms normalized, m (untested)
    beta_gamma: float = 9.416  # 8 GeV kinetic protons
    dp_rms: float = 2e-3  # untested
    # the hidden machine (all untested, invented)
    drift_x: float = 0.008  # tune drift amplitude, x: + drift_x sin(pi t / T_end)
    drift_y: float = -0.010  # y: + drift_y sin(2 pi t / T_end)
    chroma_offset_x: float = 0.5  # actual chromaticity = setting + offset
    chroma_offset_y: float = -0.5
    dq_sc_max: float = 0.05  # space-charge tune spread at full intensity
    fill_end: float = 0.8  # s: intensity rises from 0.1 to 1 by then (the slip-stacked batches)
    instability_threshold_x: float = -2.0  # chromaticity threshold at zero intensity
    instability_threshold_y: float = -4.0
    instability_slope_x: float = 0.5  # the threshold falls by this at full intensity
    instability_slope_y: float = 4.0
    instability_weight: float = 0.05
    chroma_cost: float = 0.002  # per breakpoint, x (xi_x^2 + xi_y^2) / 100
    # third-order stop-band widths relative to ORDER_WIDTH[3], from the lattice's first-order
    # driving terms (|h3000|, |h1020| normal; |h0030|, |h2010| skew; mean 1)
    width_3qx: float = 1.767
    width_qx2qy: float = 1.475
    width_2qxqy: float = 0.567
    width_3qy: float = 0.191

    _settings: dict = None

    def model_post_init(self, _context):
        self._settings = {**dict(zip(_names("dqx"), START_DQX)), **dict(zip(_names("dqy"), START_DQY)),
                          **dict(zip(_names("chx"), START_CHX)), **dict(zip(_names("chy"), START_CHY))}

    def get_variables(self, variable_names):
        return {v: self._settings[v] for v in variable_names}

    def set_variables(self, variable_inputs: Dict[str, float]):
        self._settings.update({k: float(v) for k, v in variable_inputs.items()})

    def intensity(self, t):
        return np.clip(0.1 + 0.9 * t / self.fill_end, 0.1, 1.0)

    def losses(self):
        """(resonance, instability, chromaticity cost) per breakpoint, arrays of N."""
        s = self._settings
        program = {p: np.array([s[v] for v in _names(p)]) for p in ("dqx", "dqy", "chx", "chy")}
        xi_x = program["chx"] + self.chroma_offset_x
        xi_y = program["chy"] + self.chroma_offset_y
        inten = self.intensity(T_SEC)
        phase = T_SEC / T_SEC[-1]
        dp = self.dp_rms * _DP_UNIT  # (particles,)
        two_jx, two_jy = 2 * self.emittance_norm / self.beta_gamma * _J
        det_x = self.det_xx * two_jx + self.det_xy * two_jy
        det_y = self.det_yx * two_jx + self.det_yy * two_jy
        sc = (self.dq_sc_max * inten)[:, None] * _U
        qx = (self.qx0 + program["dqx"] + self.drift_x * np.sin(np.pi * phase))[:, None] \
            + xi_x[:, None] * dp + 0.5 * self.ddqx * dp ** 2 + det_x - sc
        qy = (self.qy0 + program["dqy"] + self.drift_y * np.sin(2 * np.pi * phase))[:, None] \
            + xi_y[:, None] * dp + 0.5 * self.ddqy * dp ** 2 + det_y - sc
        rate = np.zeros_like(qx)
        third = {(3, 0): self.width_3qx, (1, 2): self.width_qx2qy, (2, 1): self.width_2qxqy,
                 (0, 3): self.width_3qy}
        for m, n, order in LINES:
            v = m * qx + n * qy
            d = (v - np.round(v)) / np.hypot(m, n)  # distance in tune space from the line
            w = ORDER_WIDTH[order] * third.get((m, n), 1.0)
            rate += ORDER_STRENGTH[order] * np.exp(-0.5 * (d / w) ** 2)
        resonance = rate.mean(axis=1) * inten

        def step(xi, threshold, slope):
            return 1.0 / (1.0 + np.exp(-(xi - (threshold - slope * inten)) / 0.5))
        instability = self.instability_weight * inten * (
            step(xi_x, self.instability_threshold_x, self.instability_slope_x)
            + step(xi_y, self.instability_threshold_y, self.instability_slope_y))
        cost = self.chroma_cost * (program["chx"] ** 2 + program["chy"] ** 2) / 100.0
        return resonance, instability, cost

    def get_observables(self, observable_names):
        res, inst, cost = self.losses()
        values = {"loss_resonance": float(res.sum()), "loss_instability": float(inst.sum()),
                  "loss_chromaticity": float(cost.sum())}
        values["loss_total"] = sum(values.values())
        values |= {f"loss_{j:02d}": float(res[j - 1] + inst[j - 1] + cost[j - 1])
                   for j in range(1, N + 1)}
        return {n: values[n] for n in observable_names}
