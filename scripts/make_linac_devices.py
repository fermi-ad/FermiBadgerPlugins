"""Build plugins/environments/01_Linac_Pacsys/devices.csv, the Linac environment's
device table (user, 2026-12-17: every device in the table, today's hand-set ones included):
the Linac from the ion sources to the 400 MeV line into the Booster, its role, and, for
variables, hard limits and where they came from.

Inputs (local; none of them is committed, all read only):
  --adtools     a checkout or copy of fermi-ad/ad-tools (internal); only its element
                catalogs adtools/constants/{linac,ltb}/elements.py are parsed (as text, never
                imported). Device names, descriptions, and roles are copied, nothing else.
  --ranges      ranges.csv from scripts/logger_ranges.py: 90 days of the logger's 1 Hz
                `.SETTING` history, which for Linac devices is the READING (node DevDL;
                L:QPS411 2026-12-17: setting 165.9 A, reading 176.0, "logged setting" 175.9)
  --sets        each setting's own history (ACL logger_get L_NAME: node Sets, one entry per
                write, or Lina2/Lina4 every 30 or 1 s), 90 days, value changes only, cached
  the settings and readings now (ACL read_list), cached in <--sets>_now.csv
  --booster     the Booster environment's devices.csv: the range of a device both
                environments hold (the 400 MeV line, ...) when the Linac's pull has none
  the device database, by ACL over HTTP (descriptions, units, setting limits), cached
  the setting log, by ACL over HTTP (settings per device per day; it keeps about 30 days),
                cached in --setlog; device names and counts only

Roles:
  variable    a scalar setting: today's hand-set devices (HAND, their ranges kept as they
              were, range_source hand), the Linac quads and quad supplies, trims, cavity and
              tank phase and gradient set points, Marx gradient references, and the 400 MeV
              line's quads, trims, bends, and chopper
  observable  readings: BPMs, toroids, loss and radiation monitors, cavity and tank
              readbacks, ion-source readings, the 400 MeV line's BPMs, toroids, and loss
              monitors, and today's observables (OBSERVABLES_TODAY)
  left out    loop gains (pid_gain), ion-source settings (arc current, extractor, ...: no
              Badger writes to the sources), motors, the 400 MeV dump line's settings
Hard limits of a new variable (the Booster's rules; untested choices, for the experts):
  logged      the READING's p1 to p99 over 90 days (settings other than trims without their
              off-state samples, which read about 0: logger_ranges.py --off), moved onto the
              setting by today's offset (setting - reading: -16.5 A for L:QPS113, +10.7 for
              L:Q23, 0 for the phases), the setting now always inside, widened on each side by
              MARGIN x that span (at least MIN_REL x |median|, DB_FLOOR x the database span),
              within the database's setting limits. Not the setting history: it misses values
              never written in the window (L:QPS113 shows 30 A for 35 days while reading
              216) and holds standby values (30, 50 A after the outage). Untested: a supply
              whose offset changes with current is off by that change. A phase (the Booster's rule): only readings within a quarter period of
              its last value count, since several cavities park at another phase while off
              (L:C7PHAS near 320 deg, L:C0PHAS near 85, L:C6PHAS near -40 vs. -180 running,
              2026-10-23 to 27 and shorter outages); then moved by whole periods onto the
              database's branch if its median is off it (L:L0PADJ: -115..-78 to 245..282
              deg, inside 0..450)
  booster     not in the Linac's pull: as in the Booster table (shared device). The Booster
              table's own ranges end 2026-11-19 and exclude some of today's values
              (B:Q14, B:HTQ5, B:HTMV2), hence the Linac's newer pull first
  db          neither: the database's setting limits if they span at most DB_MAX_SPAN
  (none)      neither, or a non-trim setting at 0 now (L:QPS514, L:QPS515: off): left out
period: 360 for a phase setting in degrees (the environment's periodic_devices).
auto_written: the setting changed in at least AUTO_HOURS of the window's hours (its own
history: the end-of-Linac autosteer trims L:D72-74TM*, about one change a minute), or a trim
the e-log names as an autosteer's (AUTO_WRITTEN: also the 116 MeV autosteer's, not running in
these 90 days). The environment refuses to write these unless its allow_auto_written names
them (the hardware owner's sign-off; user, 2026-12-17: today's devices included).
Not used: the logger's change_fraction (Booster rule): computed on the 1 Hz history, which is
the reading, it counts reading noise (median 0.86 over 316 settings) and flags nearly all;
the Booster table's flag for the shared devices (same artifact). set_days and settings: the
setting log's (ACL setting_log, 30 days) days with a setting and the count; it misses the
autosteer's writes (L:D73TMV: 201 there in 30 days, about 30,000 changes in its history).

Run from the repo root (FNAL network or VPN for the database):
    pixi run python scripts/make_linac_devices.py --adtools <dir> --list-settings  # for logger_ranges.py
    pixi run python scripts/make_linac_devices.py --adtools <dir>
        [--ranges logs/logger_ranges_linac/ranges.csv] [--fetch-db]
"""
import argparse
import os
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from make_mirr_devices import acl, fetch_db, number  # noqa: E402  ACL list, read only
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "plugins"))
from periodic import unwrap  # noqa: E402

OUT = "plugins/environments/01_Linac_Pacsys/devices.csv"
MARGIN, MIN_REL = 0.25, 0.02
DB_MAX_SPAN = 1e6
OFF_REL = 0.2  # as logger_ranges.py: a non-trim setting below this share of its median is "off"
SET_DAYS = 90  # the setting history's window
# auto_written from the history: changed in at least this share of the window's hours (a
# program running most of the time). Untested as a rule, but insensitive: 2026-09-18 to
# 12-17, the autosteer trims L:D72-74TM* changed in 1598-1601 of 2160 hours (about one change
# a minute), the next (L:L7PADJ) in 401, so any share from 0.19 to 0.74 picks the same six.
AUTO_HOURS = 0.5
DB_FLOOR = 0.01  # a setting constant over the window: its margin is at least this share of the DB span
SETLOG_DAYS = 30  # the setting log keeps about 30 days
# Autosteer trims (e-log): the Linac autosteer at the end of the Linac (L:D72-D74); the
# 116 MeV autosteer in the transition section (entry 295050, 2026-04-07: D01, D02, and D04;
# it skips D03). The 400 MeV line's autosteer trims are not named in the e-log: none listed.
AUTO_WRITTEN = {f"L:D{n}TM{p}" for n in ("01", "02", "04", "72", "73", "74") for p in "HV"}
TRIM = re.compile(r"trim|TM[HV]$|TRM[HV]|Q\d[HV]$")  # 0 is a working value: no off state
# Today's hand-set variables and ranges (the environment as of 2026-12-17), kept as they were.
HAND = {
    "L:ATRMHU": (-4.0, 4.0), "L:ATRMVU": (-4.0, 4.0), "L:ATRMHD": (-4.0, 4.0), "L:ATRMVD": (-4.0, 4.0),
    "L:LTRMH": (-4.0, 4.0), "L:LTRMV": (-4.0, 4.0),
    "L:ASOL": (300.0, 500.0), "L:LSOL": (300.0, 500.0),
    "L:BTRMHU": (-4.0, 4.0), "L:BTRMVU": (-4.0, 4.0), "L:BTRMHD": (-4.0, 4.0), "L:BTRMVD": (-4.0, 4.0),
    "L:BSOL": (300.0, 500.0),
    "L:MUQ1": (250.0, 300.0), "L:MUQ2": (225.0, 275.0), "L:MDQ1": (200.0, 250.0), "L:MDQ2": (150.0, 180.0),
    "L:MUQ1H": (-4.0, 4.0), "L:MUQ1V": (-4.0, 4.0), "L:MUQ2H": (-4.0, 4.0), "L:MUQ2V": (-4.0, 4.0),
    "L:MDQ1H": (-4.0, 4.0), "L:MDQ1V": (-4.0, 4.0), "L:MDQ2H": (-4.0, 4.0), "L:MDQ2V": (-4.0, 4.0),
    # 145: widened from 170 on 2026-12-17 (user; logged 151.0-182.7 deg from Dec 1)
    "L:RFQPAH": (145.0, 225.0), "L:RFBPAH": (100.0, 300.0), "L:V5QSET": (-40.0, -30.0),
    # set with L:RFBPAH for the buncher regulator (the environment's TIED; user, 2026-12-17)
    "L:RFBPAN": (100.0, 300.0),
    "L:D72TMH": (-4.5, 4.0), "L:D72TMV": (-4.5, 4.0), "L:D73TMH": (-4.5, 4.0),
    "L:D73TMV": (-4.5, 4.0), "L:D74TMH": (-4.5, 4.0), "L:D74TMV": (-4.5, 4.0),
}
OBSERVABLES_TODAY = [
    "L:TUNRAD", "L:TK1RAD", "L:TK4RAD", "L:D7LMSM", "G:LINEFF",
    "L:ATOR", "L:BTOR", "L:TO1IN", "L:TO3IN", "L:TO5OUT", "L:D7TOR",
    "B:BLMLAM", "B:BLMQ3", "B:BLMS06", "B:BLMS13", "B:BLM125", "B:BOOEFF", "B:BLM011",
    "L:D73VPA", "L:D74VPA", "L:Q2VPA",
    "L:DELM18", "L:D00LM", "L:D0VLM",
    *[f"L:D{m}{k}LM" for m in range(1, 8) for k in range(1, 5)],
    "L:DELM15", "L:DELM13", "L:DELM1", "L:DELM12", "L:DELM11", "L:DELM5", "L:DELM6", "L:DELM7",
    "L:DELM8", "L:DELM2", "L:DELM3", "L:DELM9", "L:DELM4",
]
# Readbacks not in the catalogs (2026-12-17): the RFQ's PLL phase, with and without beam,
# which follows L:RFQPAH (-0.012 V per +1 deg on 2026-12-16), and the buncher's phase monitor
EXTRA_OBSERVABLES = ["L:RFQPHS", "L:RFQPN", "L:RFBMON",
                     # the 400 MeV autosteer's page (L8): positions it holds, its status, its
                     # loss monitors, and the 400 MeV loss sums (e-log 310044's loss plot)
                     "L:D73HPA", "L:D74HPA", "L:Q2HPA", "V:MVAUTO", "G:MVSTAT", "G:MVFILE",
                     "B:BLMV10", "B:BLLAM0",
                     # 400 MeV line loss sums per quad (e-log 292032: "Q16" losses are B:BLQ160),
                     # the other bends' and the debuncher's, and Booster/line efficiencies
                     "B:BLQ20", "B:BLQ30", "B:BLQ40", "B:BLQ50", "B:BLQ70", "B:BLQ100", "B:BLQ160",
                     "B:BLMV20", "B:BLDEB0", "B:BEFF1D", "G:400EFF"]
# Read/set pairs (user, 2026-12-17): {setting: (reading, N, T)}, a variable named
# "READING,SETTING,tolN@T": written to the setting, settled once N successive readings lie
# within T (BasicPacsysInterface). The cavity phase loops (gain L:KnPHGN) drive the measured
# phase L:CnPHAS to the setpoint L:LnPADJ (L:L7PADJ +1.46 deg moved L:C7PHAS +1.5 deg within
# 10 s, 2026-12-10); L:CnPHAS's own setting moved neither (two writes, 2026-12-16), so it is a
# reading here. Tank phases L:VnQSET read on L:VnSQ (L:V5QSET -0.4 deg moved L:V5SQ -0.45,
# 2026-12-01); tank 5 stays a bare setting for the RIL templates. T: the 99th percentile of
# the spread of 3 successive 1 s readings at rest (cavities: two hours of logger data,
# 2026-12-15 and 17; tanks: 45 live reads, 2026-12-17), rounded up to 0.05: untested.
PAIRS = {**{f"L:L{c}PADJ": (f"L:C{c}PHAS", 3, t) for c, t in
            zip("0V1234567D", (0.5, 0.5, 0.3, 0.1, 0.1, 0.1, 0.1, 0.2, 1.0, 1.5))},
         **{f"L:V{n}QSET": (f"L:V{n}SQ", 3, t) for n, t in zip("1234", (0.5, 0.05, 0.1, 0.1))}}
# setting fields of the catalogs' elements that are knobs; others (pid_gain_sp: loop gains,
# ion-source *_sp) are left out
KNOB_FIELDS = {"setpoint", "phase_sp", "gradient_sp", "phase_target_sp", "phase_setpoint_sp"}
NOT_KNOB_CLASSES = {"LinacIonSource"}
DUMP_GROUPS = re.compile(r"_DUMP$")  # the 400 MeV dump line: not on the way to the Booster
PHASE = re.compile(r"phase|PHAS|PADJ|QSET|PAH$", re.I)


def channels(path):
    """[(device, description, field, element class, group)] from an ad-tools elements.py,
    parsed as text: each Channel("NAME", description=...) with the field it is assigned to,
    the constructor it sits in, and the group list (BPMS, QUADS, ...) or attribute it is
    part of; f-string BPM channels are expanded over their name list."""
    text = open(path).read()
    names = {m.group(1): re.findall(r'"([A-Z]:[A-Z0-9_]+)"', m.group(2))
             for m in re.finditer(r"^(_[A-Z_]+NAMES) = \[(.*?)^\]", text, re.M | re.S)}
    out = []
    for m in re.finditer(r"^(_[A-Z_]+) = \[\s*Channel\(f\"\{n\}([A-Z0-9]+)\"(.*?)^\]", text, re.M | re.S):
        base = re.sub(r"_(X|Y|PHASES|INTENSITY)$", "_NAMES", m.group(1))
        field = {"X": "x", "Y": "y", "PHASES": "phase", "INTENSITY": "intensity"}[m.group(1).rsplit("_", 1)[1]]
        out += [(n + m.group(2), f"BPM {n[2:]} {field}", field, "BPM", "BPMS") for n in names.get(base, [])]
    group, attr = "", ""
    stack = []  # open constructors: (class, depth)
    for line in text.splitlines():
        g = re.match(r"^    ([A-Z_][A-Z0-9_]*) = (\[|[A-Za-z]+\()", line)
        if g:
            group = attr = g.group(1)
        for c in re.finditer(r"\b((?:Linac|LTB)[A-Za-z]*)\(", line):
            stack.append(c.group(1))
        for c in re.finditer(r'(?:(\w+)=)?Channel\(\s*"([A-Z][:_][A-Z0-9_]+)"(?:,\s*description="([^"]*)")?', line):
            field, dev, desc = c.group(1) or "", c.group(2), c.group(3) or ""
            out.append((dev[0] + ":" + dev[2:], desc, field, stack[-1] if stack else "", group))
        if line.strip() in ("),", ")") and stack:
            stack.pop()
    # descriptions: a setting channel often has none; take its reading's
    desc = {}
    for d, s, *_ in out:
        desc.setdefault(d, s) if s else None
    return [(d, s or desc.get(d, ""), f, c, g) for d, s, f, c, g in out]


def catalog(adtools):
    rows = []
    for part in ("linac", "ltb"):
        path = os.path.join(adtools, f"adtools/constants/{part}/elements.py")
        # elements listed in a dump group (QUADS_DUMP = [QD3, QD4], ...) are defined as
        # attributes elsewhere in the file: leave those out too
        dump = {n for m in re.finditer(r"^    \w+_DUMP = \[([^\]]*)\]", open(path).read(), re.M)
                for n in re.findall(r"\b([A-Z][A-Z0-9_]*)\b", m.group(1))}
        for dev, desc, field, cls, group in channels(path):
            if DUMP_GROUPS.search(group) or group in dump:
                continue
            knob = field in KNOB_FIELDS and cls not in NOT_KNOB_CLASSES
            kind = re.sub(r"^(Linac|LTB)", "", cls).lower() if cls not in ("", "LinacElement", "LTBElement") \
                else group.lower() or "other"
            rows.append(dict(device=dev, description=desc, role="variable" if knob else "observable",
                             kind=f"{part}:{kind}", source="ad-tools"))
    t = pd.DataFrame(rows)
    # a device named both as a setting and as a reading is a variable
    t["rank"] = (t.role != "variable").astype(int)
    t = t.sort_values("rank", kind="stable").drop_duplicates("device").drop(columns="rank")
    hand = pd.DataFrame([dict(device=d, role="variable", kind="hand", source="hand (environment)")
                         for d in HAND])
    today = pd.DataFrame([dict(device=d, role="observable", kind="today", source="hand (environment)")
                          for d in OBSERVABLES_TODAY]
                         + [dict(device=d, role="observable", kind="readback", source="hand (2026-12-17)")
                            for d in EXTRA_OBSERVABLES])
    t = pd.concat([hand, today, t[~t.device.isin(set(HAND) | set(OBSERVABLES_TODAY) | set(EXTRA_OBSERVABLES))]],
                  ignore_index=True)
    t.loc[t.device.isin(HAND), "role"] = "variable"
    return t.drop_duplicates("device").reset_index(drop=True)


def setting_days(cache, end, days):
    """Settings per device per day from the setting log (ACL setting_log max_count: every
    device set that day, with its count; read only), the days ending before `end`; cached in
    `cache` (day, device, n), days already there not pulled again."""
    have = pd.read_csv(cache) if os.path.exists(cache) else pd.DataFrame(columns=["day", "device", "n"])
    want = [(pd.Timestamp(end) - pd.Timedelta(days=k)).strftime("%d-%b-%Y") for k in range(days, 0, -1)]
    for day in sorted(set(want) - set(have.day), key=pd.Timestamp):
        nxt = (pd.Timestamp(day) + pd.Timedelta(days=1)).strftime("%d-%b-%Y")
        out = acl(f'setting_log/start="{day}"/end="{nxt}"/property=setting/max_count=20000')
        got = [(day, m.group(1), int(m.group(2)))
               for m in re.finditer(r"^(\S+)\s+:\s+(\d+) settings", out, re.M)]
        if not got and "No settings found" not in out:
            raise RuntimeError(f"setting_log {day}: {out[:200]}")
        if len(got) >= 20000:
            raise RuntimeError(f"setting_log {day}: max_count reached")
        have = pd.concat([have, pd.DataFrame(got or [(day, "", 0)], columns=["day", "device", "n"])])
        have.to_csv(cache, index=False)  # saved day by day: an interrupted pull keeps what it read
        print(f"setting log {day}: {len(got)} devices set", flush=True)
    have = have[have.day.isin(want) & (have.device != "")]
    return have.groupby("device").agg(set_days=("day", "nunique"), settings=("n", "sum")), len(want)


def setting_history(devices, cache, end, days):
    """{device: DataFrame(t, value)}: every write over `days` days to `end` from the data logger's
    setting node (ACL logger_get L_NAME, node Sets; read only), plus the value held when the
    window opened (t = window start), cached per device in `cache`. The logger's 1 Hz
    `.SETTING` history (node DevDL) is the READING for Linac devices (L:QPS411 2026-12-17:
    setting 165.9 A, reading and 'logged setting' 176), so ranges come from here."""
    os.makedirs(cache, exist_ok=True)
    t1 = pd.Timestamp(end) - pd.Timedelta(days=days)
    a, b = t1.strftime("%d-%b-%Y"), pd.Timestamp(end).strftime("%d-%b-%Y")
    out = {}
    for d in devices:
        path = os.path.join(cache, d.replace(":", "_") + ".csv")
        if not os.path.exists(path):
            name = d.replace(":", "_", 1)
            rows = []
            prior = acl(f'logger_get/start="{(t1 - pd.Timedelta(days=730)).strftime("%d-%b-%Y")}"/end="{a}"'
                        f'/date_format=utc_seconds/last/max_entries=1 {name}')
            for q in (prior, acl(f'logger_get/start="{a}"/end="{b}"/date_format=utc_seconds {name}')):
                rows += [(float(m.group(1)), float(m.group(2))) for m in
                         re.finditer(r"^\s*(\d{9,}\.\d+)\s+(-?[\d.]+(?:[Ee][+-]?\d+)?)\s*$", q, re.M)]
            h = pd.DataFrame(rows, columns=["t", "value"])
            if len(h) and h.t.iloc[0] < t1.timestamp():  # the value held when the window opened
                h.loc[h.index[0], "t"] = t1.timestamp()
            # value changes only: some settings are logged every 1 or 30 s (nodes Lina4, Lina2),
            # others at each write (Sets); the step function is the same
            h[h.value.diff() != 0].to_csv(path, index=False)
        out[d] = pd.read_csv(path)
    return out


def live_settings(devices, cache):
    """DataFrame indexed by device: value (the setting now), reading (the reading now), t,
    by ACL read_list (read only), cached in `cache`."""
    if not os.path.exists(cache):
        now, got = pd.Timestamp.now(tz="UTC").timestamp(), {"_": {}, ":": {}}
        for prop in "_:":
            for i in range(0, len(devices), 40):
                names = [d.replace(":", prop, 1) for d in devices[i:i + 40]]
                txt = acl("read_list/no_units devices='" + ",".join(names) + "'")
                for m in re.finditer(r"^\s*([A-Z])([_:])([A-Z0-9_]+)(?:\[0\])?\s*=\s*(-?[\d.]+(?:[Ee][+-]?\d+)?)",
                                     txt, re.M):
                    if m.group(2) == prop:
                        got[prop][f"{m.group(1)}:{m.group(3)}"] = float(m.group(4))
        live = pd.DataFrame({"value": pd.Series(got["_"]), "reading": pd.Series(got[":"])})
        live.assign(t=now).rename_axis("device").to_csv(cache)
    return pd.read_csv(cache).set_index("device")


def held_quantiles(h, end, qs, keep=None):
    """Quantiles of a setting's step function: each value weighted by how long it was held
    (to the next write, the last to `end`); `keep(values)` masks the values to use."""
    t = h.t.to_numpy(float)
    w = np.diff(np.append(t, pd.Timestamp(end).timestamp()))
    v = h.value.to_numpy(float)
    m = (w > 0) & (keep(v) if keep else True)
    v, w = v[m], w[m]
    if not len(v):
        return None
    o = np.argsort(v)
    c = np.cumsum(w[o]) / w.sum()
    return [v[o][min(np.searchsorted(c, q), len(v) - 1)] for q in qs]


def build(t, db, rng, booster, setlog, samples, sets=None, end=None, live=None):
    rows = []
    for order, r in t.iterrows():
        d = r.device
        info = db.loc[d] if d in db.index else None
        row = r.to_dict() | {"beam_order": order}
        if info is None:
            row |= {"role": "excluded", "notes": "not listed by the device database: never read or written"}
            rows.append(row)
            continue
        if pd.isna(row.get("description")) or not row.get("description"):  # NaN is truthy
            row["description"] = info["description"]
        row["units"] = info["set_units"] if row["role"] == "variable" else info["rd_units"]
        if row["role"] != "variable":
            rows.append(row)
            continue
        lo_db, hi_db = number(info["db_lo"]), number(info["db_hi"])
        db_ok = lo_db is not None and hi_db is not None and 0 < hi_db - lo_db <= DB_MAX_SPAN
        key = d + ".SETTING"
        r_ok = key in rng.index and rng.loc[key, "days"] > 0
        if PHASE.search(d) and "deg" in str(row.get("units", "")).lower():
            row["period"] = 360.0  # a phase: 0 and 360 deg are the same
        if r_ok:
            q = rng.loc[key].copy()
            sample = os.path.join(samples, key.replace(":", "_") + "_sample.csv.gz")
            if row.get("period") and os.path.exists(sample):  # its current state only
                v = unwrap(pd.read_csv(sample)["value"].to_numpy(float), q["last"], row["period"])
                v = v[np.abs(v - q["last"]) <= row["period"] / 4]
                q["p1"], q["p50"], q["p99"] = np.percentile(v, [1, 50, 99])
            row |= {"logged_p1": q["p1"], "logged_p50": q["p50"], "logged_p99": q["p99"],
                    "logged_last": q["last"], "logged_days": int(q["days"]),
                    "change_days": int(q["change_days"]),
                    "change_fraction": round(float(q["change_fraction"]), 4)}
        h = sets.get(d) if sets else None
        s_ok = h is not None and len(h) > 0
        if s_ok and live is not None and d in live.index:  # the setting now ends the history
            h = pd.concat([h, pd.DataFrame({"t": [live.loc[d, "t"]], "value": [live.loc[d, "value"]]})])
        if s_ok:  # the setting's own history, each value weighted by its hold time
            last, keep = h.value.iloc[-1], None
            start = pd.Timestamp(end).timestamp() - SET_DAYS * 86400
            changes = h.t[(h.t > start) & (h.value.diff() != 0)].to_numpy()
            if row.get("period"):  # its current state: within a quarter period of the setting now
                h = h.assign(value=unwrap(h.value.to_numpy(float), last, row["period"]))
                keep = lambda v, c=last, p=row["period"]: np.abs(v - c) <= p / 4  # noqa: E731
            elif not (TRIM.search(str(row["kind"])) or TRIM.search(d)):  # off states read about 0
                med = held_quantiles(h, end, [0.5])[0]
                keep = lambda v, c=med: np.abs(v) >= OFF_REL * abs(c)  # noqa: E731
            sq = held_quantiles(h, end, [0.01, 0.5, 0.99], keep) or [last] * 3
            hours = len(np.unique((changes // 3600).astype(int)))
            row |= {"set_p1": sq[0], "set_p50": sq[1], "set_p99": sq[2], "set_now": last,
                    "changes": len(changes), "hours_changed": hours}
        row["auto_written"] = d in AUTO_WRITTEN or (s_ok and hours >= AUTO_HOURS * SET_DAYS * 24)
        if r_ok and number(q.get("off_fraction")) is not None:
            row["off_fraction"] = round(float(q["off_fraction"]), 4)
        row["set_days"], row["settings"] = (setlog.loc[d, ["set_days", "settings"]]
                                            if d in setlog.index else (0, 0))
        if d in HAND:
            row |= {"lo": HAND[d][0], "hi": HAND[d][1], "range_source": "hand"}
        elif r_ok:  # the reading's history, shifted onto the setting by today's offset
            now = live.loc[d] if live is not None and d in live.index else None
            off = (now["reading"] - now["value"]) if now is not None and pd.notna(now["reading"]) else 0.0
            if row.get("period"):
                off = unwrap(off, 0.0, row["period"])
            p1, p50, p99 = q["p1"] - off, q["p50"] - off, q["p99"] - off
            if row.get("period") and now is not None:  # onto the setting's branch (L:L0PADJ 0-450)
                k = unwrap(p50, now["value"], row["period"]) - p50
                p1, p50, p99 = p1 + k, p50 + k, p99 + k
            if now is not None:  # the setting now is always inside
                p1, p99 = min(p1, now["value"]), max(p99, now["value"])
            row["offset"] = off
            m = max(MARGIN * (p99 - p1), MIN_REL * abs(p50), DB_FLOOR * (hi_db - lo_db) if db_ok else 0)
            lo, hi = p1 - m, p99 + m
            if db_ok and row.get("period") and not lo_db <= p50 <= hi_db:  # onto its branch
                shift = row["period"] * round(((lo_db + hi_db) / 2 - p50) / row["period"])
                lo, hi = lo + shift, hi + shift
            if db_ok:
                lo, hi = max(lo, lo_db), min(hi, hi_db)
            row |= {"lo": lo, "hi": hi, "range_source": "logged"}
            if now is not None and now["value"] == 0 and not TRIM.search(str(row["kind"])) and not TRIM.search(d):
                row |= {"range_source": "none", "notes": "setting 0 (off): left out"}
        elif d in booster.index and booster.loc[d, "range_source"] in ("logged", "db"):
            row |= {"lo": booster.loc[d, "lo"], "hi": booster.loc[d, "hi"], "range_source": "booster"}
        elif db_ok:
            row |= {"lo": lo_db, "hi": hi_db, "range_source": "db"}
        else:
            row |= {"range_source": "none", "notes": "not logged and no usable DB limits: left out"}
        rows.append(row)
    by = {r["device"]: r for r in rows}
    for setting, (reading, n, tol) in PAIRS.items():
        by[setting] |= {"device": f"{reading},{setting},tol{n}@{tol}",
                        "notes": f"read/set pair: written to {setting}, settled once {n} successive "
                                 f"{reading} readings lie within {tol}"}
        by[reading] |= {"role": "observable", "lo": np.nan, "hi": np.nan, "range_source": np.nan,
                        "auto_written": False, "notes": f"the reading of {setting}'s pair"}
    cols = ["device", "role", "kind", "beam_order", "description", "units", "lo", "hi",
            "range_source", "logged_p1", "logged_p50", "logged_p99", "logged_last",
            "logged_days", "change_days", "change_fraction", "off_fraction", "set_p1", "set_p50",
            "set_p99", "set_now", "changes", "hours_changed", "offset", "set_days", "settings",
            "auto_written", "period", "source", "notes"]
    table = pd.DataFrame(rows).reindex(columns=cols)
    table["auto_written"] = table["auto_written"].fillna(False).astype(bool)
    for c in ("lo", "hi", "logged_p1", "logged_p50", "logged_p99", "logged_last", "set_p1", "set_p50",
              "set_p99", "set_now"):
        table[c] = table[c].map(lambda x: float(f"{x:.6g}") if number(x) is not None else np.nan)
    return table


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--adtools", required=True)
    ap.add_argument("--ranges", default="logs/logger_ranges_linac/ranges.csv")
    ap.add_argument("--booster", default="plugins/environments/03_Booster_Pacsys/devices.csv")
    ap.add_argument("--db-cache", default="logs/linac_db.csv")
    ap.add_argument("--fetch-db", action="store_true", help="refresh the database cache")
    ap.add_argument("--setlog", default="logs/linac_setting_days.csv", help="setting-log cache")
    ap.add_argument("--sets", default="logs/linac_sets", help="setting-history cache (one file a device)")
    ap.add_argument("--setlog-end", default=pd.Timestamp.today().strftime("%Y-%m-%d"),
                    help="the day after the setting log's window (YYYY-MM-DD)")
    ap.add_argument("--list-settings", action="store_true",
                    help="print the variables' .SETTING names, and --period options for the phases")
    a = ap.parse_args()
    t = catalog(a.adtools)
    if a.list_settings:
        v = t[t.role == "variable"].device
        print(" ".join(f"{d}.SETTING" for d in v))
        print(" ".join(f"--period {d}.SETTING=360" for d in v if PHASE.search(d)))
        print(" ".join(f"--off {d}.SETTING" for d, k in zip(v, t[t.role == "variable"].kind)
                       if not TRIM.search(k) and not TRIM.search(d)))
        return
    if a.fetch_db or not os.path.exists(a.db_cache):
        fetch_db(list(t.device)).to_csv(a.db_cache)
    db = pd.read_csv(a.db_cache).set_index("device")
    rng = pd.read_csv(a.ranges).set_index("device") if os.path.exists(a.ranges) else pd.DataFrame(
        columns=["days"])
    booster = pd.read_csv(a.booster).set_index("device")
    setlog, _ = setting_days(a.setlog, a.setlog_end, SETLOG_DAYS)
    knobs = list(t[t.role == "variable"].device)
    sets = setting_history(knobs, a.sets, a.setlog_end, SET_DAYS)
    live = live_settings(knobs, a.sets + "_now.csv")
    table = build(t, db, rng, booster, setlog, os.path.dirname(a.ranges), sets, a.setlog_end, live)
    table.to_csv(OUT, index=False)
    v = table[table.role == "variable"]
    print(f"wrote {OUT}: {len(v)} variables (" + ", ".join(
        f"{k} {n}" for k, n in v.range_source.value_counts().items()) + f"; "
        f"{int(v.auto_written.sum())} auto-written), {(table.role == 'observable').sum()} "
        f"observables, {(table.role == 'excluded').sum()} excluded")


if __name__ == "__main__":
    main()
