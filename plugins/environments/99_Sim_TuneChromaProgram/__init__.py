"""Tunes and chromaticities along a machine cycle (simulation; a stand-in, not tracking).

The tuning task (user, 2026-11-30): set the tune program (both planes, a few breakpoints)
and the chromaticity program (both planes, more breakpoints) along a cycle to minimize
losses, total or against time. Each of N_POINTS snapshots along the cycle is an
independent ring at fixed energy (user's choice): no ramp physics. Tunes between their
breakpoints are interpolated linearly.

At each snapshot a fixed sample of beam particles (seeded, the same every evaluation) has
tunes
    Q = Q_set + drift(t) + xi dp + xi2 dp^2 / 2 + det 2J - dQ_sc(t) u
with dp the momentum deviation (Gaussian, dp_rms), u in [0, 1] how much of the space-charge
tune spread dQ_sc a particle feels, xi the machine's chromaticity (the setting plus a
hidden offset), and det 2J the amplitude detuning: 2Jx, 2Jy each exponential with mean
twice the geometric emittance (a Gaussian beam), det the lattice's coefficients (xtrack's
get_amplitude_detuning_coefficients, with nafflib). At the default emittance it spreads
the tunes by about 1e-4, small next to the chromatic and space-charge spreads. Two loss terms, each times the beam intensity I(t):
  resonance    the mean over particles of sum_lines exp(-(d / w)^2 / 2), d the
               particle's distance from a resonance line m Qx + n Qy = p (sum and
               single-plane resonances of orders 1-3; difference resonances couple, they
               do not lose beam), w the stop-band width of that order
  instability  per plane, a logistic step when xi rises above a threshold that falls
               with intensity (head-tail; below transition, negative chromaticity is
               stable): too much chromaticity spreads the tunes onto resonances, too little
               lets the beam go unstable
The hidden machine (drift, chromaticity offset, intensity, space charge) is what the
optimizer must find. Every number in it is an invented, untested choice, labeled in the
parameters; only the design tunes, the second-order chromaticity, and the amplitude detuning come
from a lattice
(the template sets them from the ad-lattices model, scripts/make_mirr_sim_lattices.py).
"""
from typing import Dict

import numpy as np
from badger import environment

N_TUNE, N_CHROMA = 8, 20  # breakpoints: tunes per plane, chromaticities per plane
N_POINTS = N_CHROMA  # snapshots, at the chromaticity breakpoints
N_PARTICLES = 400
T_TUNE, T_POINTS = np.linspace(0, 1, N_TUNE), np.linspace(0, 1, N_POINTS)
ORDER_WIDTH = {1: 0.02, 2: 0.01, 3: 0.004}  # stop-band widths (untested)
ORDER_STRENGTH = {1: 1.0, 2: 0.5, 3: 0.2}  # relative strength of each order (untested)


# (m, n, order) of the resonances m Qx + n Qy = p that lose beam: orders 1-3, sum and
# single-plane (difference resonances couple the planes; they do not lose beam)
LINES = [(m, n, m + n) for m in range(4) for n in range(4) if 1 <= m + n <= 3]
_rng = np.random.default_rng(0)
_DP_UNIT = _rng.standard_normal(N_PARTICLES)  # momentum deviations in units of dp_rms
_U = _rng.random(N_PARTICLES)  # space-charge fraction felt
_J = _rng.exponential(size=(2, N_PARTICLES))  # 2Jx, 2Jy in units of 2 x geometric emittance


class Environment(environment.Environment):
    name = "99_Sim_TuneChromaProgram"
    variables = {
        **{f"dqx_{i}": [-0.06, 0.06] for i in range(1, N_TUNE + 1)},
        **{f"dqy_{i}": [-0.06, 0.06] for i in range(1, N_TUNE + 1)},
        **{f"chx_{i}": [-20.0, 5.0] for i in range(1, N_CHROMA + 1)},
        **{f"chy_{i}": [-20.0, 5.0] for i in range(1, N_CHROMA + 1)},
    }
    observables = (["loss_total", "loss_resonance", "loss_instability"]
                   + [f"loss_{j:02d}" for j in range(1, N_POINTS + 1)])

    # the machine's design (from a lattice; defaults: the ad-lattices Recycler MAD-X model)
    qx0: float = 25.4421
    qy0: float = 24.3905
    ddqx: float = 146.4  # second-order chromaticity
    ddqy: float = 12.70
    # amplitude detuning dQ/d(2J), 1/m (xtrack on the same model): xx, xy (dQx/d2Jy), yx, yy
    det_xx: float = 180.7
    det_xy: float = 377.3
    det_yx: float = 177.6
    det_yy: float = 380.4
    emittance_norm: float = 2.5e-6  # rms normalized, m (untested)
    beta_gamma: float = 9.416  # 8 GeV kinetic protons
    dp_rms: float = 2e-3  # untested
    # the hidden machine (all untested, invented)
    drift_x: float = 0.012  # tune drift amplitude, x: + drift_x sin(pi t)
    drift_y: float = -0.010  # y: + drift_y sin(2 pi t)
    chroma_offset_x: float = 1.0  # actual chromaticity = setting + offset
    chroma_offset_y: float = -0.5
    dq_sc_max: float = 0.05  # space-charge tune spread at full intensity
    fill_fraction: float = 0.5  # the ring fills (intensity 0.2 -> 1) over this part of the cycle
    instability_threshold: float = -2.0  # chromaticity threshold at zero intensity
    instability_slope: float = 4.0  # the threshold falls by this at full intensity
    instability_weight: float = 0.05

    _settings: dict = None

    def model_post_init(self, _context):
        self._settings = {**{f"dq{p}_{i}": 0.0 for p in "xy" for i in range(1, N_TUNE + 1)},
                          **{f"chx_{i}": -5.0 for i in range(1, N_CHROMA + 1)},
                          **{f"chy_{i}": -7.5 for i in range(1, N_CHROMA + 1)}}

    def get_variables(self, variable_names):
        return {v: self._settings[v] for v in variable_names}

    def set_variables(self, variable_inputs: Dict[str, float]):
        self._settings.update({k: float(v) for k, v in variable_inputs.items()})

    def intensity(self, t):
        return np.clip(0.2 + 0.8 * t / self.fill_fraction, 0.2, 1.0)

    def losses(self):
        """(resonance, instability) loss per snapshot, arrays of N_POINTS."""
        s = self._settings
        qx_set = np.interp(T_POINTS, T_TUNE, [s[f"dqx_{i}"] for i in range(1, N_TUNE + 1)])
        qy_set = np.interp(T_POINTS, T_TUNE, [s[f"dqy_{i}"] for i in range(1, N_TUNE + 1)])
        xi_x = np.array([s[f"chx_{i}"] for i in range(1, N_CHROMA + 1)]) + self.chroma_offset_x
        xi_y = np.array([s[f"chy_{i}"] for i in range(1, N_CHROMA + 1)]) + self.chroma_offset_y
        inten = self.intensity(T_POINTS)
        dp = self.dp_rms * _DP_UNIT  # (particles,)
        two_jx, two_jy = 2 * self.emittance_norm / self.beta_gamma * _J
        det_x = self.det_xx * two_jx + self.det_xy * two_jy
        det_y = self.det_yx * two_jx + self.det_yy * two_jy
        qx = (self.qx0 + qx_set + self.drift_x * np.sin(np.pi * T_POINTS))[:, None] \
            + xi_x[:, None] * dp + 0.5 * self.ddqx * dp ** 2 + det_x - (self.dq_sc_max * inten)[:, None] * _U
        qy = (self.qy0 + qy_set + self.drift_y * np.sin(2 * np.pi * T_POINTS))[:, None] \
            + xi_y[:, None] * dp + 0.5 * self.ddqy * dp ** 2 + det_y - (self.dq_sc_max * inten)[:, None] * _U
        rate = np.zeros_like(qx)
        for m, n, order in LINES:
            v = m * qx + n * qy
            d = (v - np.round(v)) / np.hypot(m, n)  # distance in tune space from the line
            rate += ORDER_STRENGTH[order] * np.exp(-0.5 * (d / ORDER_WIDTH[order]) ** 2)
        resonance = rate.mean(axis=1) * inten
        threshold = self.instability_threshold - self.instability_slope * inten
        step = lambda xi: 1.0 / (1.0 + np.exp(-(xi - threshold) / 0.5))  # noqa: E731
        instability = self.instability_weight * (step(xi_x) + step(xi_y)) * inten
        return resonance, instability

    def get_observables(self, observable_names):
        res, inst = self.losses()
        values = {"loss_resonance": float(res.sum()), "loss_instability": float(inst.sum())}
        values["loss_total"] = values["loss_resonance"] + values["loss_instability"]
        values |= {f"loss_{j:02d}": float(res[j - 1] + inst[j - 1]) for j in range(1, N_POINTS + 1)}
        return {n: values[n] for n in observable_names}
