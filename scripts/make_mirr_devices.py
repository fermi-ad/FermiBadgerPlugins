"""Build the device tables of the Main Injector and Recycler environments,
plugins/environments/06_MIRR_MainInjector_Pacsys/devices.csv and
06_MIRR_Recycler_Pacsys/devices.csv: every device a tuning template may use, its role,
and, for variables, its hard limits and where they came from.

Inputs, all read only:
  device names    fermi-ad/ad-lattices (internal), its device atlas: each ring's
                  correctors, BPMs, and toroid, in beam order (tools/devicegraph.py
                  devices --section main-injector | recycler). Only names, kinds, and
                  descriptions are copied: the lattice itself is not public.
  readings        a short list of each ring's intensity, efficiency, and loss-sum
                  devices (EXTRA_OBSERVABLES), found by an ACNET device-name search;
                  the atlas has no loss monitors or DCCTs.
  database        each device's description, units, and setting limits, from ACL's
                  `list` over HTTP (cached in --db-cache).
  data logger     90 days of each corrector's .SETTING (scripts/logger_ranges.py); for a
                  setting that read returns nothing (most Main Injector correctors: the
                  logger keeps them only on its "Sets" node, one entry per change), the
                  change history from ACL's logger_get on that node (cached in
                  --sets-cache), its quantiles weighted by how long each value was held.

Roles: correctors are variables (scalar settings); BPMs, toroids, and the extras are
observables; a device the database does not list is excluded (kept in the table, never
used). Hard limits of a variable, as for the Booster (scripts/make_booster_devices.py;
untested choices, for review by the machine experts):
  logged  p1 to p99 over the span, widened on each side by MARGIN x that span (at least
          MIN_REL x |median|, and at least MIN_DB x the database span: 71 Main Injector
          correctors held element 0 at zero all 90 days), within the database's limits
  db      not logged: the database's setting limits (the full supply range, not an
          operating range; templates must use windows around the current values)
  none    neither: left out
auto_written: the setting was set (the "Sets" node's record of actual writes) on more
than AUTO_DAYS of the span's days: a regular second writer. Not the Booster's rule (a
logged value changing on more than 10 % of readings): here the logged .SETTING jitters at
the DAC's last bits on most readings, which would flag every corrector. In Sep-Nov 2026
none qualified: correctors were set on 4-5 days of 90 (at most 23), mostly once a day,
with scripted bursts of hundreds of sets on 8-12 days. AUTO_DAYS is an untested choice.
ramp_table: every corrector's setting is a 128-element table, of which Badger reads and
writes element 0 only (a bare .SETTING). In the Recycler only element 0 is used (a DC
value); in the Main Injector the table is a ramp, and writing element 0 alone changes
only its first entry. A setting with any later element nonzero is marked (read with
pacsys, read only).
The environment refuses to write an auto_written or ramp_table setting unless its
allow_guarded parameter names it (the hardware owner's sign-off).

Run from the repo root (FNAL network or VPN for --fetch-db):
    pixi run python scripts/make_mirr_devices.py --atlas ~/Development/ad-lattices
        --ranges logs/logger_ranges_mirr/ranges.csv [--db-cache logs/mirr_db.csv]
"""
import argparse
import json
import os
import subprocess
import urllib.request

import numpy as np
import pandas as pd

MARGIN, MIN_REL, MIN_DB, AUTO_DAYS, DB_MAX_SPAN = 0.25, 0.02, 0.005, 0.5, 1e6
RINGS = {  # section in the atlas: environment folder
    "main-injector": "06_MIRR_MainInjector_Pacsys",
    "recycler": "06_MIRR_Recycler_Pacsys",
}
EXTRA_OBSERVABLES = {
    "main-injector": ["I:BEAM", "I:IBEAMB", "I:EFF2X", "I:COLEFF", "I:LMSUM", "I:LMRING",
                      "I:LMCOLL"],
    "recycler": ["R:BEAM", "R:BEAMS", "R:EFF", "R:TRNEFF", "R:LMSUM", "R:LMRING", "R:LMCOLL"],
}
ACL_URL = "https://www-bd.fnal.gov/cgi-bin/acl.pl?acl="


def acl(command):
    q = command.replace("%", "%25").replace(" ", "%20").replace('"', "%22")
    with urllib.request.urlopen(ACL_URL + q, timeout=120) as r:
        return r.read().decode(errors="replace")


def fetch_db(devices, batch=40):
    """{device: description, units, db_lo, db_hi} from the device database (read only);
    a device ACL does not list is left out."""
    fmt = "%nm|%tx|%set_units|%db_min_setting|%db_max_setting|%rd_units"
    rows = []
    for i in range(0, len(devices), batch):
        names = ",".join(devices[i:i + batch])
        for line in acl(f"list/compressed devices='{names}' '{fmt}'").splitlines():
            f = [x.strip() for x in line.split("|")]
            if len(f) == 6 and ":" in f[0]:
                rows.append(dict(zip(["device", "description", "set_units", "db_lo", "db_hi",
                                      "rd_units"], f)))
    return pd.DataFrame(rows).drop_duplicates("device").set_index("device")


def ramp_tables(devices):
    """{device: True if any of its setting's elements 1-127 is nonzero}, read only."""
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from logger_noise import guarded_get_many  # pacsys with every write call disabled
    readings = guarded_get_many()([f"{d}.SETTING[1:127]@I" for d in devices], timeout=120)
    return {d: bool(np.any(np.asarray(r.value, float) != 0)) for d, r in zip(devices, readings)
            if getattr(r, "ok", False)}


def sets_history(device, start, end):
    """[(epoch s, value)]: every logged change of a setting over the span, from the
    logger's "Sets" node (ACL logger_get, read only); element 0 of an array setting."""
    out = acl(f'logger_get/start="{start}"/end="{end}"/date_format=utc_seconds/'
              f'ignore_db_format {device.replace(":", "_", 1)}')
    rows = []
    for line in out.splitlines():
        f = line.split()
        if len(f) == 2:
            try:
                rows.append((float(f[0]), float(f[1])))
            except ValueError:
                pass
    return rows


def held_quantiles(rows, end_s, start_s):
    """Time-weighted p1, p50, p99, last of a step history (each value held until the next
    change; the span's end closes the last), and the days on which it changed."""
    rows = sorted(r for r in rows if r[0] >= start_s)
    if not rows:
        return None
    t = np.array([r[0] for r in rows] + [end_s])
    v = np.array([r[1] for r in rows])
    w = np.diff(t)
    order = np.argsort(v)
    cw = np.cumsum(w[order]) / w.sum()
    q = [float(v[order][np.searchsorted(cw, p)]) for p in (0.01, 0.5, 0.99)]
    days = len({int(x // 86400) for x in t[:-1]})
    return {"p1": q[0], "p50": q[1], "p99": q[2], "last": float(v[-1]), "change_days": days,
            "days": int(round((end_s - start_s) / 86400)), "change_fraction": np.nan}


def atlas(path, section):
    out = subprocess.run(["pixi", "run", "--manifest-path", os.path.join(path, "pixi.toml"),
                          "python", os.path.join(path, "tools/devicegraph.py"), "--json",
                          "devices", "--section", section],
                         capture_output=True, text=True, check=True, cwd=path).stdout
    return json.loads(out)


def number(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if np.isfinite(x) else None


def build(section, devices, db, rng, ramps, sets):
    rows = []
    for order, d in enumerate(devices):
        info = db.loc[d["device"]] if d["device"] in db.index else None
        row = {"device": d["device"], "role": "variable" if d["kind"].startswith("corr") else "observable",
               "kind": d["kind"], "beam_order": order, "source": d.get("source", "ad-lattices"),
               "description": d.get("description") or (info["description"] if info is not None else "")}
        if info is None:  # e.g. 192 Recycler BPM names the database marks obsolete (2026-11-30)
            row |= {"role": "excluded", "notes": "not in the device database (obsolete or "
                    "never defined): never read or written"}
            rows.append(row)
            continue
        row["units"] = info["set_units"] if row["role"] == "variable" else info["rd_units"]
        if row["role"] == "variable":
            row["ramp_table"] = ramps.get(d["device"], True)  # unread: assume a ramp (safe side)
            st = sets.get(d["device"], {})
            row |= {"sets_days": st.get("days", 0), "sets_max_day": st.get("max_day", 0),
                    "auto_written": st.get("days", 0) > AUTO_DAYS * st.get("span_days", 90)}
            lo_db, hi_db = number(info["db_lo"]), number(info["db_hi"])
            db_ok = lo_db is not None and hi_db is not None and 0 < hi_db - lo_db <= DB_MAX_SPAN
            key = d["device"] + ".SETTING"
            if key in rng.index and rng.loc[key, "days"] > 0:
                r = rng.loc[key]
                m = max(MARGIN * (r["p99"] - r["p1"]), MIN_REL * abs(r["p50"]),
                        MIN_DB * (hi_db - lo_db) if db_ok else 1e-6)
                lo, hi = r["p1"] - m, r["p99"] + m
                if db_ok:
                    lo, hi = max(lo, lo_db), min(hi, hi_db)
                row |= {"lo": lo, "hi": hi, "range_source": "logged", "logged_p1": r["p1"],
                        "logged_p50": r["p50"], "logged_p99": r["p99"], "logged_last": r["last"],
                        "logged_days": int(r["days"]), "change_days": int(r["change_days"]),
                        "change_fraction": round(float(r["change_fraction"]), 4)}
            elif db_ok:
                row |= {"lo": lo_db, "hi": hi_db, "range_source": "db"}
            else:
                row |= {"range_source": "none", "notes": "not logged and no usable DB limits"}
        rows.append(row)
    table = pd.DataFrame(rows)
    table["auto_written"] = table["auto_written"].fillna(False).astype(bool)
    for c in ("lo", "hi", "logged_p1", "logged_p50", "logged_p99", "logged_last"):
        if c in table:
            table[c] = table[c].map(lambda x: float(f"{x:.6g}") if number(x) is not None else np.nan)
    cols = ["device", "role", "kind", "beam_order", "description", "units", "lo", "hi",
            "range_source", "logged_p1", "logged_p50", "logged_p99", "logged_last",
            "logged_days", "change_days", "change_fraction", "sets_days", "sets_max_day",
            "auto_written", "ramp_table", "source", "notes"]
    return table.reindex(columns=cols)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--atlas", default=os.path.expanduser("~/Development/ad-lattices"))
    ap.add_argument("--ranges", default="logs/logger_ranges_mirr/ranges.csv")
    ap.add_argument("--db-cache", default="logs/mirr_db.csv")
    ap.add_argument("--fetch-db", action="store_true", help="refresh the database cache")
    ap.add_argument("--ramp-cache", default="logs/mirr_ramp_tables.csv")
    ap.add_argument("--sets-cache", default="logs/mirr_sets_history.csv")
    ap.add_argument("--start", default="01-Sep-2026", help="span start for the Sets history")
    ap.add_argument("--end", default="30-Nov-2026", help="span end for the Sets history")
    a = ap.parse_args()
    rng = pd.read_csv(a.ranges).set_index("device")
    found = {s: atlas(a.atlas, s) for s in RINGS}
    for s, extras in EXTRA_OBSERVABLES.items():
        found[s] += [{"device": d, "kind": "intensity/efficiency/loss", "source": "device search"}
                     for d in extras]
    if a.fetch_db or not os.path.exists(a.db_cache):
        fetch_db([d["device"] for v in found.values() for d in v]).to_csv(a.db_cache)
    db = pd.read_csv(a.db_cache).set_index("device")
    if a.fetch_db or not os.path.exists(a.ramp_cache):
        corr = [d["device"] for v in found.values() for d in v if d["kind"].startswith("corr")]
        pd.Series(ramp_tables(corr), name="ramp_table").rename_axis("device").to_csv(a.ramp_cache)
    ramps = pd.read_csv(a.ramp_cache).set_index("device")["ramp_table"].to_dict()
    # settings the bare logger read missed: their change history from the Sets node
    corr = [d["device"] for v in found.values() for d in v if d["kind"].startswith("corr")]
    missing = [d for d in corr if not (f"{d}.SETTING" in rng.index and rng.loc[f"{d}.SETTING", "days"] > 0)]
    if a.fetch_db or not os.path.exists(a.sets_cache):  # every corrector: who writes it, how often
        rows = [(d, t, v) for d in corr for t, v in sets_history(d, a.start, a.end)]
        pd.DataFrame(rows, columns=["device", "t", "value"]).to_csv(a.sets_cache, index=False)
    import datetime as dt
    span = [dt.datetime.strptime(x, "%d-%b-%Y").timestamp() for x in (a.start, a.end)]
    hist = pd.read_csv(a.sets_cache)
    hist["day"] = (hist.t // 86400).astype(int)
    sets = {d: {"days": g.day.nunique(), "max_day": int(g.groupby("day").size().max()),
                "span_days": round((span[1] - span[0]) / 86400)} for d, g in hist.groupby("device")}
    for d, g in hist.groupby("device"):
        q = held_quantiles(list(zip(g.t, g.value)), span[1], span[0]) if d in missing else None
        if q:
            rng.loc[f"{d}.SETTING", list(q)] = list(q.values())
    for section, folder in RINGS.items():
        out = f"plugins/environments/{folder}/devices.csv"
        os.makedirs(os.path.dirname(out), exist_ok=True)
        t = build(section, found[section], db, rng, ramps, sets)
        t.to_csv(out, index=False)
        v = t[t.role == "variable"]
        print(f"wrote {out}: {len(v)} variables ({(v.range_source == 'logged').sum()} logged, "
              f"{(v.range_source == 'db').sum()} DB limits, {(v.range_source == 'none').sum()} "
              f"left out; {int(v.auto_written.sum())} auto-written, "
              f"{int(v.ramp_table.astype(bool).sum())} ramp tables), "
              f"{(t.role == 'observable').sum()} observables, "
              f"{(t.role == 'excluded').sum()} excluded (not in the database)")


if __name__ == "__main__":
    main()
