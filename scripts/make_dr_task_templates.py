"""Writes the Delivery Ring task templates in tuning_templates/simulation/ (2026-11-16):

    DR_OrbitH, DR_OrbitV, DR_Chromaticity, DR_LatticeFunctions, DR_ModelFit,
    DR_StraightDispersion, DR_LatticeImprovement (2026-12-07)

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
NEEDS_LATTICE = ('Needs the local lattice: pixi run python scripts/copy_dr_lattice.py (from an\n'
                 '  ad-lattices checkout; not public).')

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
    other_word = {'H': 'vertical', 'V': 'horizontal'}[plane]
    template(f'Orbit{plane}', (
        f'Goal: flatten the {word} closed orbit (base orbit) with the {word} trim dipoles.\n'
        f'Objective: {reading} MINIMIZE, the RMS orbit at the {word} BPMs (m).\n'
        f'Variables: the {len(knobs)} {word} trims {trims}*, -3 to 3 A.\n'
        'Constraints: optics_stable > 0.5.\n'
        f'Observables: the {other_word} RMS orbit, {other}.\n'
        'Machine errors (hidden): eight quads offset 0.2-0.3 mm (shift_x, shift_y), giving 0.62 mm\n'
        '  (x) and 1.27 mm (y) RMS orbit. The trims cannot cancel quad offsets exactly: least\n'
        '  squares reaches 0.21 mm (x), 0.25 mm (y), with trims within 2.6 A.\n'
        'Notes: the movable quad stands (LH_DQ*, LV_DQ*) are defined in this lattice but drive\n'
        '  nothing, so they are not offered. Expected improvement, no TuRBO controller.\n'
        f'  {NEEDS_LATTICE}'),
        knobs, reading, params={'machine_errors': ORBIT_ERRORS}, observables=[other])

CHROM_ERRORS = {'f_dsf110': 1.08, 'f_dsf215': 1.06, 'f_dsf313': 1.07, 'f_dsd412': 0.92, 'f_dsd517': 0.93, 'f_dsd611': 0.94}
template('Chromaticity', (
    "Goal: restore the error-free model's chromaticity with the main sextupole buses.\n"
    'Objective: sum(dqx-SETPOINT,dqy-SETPOINT) MINIMIZE: the summed squared errors from the\n'
    "  targets (by default the error-free model's dqx 2.05, dqy -1.53; others can be set in\n"
    '  setpoints).\n'
    "Variables: i_dsexf, i_dsexd, the model's value +-10 %.\n"
    'Constraints: optics_stable > 0.5.\n'
    'Observables: dqx, dqy.\n'
    'Machine errors (hidden): six sextupole fudge factors off by 6-8 %, giving dqx 2.14, dqy\n'
    '  -1.62. Least squares restores both to within 0.004.\n'
    'Notes: every point costs a chromatic twiss (about 0.11 s). Expected improvement, no TuRBO\n'
    f'  controller.\n  {NEEDS_LATTICE}'),
    ['i_dsexf', 'i_dsexd'], 'sum(dqx-SETPOINT,dqy-SETPOINT)',
    params={'machine_errors': CHROM_ERRORS}, observables=['dqx', 'dqy'])

QUAD_ERRORS = {'f_dq105': 1.02, 'f_dq213': 0.98, 'f_dq309': 1.025, 'f_dq416': 0.975, 'f_dq512': 1.02, 'f_dq607': 0.98}
LAT_KNOBS = ['i_dqf', 'i_dqss', 'i_dqd', 'i_dq404', 'i_dqs105', 'i_dqs605', 'i_dqs301', 'i_dqs505']
PHASE = 'phase_x(m0_dsx602,m0_dsx502)'
template('LatticeFunctions', (
    'Goal: restore the lattice functions after quad errors: even beta functions, no dispersion in\n'
    '  the straights, the harmonic-sextupole phase advance, and small beams at the kickers.\n'
    'Objective: the sum of the RMS beta beat in x and y at the BPMs and the RMS dispersion (m)\n'
    f'  at the straight-section BPMs ({STRAIGHTS}: the 41 dispersion-free BPMs),\n'
    '  MINIMIZE. Equal weights: untested.\n'
    'Variables: the 8 quad supplies most effective against these errors, by sensitivity\n'
    '  (|J^T r|): main buses i_dqf, i_dqd +-0.2 %, i_dqss +-0.5 % (1 % moves qx by 0.1);\n'
    '  i_dq404 +-3 %; i_dqs105, i_dqs605, i_dqs301, i_dqs505 +-10 % (their hard limits). Ranges\n'
    '  from the least-squares solution (bus changes under 0.4 %, i_dq404 1.6 %, two i_dqs at\n'
    '  their limits).\n'
    f'Constraints: optics_stable > 0.5; {PHASE} within 3 deg of 1050 (35 x\n'
    '  30 deg; error-free model 1051.8, 1048.1 with these errors); beta at the kickers d_dkk*\n'
    '  (max betx < 11 m, max bety < 13.5 m; error-free 10.2, 12.7); tunes within 0.01 of the\n'
    "  error-free model's.\n"
    'Observables: none besides the objective and constraints.\n'
    'Machine errors (hidden): six quad fudge factors off by 2-2.5 %: beta beat 7.1 % (x), 3.4 %\n'
    '  (y); straight dispersion 0.08 m RMS (error-free 0.017 m). Least squares on these knobs\n'
    '  halves the beat but leaves the straight dispersion: three erring quads (DQ309, DQ416,\n'
    '  DQ512) have only main-bus power, and the shunts of two others (I_DQS213, I_DQS607) are\n'
    '  not among the knobs. The solution space is degenerate; the knob choice suits this error\n'
    '  set only.\n'
    f'Notes: expected improvement, no TuRBO controller.\n  {NEEDS_LATTICE}'),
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
    'Objective: orm_rms MINIMIZE: the RMS difference (mm/A) between the model\'s orbit response to\n'
    '  each trim (i_dht*, i_dvt*; 0.1 A each) and the "measured" one.\n'
    "Variables: 8 candidate quad fudge factors f_dq*, the model's value +-10 %, the 3 erring\n"
    '  ones among them.\n'
    'Constraints: optics_stable > 0.5.\n'
    'Observables: none besides the objective.\n'
    'Measured (hidden): a copy of the lattice with truth_errors plays the real machine: f_dq105\n'
    '  1.02, f_dq309 0.975, f_dq512 1.015 (model 1.0136, 0.9866, 0.9993).\n'
    'Notes: least squares recovers all three to 0.001 (orm_rms 0.0052 -> 0.0003). Each point\n'
    '  costs about 0.5 s (19 orbit solutions). A machine version would read a measured response\n'
    '  instead of truth_errors. Expected improvement, no TuRBO controller.\n'
    f'  {NEEDS_LATTICE}'),
    FIT_KNOBS, 'orm_rms', params={'truth_errors': TRUTH})

# Lattice improvement (2026-12-07), from the lattice author's goals (2026-12-04): the design
# tunes 9.650 / 9.735, the harmonic-sextupole phase a multiple of 30 deg, no dispersion in
# the straights, and a larger betx at the septum D_DESSA. Hardware limits: HARDWARE, from
# the device database (scripts/dr_lattice_lsq.py).
from dr_lattice_lsq import HARDWARE
# Two least-squares fits (scripts/dr_lattice_lsq.py, CAP 1 and 30) toward the goals.
# LSQ_MOVE: the larger |solution - design| of the two.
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


# Shared by DR_StraightDispersion and DR_LatticeImprovement: the other goals held.
HOLD = {'qx-SETPOINT': {'type': 'LessThanConstraint', 'value': 1.0e-4},
        'qy-SETPOINT': {'type': 'LessThanConstraint', 'value': 1.0e-4},
        f'{PHASE}-SETPOINT': {'type': 'LessThanConstraint', 'value': 9.0},
        'max(betx@.)': {'type': 'LessThanConstraint', 'value': 19.9},
        'max(bety@.)': {'type': 'LessThanConstraint', 'value': 17.2},
        'maxabs(dx@.)': {'type': 'LessThanConstraint', 'value': 2.56},
        'max(betx@^d_dkk)': {'type': 'LessThanConstraint', 'value': 11.0},
        'max(bety@^d_dkk)': {'type': 'LessThanConstraint', 'value': 13.5}}
HOLD_TEXT = (
    'tunes within 0.01 of 9.650 / 9.735 (now 9.6489 / 9.7352);\n'
    f'  {PHASE} within 3 deg of 1050 (35 x 30 deg; now 1051.8);\n'
    '  ring max betx < 19.9 m, bety < 17.2 m, |Dx| < 2.56 m (10 % over now: 18.1, 15.6, 2.33);\n'
    '  kickers d_dkk* max betx < 11 m, bety < 13.5 m (now 10.2, 12.7). The 10 % is an untested\n'
    '  choice.\n')
KNOBS_TEXT = (
    'Variables: all 69 quad supplies (I_DQX, the extraction quad, out): buses i_dqf, i_dqd, i_dqss;\n'
    '  i_dq404; i_dqt205, i_dqt303, i_dqt405, i_dqt606; 61 shunts i_dqs*. Ranges: now +- 1.5 x\n'
    '  the larger move in two least-squares fits (at least 1 % or 0.5 A), within the hardware\n'
    '  limits (variable_limits: device database extrema; shunts 0..rating 20/30/50/80 A). The\n'
    '  margin and floors are untested choices.\n')
# TuRBO, length 0.05: closed loops of DR_LatticeImprovement with straight dispersion < 0.02 m
# gave +12 % in 100 steps (+5 % with the safety variant at 0.05); in 40 steps, +5 % at the
# default length 0.25, +3 % with the safety variant, +2 % with 5 % travel limits; in 30, +2 %
# without either. TuRBO needs a feasible start, and upper confidence bound with dispersion
# < 0.01 m (start infeasible) found no feasible point in 34.
TURBO = {'turbo_controller': {'name': 'OptimizeTurboController', 'length': 0.05}}
DISP = f'rms(dx@{STRAIGHTS})'
DISP_LIMIT = 0.005  # m; an untested choice (0.010 also tried: 11.5 m in 100 steps after 100)
LI_PARAMS = {'setpoints': {'qx': 9.650, 'qy': 9.735, PHASE: 1050.0}, 'variable_limits': HARDWARE}

template('StraightDispersion', (
    'Goal: drive the dispersion in the straight sections toward zero with all 69 quad supplies,\n'
    '  from the lattice as it stands ("now" below: an as-built model, fudge factors fitted to\n'
    '  the machine, supply currents within 0.35 % of the live settings of 2026-12-04),\n'
    '  holding the tunes, the harmonic-sextupole phase advance, and the beta functions: the first\n'
    f'  of two runs. DR_LatticeImprovement, the second, needs a start below {DISP_LIMIT} m.\n'
    f'Objective: {DISP} MINIMIZE, the RMS dispersion at the 41\n'
    '  straight-section BPMs (m; now 0.0167).\n'
    'Constraints: ' + HOLD_TEXT +
    'Observable: max(betx@^d_dessa), DR_LatticeImprovement\'s objective (m; now 9.51).\n'
    + KNOBS_TEXT +
    'Generator: expected improvement in a trust region (TuRBO) starting at 5 % of each range, as\n'
    '  DR_LatticeImprovement. Closed loop: 0.0057, 0.0064, and 0.0118 m in three runs of 100\n'
    '  steps; 0.0037, 0.0060, and 0.0022 m in three of 300 (about 0.85 s each in simulation),\n'
    f'  betx at D_DESSA at the best point 10.3-10.5 m. A run that stops above {DISP_LIMIT} m can\n'
    '  go on with Continue from run (same template: its points seed the new run).\n'
    'Notes: on the machine, apply the best point (Apply Solution), then run DR_LatticeImprovement.\n'
    '  Least squares drives it to zero with the other goals met (scripts/dr_lattice_lsq.py).\n'
    f'  {NEEDS_LATTICE}'),
    sorted(HARDWARE), DISP, generator=TURBO,
    windows={v: improvement_window(v) for v in sorted(HARDWARE)},
    constraints=HOLD, observables=['max(betx@^d_dessa)'], params=LI_PARAMS)

# DR_StraightDispersion's best point (STEPS=300 BEST=... scripts/sim_closed_loop.py, 2026-12-07),
# the simulated machine's state at the start of DR_LatticeImprovement, as if applied.
DISP_START = {
    'i_dq404': 884.232, 'i_dqd': 240.95, 'i_dqf': 242.069, 'i_dqs101': 2.369, 'i_dqs102': 19.722,
    'i_dqs103': 0.94, 'i_dqs104': 12.642, 'i_dqs105': 39.601, 'i_dqs106': 29.682, 'i_dqs107': 0.722,
    'i_dqs108': 3.856, 'i_dqs113': 0.879, 'i_dqs115': 0.698, 'i_dqs117': 3.194, 'i_dqs119': 1.632,
    'i_dqs202': 40.347, 'i_dqs203': 33.991, 'i_dqs204': 37.043, 'i_dqs206': 38.917, 'i_dqs207': 0.491,
    'i_dqs208': 7.783, 'i_dqs213': 0.793, 'i_dqs215': 3.539, 'i_dqs217': 0.987, 'i_dqs219': 5.165,
    'i_dqs301': 38.584, 'i_dqs302': 28.285, 'i_dqs304': 30.389, 'i_dqs305': 70.648, 'i_dqs306': 35.709,
    'i_dqs307': 6.573, 'i_dqs308': 9.453, 'i_dqs313': 1.16, 'i_dqs315': 3.445, 'i_dqs317': 2.699,
    'i_dqs319': 3.783, 'i_dqs402': 22.015, 'i_dqs403': 0.966, 'i_dqs406': 24.408, 'i_dqs409': 4.011,
    'i_dqs413': 1.73, 'i_dqs415': 1.877, 'i_dqs417': 4.927, 'i_dqs419': 1.33, 'i_dqs501': 4.952,
    'i_dqs502': 16.065, 'i_dqs503': 1.481, 'i_dqs504': 12.039, 'i_dqs505': 40.263, 'i_dqs506': 19.098,
    'i_dqs509': 2.185, 'i_dqs513': 1.162, 'i_dqs602': 10.673, 'i_dqs603': 3.393, 'i_dqs604': 3.172,
    'i_dqs605': 40.168, 'i_dqs607': 0.47, 'i_dqs608': 1.071, 'i_dqs609': 3.127, 'i_dqs613': 1.348,
    'i_dqs614': 0.764, 'i_dqs615': 5.152, 'i_dqs617': 3.549, 'i_dqs619': 2.998, 'i_dqss': 277.93,
    'i_dqt205': 770.647, 'i_dqt303': 131.224, 'i_dqt405': 469.443, 'i_dqt606': 303.993}

template('LatticeImprovement', (
    'Goal: improve the lattice as it stands ("now" below: an as-built model, fudge factors\n'
    '  fitted to the machine, supply currents within 0.35 % of the live settings of 2026-12-04)\n'
    '  toward the goals set for it on 2026-12-04 with all 69 quad supplies: a larger betx\n'
    '  at the septum D_DESSA, holding the tunes, the harmonic-sextupole phase advance, no\n'
    '  dispersion in the straights, and the beta functions elsewhere. The second of two runs,\n'
    '  after DR_StraightDispersion.\n'
    'Objective: max(betx@^d_dessa) MAXIMIZE (m; now 9.51).\n'
    f'Constraints: RMS dispersion at the 41 straight-section BPMs ({STRAIGHTS})\n'
    f'  < {DISP_LIMIT} m (now 0.0167): the optimizer needs a start that meets it, so run\n'
    '  DR_StraightDispersion first and apply its best point;\n  ' + HOLD_TEXT + KNOBS_TEXT +
    'Least squares (straight dispersion driven to zero): with the beta limits nearly hard, betx\n'
    '  at D_DESSA 12.3 m with every other goal met but qx 9.637 (not converged in 80\n'
    '  evaluations); with them soft and a 17 m target, 14.2 m (ring max betx 21.6 m, bety 17.4 m,\n'
    '  kicker bety 13.5 m). The solution space is degenerate: the two fits move different shunts.\n'
    'Generator: expected improvement in a trust region (TuRBO) starting at 5 % of each range;\n'
    '  69 knobs are many for Bayesian optimization, and without it nearly every point broke the\n'
    '  tune limits.\n'
    'Start (simulation): machine_errors holds a DR_StraightDispersion run\'s best point (straight\n'
    '  dispersion 0.0022 m, betx at D_DESSA 10.50 m), the machine as if that point were\n'
    '  applied. Closed loop from there: 11.64 and 11.13 m in two runs of 300 steps (about 0.8 s\n'
    '  each in simulation). Two runs in sequence from now, 300 steps each: 11.24 m.\n'
    '  With dispersion < 0.0175 m from now (no first run): 10.7 m in 100 steps, 11.3 m in 300;\n'
    '  from now with < 0.005 m, the run fails at once (no feasible point).\n'
    'Notes: no errors added besides the start: the model already stands for the machine, so the\n'
    '  best point is a candidate for the machine\'s own supplies, as far as the model holds. Its\n'
    '  240 misalignment variables (LH_/LV_/LX_/LY_) are all 0 in v2026.09.29.\n'
    f'  {NEEDS_LATTICE}'),
    sorted(HARDWARE), 'max(betx@^d_dessa)', maximize=True, generator=TURBO,
    windows={v: improvement_window(v) for v in sorted(HARDWARE)},
    constraints={DISP: {'type': 'LessThanConstraint', 'value': DISP_LIMIT}, **HOLD},
    params={**LI_PARAMS, **({'machine_errors': DISP_START} if DISP_START else {})})
