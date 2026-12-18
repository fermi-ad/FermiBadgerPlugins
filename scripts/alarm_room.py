"""How far each Linac template variable can move before its readings alarm. Read only
(ACL over HTTP: read and logger_get), on the lab network or VPN.

For each variable of the Linac templates (and the MEBT mults' quads): the alarm limits of
the device that alarms (a read/set pair's reading device, else the device itself; nominal
+- tolerance, or minimum and maximum), the past hour's logged readings (n, min, mean,
max), and the live setting. room = min(min - alarm_lo, alarm_hi - max): a range of +-room
around the setting, moving the readings as much, keeps every reading of that hour inside
the alarm limits. Compare it with the templates' ranges (vrange_limit_options deltas).

Run from the repo root:
    pixi run python scripts/alarm_room.py [--out logs/alarm_room.tsv]
"""
import argparse
import glob
import re
import subprocess

import yaml


def acl(script):
    # acl.pl decodes only these three escapes (see the acl-http notes)
    q = script.replace("%", "%25").replace(" ", "%20").replace('"', "%22")
    return subprocess.run(["curl", "-sg", "-m", "120", f"https://www-bd.fnal.gov/cgi-bin/acl.pl?acl={q}"],
                          capture_output=True, text=True).stdout


def prop(name, char):
    """'L:RFQPAH' with ACNET's property character, e.g. '@' (alarm) or '_' (setting)."""
    return f"{name[0]}{char}{name[2:]}"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default="logs/alarm_room.tsv")
    a = ap.parse_args()
    names = {"L:MDQ1", "L:MDQ2", "L:MUQ1", "L:MUQ2"}  # the mults' members
    for p in glob.glob("tuning_templates/01_Linac_*.yaml") + glob.glob("tuning_templates/development/01_Linac_*.yaml"):
        names |= {v for v in (yaml.safe_load(open(p)).get("vrange_limit_options") or {}) if not v.startswith("mult:")}
    rows = ["name\talarm_lo\talarm_hi\tn\tmin\tmean\tmax\tsetting\troom"]
    for v in sorted(names):
        reading, setting = v.split(",")[:2] if "," in v else (v, v)
        alarm = acl(f"read {prop(reading, '@')}")
        nt = re.search(r"nominal =\s*(\S+)\s+tolerance =\s*(\S+)", alarm)
        mm = re.search(r"minimum =\s*(\S+)\s+maximum =\s*(\S+)", alarm)
        if nt:
            lo, hi = float(nt.group(1)) - abs(float(nt.group(2))), float(nt.group(1)) + abs(float(nt.group(2)))
        elif mm:
            lo, hi = float(mm.group(1)), float(mm.group(2))
        else:
            print(f"{v}: no alarm limits ({alarm.strip()[:80]})")
            continue
        got = acl(f"logger_get/start=past_1hour/nodisplay/num_values=n/minimum=mn/maximum=mx/sum=sm {reading};"
                  "print n ' ' mn ' ' mx ' ' sm").split()
        now = acl(f"read/no_name/no_units {prop(setting, '_')}").split()
        try:
            n, mn, mx, total, s = int(got[0]), float(got[1]), float(got[2]), float(got[3]), float(now[0])
        except (IndexError, ValueError):
            print(f"{v}: no logged readings or setting ({got} {now})")
            continue
        rows.append(f"{v}\t{lo}\t{hi}\t{n}\t{mn}\t{total / n}\t{mx}\t{s}\t{min(mn - lo, hi - mx)}")
    with open(a.out, "w") as f:
        f.write("\n".join(rows) + "\n")
    print(f"wrote {a.out}: {len(rows) - 1} variables")


if __name__ == "__main__":
    main()
