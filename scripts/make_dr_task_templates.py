"""Writes the Delivery Ring task templates in tuning_templates/simulation/ (2026-11-16):

    DR_OrbitH, DR_OrbitV, DR_Chromaticity, DR_LatticeFunctions, DR_ModelFit,
    DR_LatticeImprovement (2026-12-07)

Each template's machine errors, knobs, windows, and limits were chosen by checking that a
solution exists (scipy least squares over the same knobs) and that a closed-loop run
improves (scripts/sim_closed_loop.py); the numbers quoted in each description come from
those checks. Rerun after editing a choice here, then rerun those checks.

Run from the repo root:
    pixi run python scripts/make_dr_task_templates.py
"""
import copy, importlib, math, logging, sys, yaml
logging.disable(logging.WARNING)
sys.path.insert(0, 'plugins')
va = importlib.import_module('environments.99_Sim_VirtualAccelerator_MADXSuite')
from interfaces.VirtualAccelerator_MADXSuiteInterface import Interface
LAT = 'sim_configs/local/DeliveryRing/mu2e-dr-lattice-v2026.09.29.madx'
base = yaml.safe_load(open('tuning_templates/simulation/DR_BetatronTunes_sim_VirtualAccelerator_MADXSuite.yaml'))
env = va.Environment(interface=Interface(), lattice_filename=LAT, zero_half_range=3.0)
bounds = dict(va.Environment.variables)
deduced = set(va.Environment.observables)  # offered by every DR environment
STRAIGHTS = '^p_d[hv]p[1-6]0[1-7]$'
def _str(dumper, text):  # multi-line text as a readable block
    return dumper.represent_scalar('tag:yaml.org,2002:str', text, style='|' if '\n' in text else None)
yaml.SafeDumper.add_representer(str, _str)
STABLE = {'optics_stable': {'type': 'GreaterThanConstraint', 'value': 0.5}}

def window(v, frac=None):
    """The template's range: within the hard limits, rounded inward to 6 decimals; frac
    narrows it to +-frac of the design value (the middle of the hard limits)."""
    lo, hi = bounds[v]
    if frac is not None:
        mid = (lo + hi) / 2
        lo, hi = max(lo, mid * (1 - frac)), min(hi, mid * (1 + frac))
    return [math.ceil(lo * 1e6) / 1e6, math.floor(hi * 1e6) / 1e6]


def template(name, description, variables, objective, constraints=None, params=None, observables=None,
             fractions=None, maximize=False, windows=None, generator=None):
    t = {k: copy.deepcopy(base[k]) for k in ('badger_version', 'generator', 'initial_point_actions', 'xopt_version')}
    t['generator'].pop('vocs', None)
    t['generator'].update(generator or {})
    t.update({
        'name': f'DR_{name}_sim', 'description': description + '\n', 'relative_to_current': False,
        'critical_constraint_names': [], 'formulas': {}, 'constraint_formulas': {}, 'observable_formulas': {},
        'vrange_hard_limit': {}, 'vrange_limit_options': {}, 'additional_variables': [],
        'environment': {'name': '99_Sim_VirtualAccelerator_MADXSuite', 'params': {
            'beam_p0c_eV': 8889999999.0, 'debug': False, 'lattice_filename': LAT, 'rel_range': 0.1,
            'sequence_name': 'full', 'zero_half_range': 3.0, **(params or {})}},
        'vocs': {
            'variables': windows or {v: window(v, (fractions or {}).get(v)) for v in variables},
            'objectives': {objective: {'type': 'MaximizeObjective' if maximize else 'MinimizeObjective'}},
            'constraints': {**STABLE, **(constraints or {})},
            'observables': {o: {'type': 'Observable'} for o in (observables or [])},
            'constants': {}}})
    named = [*t['vocs']['objectives'], *t['vocs']['constraints'], *t['vocs']['observables']]
    extras = [n for n in named if n not in deduced]  # the GUI offers only what is advertised
    if extras:
        t['environment']['params']['extra_observables'] = extras
    path = f'tuning_templates/simulation/DR_{name}_sim_VirtualAccelerator_MADXSuite.yaml'
    with open(path, 'w') as f:
        yaml.safe_dump(t, f, sort_keys=False, width=100)
    print('wrote', path)

ORBIT_ERRORS = {'q_dq303.shift_x': 2e-4, 'q_dq215.shift_x': -3e-4, 'q_dq418.shift_x': 2.5e-4, 'q_dq511.shift_x': -2e-4,
                'q_dq306.shift_y': 2e-4, 'q_dq212.shift_y': -2.5e-4, 'q_dq410.shift_y': 3e-4, 'q_dq608.shift_y': -2e-4}
for plane, trims, reading, other in (('H', 'i_dht', 'rms(x@^p_dhp)', 'rms(y@^p_dvp)'), ('V', 'i_dvt', 'rms(y@^p_dvp)', 'rms(x@^p_dhp)')):
    knobs = sorted(v for v in bounds if v.startswith(trims))
    word = {'H': 'horizontal', 'V': 'vertical'}[plane]
    template(f'Orbit{plane}', (
        f'Goal: flatten the {word} closed orbit (base orbit) with the {word} trim dipoles.\n'
        f'Objective: {reading} MINIMIZE, the RMS orbit at the {word} BPMs (m).\n'
        f'Variables: the {len(knobs)} {word} trims {trims}*, -3 to 3 A.\n'
        'Machine errors: eight quads offset 0.2-0.3 mm (shift_x, shift_y), giving 0.62 mm (x) and 1.27 mm (y)\n'
        '  RMS orbit. The trims cannot cancel quad offsets exactly: least squares reaches 0.21 mm (x),\n'
        '  0.25 mm (y), with trims within 2.6 A.\n'
        'Notes: the movable quad stands (LH_DQ*, LV_DQ*) are defined in this lattice but drive nothing,\n'
        '  so they are not offered. The other plane is recorded as an observable.'),
        knobs, reading, params={'machine_errors': ORBIT_ERRORS}, observables=[other])

CHROM_ERRORS = {'f_dsf110': 1.08, 'f_dsf215': 1.06, 'f_dsf313': 1.07, 'f_dsd412': 0.92, 'f_dsd517': 0.93, 'f_dsd611': 0.94}
template('Chromaticity', (
    'Goal: restore the design chromaticity with the main sextupole buses.\n'
    'Objective: sum(dqx-SETPOINT,dqy-SETPOINT) MINIMIZE, the summed squared errors from the targets\n'
    '  (design: dqx 2.05, dqy -1.53; set others in setpoints).\n'
    'Variables: i_dsexf, i_dsexd, design +-10%.\n'
    'Machine errors: six sextupole fudge factors off by 6-8%, giving dqx 2.14, dqy -1.62. Least squares\n'
    '  restores both to within 0.004.\n'
    'Notes: every point costs a chromatic twiss (about 0.11 s).'),
    ['i_dsexf', 'i_dsexd'], 'sum(dqx-SETPOINT,dqy-SETPOINT)',
    params={'machine_errors': CHROM_ERRORS}, observables=['dqx', 'dqy'])

QUAD_ERRORS = {'f_dq105': 1.02, 'f_dq213': 0.98, 'f_dq309': 1.025, 'f_dq416': 0.975, 'f_dq512': 1.02, 'f_dq607': 0.98}
LAT_KNOBS = ['i_dqf', 'i_dqss', 'i_dqd', 'i_dq404', 'i_dqs105', 'i_dqs605', 'i_dqs301', 'i_dqs505']
PHASE = 'phase_x(m0_dsx602,m0_dsx502)'
template('LatticeFunctions', (
    'Goal: restore the lattice functions after quad errors: even beta functions, no dispersion in the\n'
    '  straights, the harmonic-sextupole phase advance, and small beams at the kickers.\n'
    f'Objective: the sum of the RMS beta beat in x and y at the BPMs and the RMS dispersion (m) at the\n'
    f'  straight-section BPMs ({STRAIGHTS}: the 41 dispersion-free BPMs), MINIMIZE. Equal weights:\n'
    '  untested.\n'
    f'Constraints: {PHASE} within 3 deg of 1050 (35 x 30 deg; design 1051.8, 1048.1 with\n'
    '  these errors);\n'
    '  beta at the kickers d_dkk* (max betx < 11 m, max bety < 13.5 m; design 10.2, 12.7);\n'
    '  tunes within 0.01 of design.\n'
    'Variables: the 8 quad supplies most effective against these errors, by sensitivity (|J^T r|):\n'
    '  main buses i_dqf, i_dqd +-0.2%, i_dqss +-0.5% (1% moves qx by 0.1); i_dq404 +-3%;\n'
    '  i_dqs105, i_dqs605, i_dqs301, i_dqs505 +-10% (their hard limits). Windows from the least-\n'
    '  squares solution (bus changes under 0.4%, i_dq404 1.6%, two i_dqs at their limits).\n'
    'Machine errors: six quad fudge factors off by 2-2.5%: beta beat 7.1% (x), 3.4% (y); straight\n'
    '  dispersion 0.08 m RMS (design 0.017 m). Least squares on these knobs halves the beat but leaves\n'
    '  the straight dispersion: three erring quads (DQ309, DQ416, DQ512) have only main-bus power, and\n'
    '  the shunts of two others (I_DQS213, I_DQS607) are not among the knobs. The solution space is\n'
    '  degenerate; the knob choice suits this error set only.'),
    LAT_KNOBS,
    'sum(rms(bbetx@^p_d[hv]p),rms(bbety@^p_d[hv]p),rms(dx@' + STRAIGHTS + '))',
    constraints={f'{PHASE}-SETPOINT': {'type': 'LessThanConstraint', 'value': 9.0},
                 'max(betx@^d_dkk)': {'type': 'LessThanConstraint', 'value': 11.0},
                 'max(bety@^d_dkk)': {'type': 'LessThanConstraint', 'value': 13.5},
                 'qx-SETPOINT': {'type': 'LessThanConstraint', 'value': 1.0e-4},
                 'qy-SETPOINT': {'type': 'LessThanConstraint', 'value': 1.0e-4}},
    params={'machine_errors': QUAD_ERRORS, 'setpoints': {PHASE: 1050.0}},
    fractions={'i_dqf': 0.002, 'i_dqss': 0.005, 'i_dqd': 0.002, 'i_dq404': 0.03})

TRUTH = {'f_dq105': 1.02, 'f_dq309': 0.975, 'f_dq512': 1.015}
FIT_KNOBS = ['f_dq105', 'f_dq106', 'f_dq213', 'f_dq309', 'f_dq310', 'f_dq416', 'f_dq512', 'f_dq607']
template('ModelFit', (
    'Goal: find lattice-model errors by matching the measured orbit response.\n'
    'Objective: orm_rms MINIMIZE, the RMS difference (mm/A) between the model\'s orbit response to\n'
    '  each trim (i_dht*, i_dvt*; 0.1 A each) and the "measured" one.\n'
    'Measured: a hidden copy of the lattice with truth_errors plays the real machine: f_dq105 1.02,\n'
    '  f_dq309 0.975, f_dq512 1.015 (design 1.0136, 0.9866, 0.9993).\n'
    'Variables: 8 candidate quad fudge factors f_dq*, design +-10%, the 3 true ones among them.\n'
    'Notes: least squares recovers all three to 0.001 (orm_rms 0.0052 -> 0.0003). Each point costs\n'
    '  about 0.5 s (19 orbit solutions). A real-machine version would read a measured response\n'
    '  instead of truth_errors.'),
    FIT_KNOBS, 'orm_rms', params={'truth_errors': TRUTH})

# Lattice improvement (2026-12-07), from the lattice author's goals (2026-12-04): the design
# tunes 9.650 / 9.735, the harmonic-sextupole phase a multiple of 30 deg, no dispersion in
# the straights, and a larger betx at the septum D_DESSA. Hardware limits: device database
# setting extrema (ACL `show D:Q<X>/db_extrema`, 2026-12-04); shunts only add current, so
# 0..rating; D:QT205 has none set (its supply is rated 2000 A).
SHUNT_RATINGS = {  # A
    20: [101, 107, 108, 113, 115, 117, 119, 213, 215, 217, 219, 313, 315, 317, 319, 409, 413, 415,
         417, 419, 501, 509, 513, 607, 608, 609, 613, 615, 617, 619],
    30: [103, 104, 403, 503, 504, 604, 614],
    50: [102, 105, 106, 402, 406, 502, 505, 506, 602, 603, 605],
    80: [202, 203, 204, 206, 207, 208, 301, 302, 304, 305, 306, 307, 308]}
HARDWARE = {**{f'i_dqs{n}': [0.0, float(r)] for r, ns in SHUNT_RATINGS.items() for n in ns},
            'i_dqf': [0.0, 300.0], 'i_dqd': [0.0, 300.0], 'i_dqss': [0.0, 300.0],
            'i_dq404': [-1200.0, 1200.0], 'i_dqt205': [-2000.0, 2000.0],
            **{f'i_dqt{n}': [-600.0, 600.0] for n in (303, 405, 606)}}
# Two least-squares fits (scipy, all 69 supplies; shunts 0..rating, buses +-5 %, the others
# +-10 %) toward the goals, one pushing betx at D_DESSA toward 17 m with the beta limits
# below soft, one with them nearly hard. LSQ_MOVE: the larger |solution - design| of the two.
LSQ_MOVE = {
    'i_dq404': 4.73, 'i_dqd': 2.11, 'i_dqf': 2.87, 'i_dqs101': 1.00, 'i_dqs102': 1.32, 'i_dqs103': 0.44,
    'i_dqs104': 0.96, 'i_dqs105': 4.10, 'i_dqs106': 1.33, 'i_dqs107': 0.60, 'i_dqs108': 0.37,
    'i_dqs113': 0.06, 'i_dqs115': 0.05, 'i_dqs117': 0.45, 'i_dqs119': 0.41, 'i_dqs202': 26.55,
    'i_dqs203': 7.71, 'i_dqs204': 3.38, 'i_dqs206': 4.26, 'i_dqs207': 0.65, 'i_dqs208': 2.49,
    'i_dqs213': 0.04, 'i_dqs215': 0.08, 'i_dqs217': 0.36, 'i_dqs219': 1.01, 'i_dqs301': 17.48,
    'i_dqs302': 1.14, 'i_dqs304': 2.87, 'i_dqs305': 4.65, 'i_dqs306': 2.68, 'i_dqs307': 14.69,
    'i_dqs308': 2.88, 'i_dqs313': 0.59, 'i_dqs315': 0.47, 'i_dqs317': 0.15, 'i_dqs319': 0.08,
    'i_dqs402': 2.66, 'i_dqs403': 1.96, 'i_dqs406': 2.37, 'i_dqs409': 0.59, 'i_dqs413': 0.08,
    'i_dqs415': 1.58, 'i_dqs417': 0.47, 'i_dqs419': 0.68, 'i_dqs501': 1.06, 'i_dqs502': 10.22,
    'i_dqs503': 2.74, 'i_dqs504': 0.94, 'i_dqs505': 1.14, 'i_dqs506': 1.03, 'i_dqs509': 0.60,
    'i_dqs513': 0.37, 'i_dqs602': 3.91, 'i_dqs603': 8.37, 'i_dqs604': 0.53, 'i_dqs605': 1.69,
    'i_dqs607': 1.52, 'i_dqs608': 0.89, 'i_dqs609': 1.03, 'i_dqs613': 1.18, 'i_dqs614': 0.15,
    'i_dqs615': 0.16, 'i_dqs617': 0.06, 'i_dqs619': 0.42, 'i_dqss': 3.89, 'i_dqt205': 1.42,
    'i_dqt303': 0.28, 'i_dqt405': 12.31, 'i_dqt606': 1.84}
MARGIN, FLOOR_FRAC, FLOOR_A = 1.5, 0.01, 0.5  # untested choices
design = env.get_variables(sorted(HARDWARE))


def improvement_window(v):
    """Design +- 1.5 x the fits' move (at least 1 % or 0.5 A), within the hardware limits."""
    w = max(MARGIN * LSQ_MOVE[v], FLOOR_FRAC * abs(design[v]), FLOOR_A)
    lo, hi = HARDWARE[v]
    return [round(max(lo, design[v] - w), 3), round(min(hi, design[v] + w), 3)]


template('LatticeImprovement', (
    'Goal: improve the design lattice toward the lattice author\'s goals (2026-12-04) with all 69\n'
    '  quad supplies: a larger betx at the septum D_DESSA, holding the tunes, the harmonic-sextupole\n'
    '  phase advance, no dispersion in the straights, and the beta functions elsewhere.\n'
    'Objective: max(betx@^d_dessa) MAXIMIZE (m; design 9.51).\n'
    'Constraints: tunes within 0.01 of 9.650 / 9.735 (design 9.6489 / 9.7352);\n'
    f'  {PHASE} within 3 deg of 1050 (35 x 30 deg; design 1051.8);\n'
    f'  RMS dispersion at the 41 straight-section BPMs ({STRAIGHTS}) < 0.0175 m: no worse than the\n'
    '  design (0.0167), not zero, since the optimizer must start from a feasible point;\n'
    '  ring max betx < 19.9 m, bety < 17.2 m, |Dx| < 2.56 m (10 % over design: 18.1, 15.6, 2.33);\n'
    '  kickers d_dkk* max betx < 11 m, bety < 13.5 m (design 10.2, 12.7). The 10 % is an untested\n'
    '  choice.\n'
    'Variables: all 69 quad supplies (I_DQX, the extraction quad, out): buses i_dqf, i_dqd, i_dqss;\n'
    '  i_dq404; i_dqt205, i_dqt303, i_dqt405, i_dqt606; 61 shunts i_dqs*. Windows: design +- 1.5 x\n'
    '  the larger move in two least-squares fits (at least 1 % or 0.5 A), within the hardware\n'
    '  limits (variable_limits: device database extrema; shunts 0..rating 20/30/50/80 A). The\n'
    '  margin and floors are untested choices.\n'
    'Least squares (straight dispersion driven to zero): with the beta limits nearly hard, betx\n'
    '  at D_DESSA 12.3 m with every other goal met but qx 9.637 (not converged in 80\n'
    '  evaluations); with them soft and a 17 m target, 14.2 m (ring max betx 21.6 m, bety 17.4 m,\n'
    '  kicker bety 13.5 m). The solution space is degenerate: the two fits move different shunts.\n'
    'Generator: expected improvement in a trust region (TuRBO) starting at 5 % of each window;\n'
    '  69 knobs are many for Bayesian optimization, and without it nearly every point broke the\n'
    '  tune limits. Closed loop: betx at D_DESSA 10.7 m (+13 %) in 100 steps, 11.3 m (+19 %) in\n'
    '  300 (about 0.8 s each in simulation).\n'
    'Notes: no machine errors (the design lattice is improved). Zero dispersion in the straights\n'
    '  is not pursued here (a second objective, or a second run with a tighter limit: untested).'),
    sorted(HARDWARE), 'max(betx@^d_dessa)', maximize=True,
    # TuRBO, length 0.05: closed loops with straight dispersion < 0.02 m gave +12 % in 100 steps
    # (+5 % with the safety variant at 0.05); in 40 steps, +5 % at the default length 0.25, +3 %
    # with the safety variant, +2 % with 5 % travel limits; in 30, +2 % without either. TuRBO
    # needs a feasible start, and upper confidence bound with dispersion < 0.01 m (design
    # infeasible) found no feasible point in 34.
    generator={'turbo_controller': {'name': 'OptimizeTurboController', 'length': 0.05}},
    windows={v: improvement_window(v) for v in sorted(HARDWARE)},
    constraints={'qx-SETPOINT': {'type': 'LessThanConstraint', 'value': 1.0e-4},
                 'qy-SETPOINT': {'type': 'LessThanConstraint', 'value': 1.0e-4},
                 f'{PHASE}-SETPOINT': {'type': 'LessThanConstraint', 'value': 9.0},
                 f'rms(dx@{STRAIGHTS})': {'type': 'LessThanConstraint', 'value': 0.0175},
                 'max(betx@.)': {'type': 'LessThanConstraint', 'value': 19.9},
                 'max(bety@.)': {'type': 'LessThanConstraint', 'value': 17.2},
                 'maxabs(dx@.)': {'type': 'LessThanConstraint', 'value': 2.56},
                 'max(betx@^d_dkk)': {'type': 'LessThanConstraint', 'value': 11.0},
                 'max(bety@^d_dkk)': {'type': 'LessThanConstraint', 'value': 13.5}},
    params={'setpoints': {'qx': 9.650, 'qy': 9.735, PHASE: 1050.0}, 'variable_limits': HARDWARE})
