"""Run the test suite: each test in its own process, several at once. Prints each result
with its time as it finishes, then the failures' output; exits 1 if any failed.

    pixi run test               # every tests/*_test.py
    pixi run test VA_ gui       # only those whose names contain VA_ or gui
    pixi run test -j 1          # one at a time

Tests that share files are not run beside each other:
- First, alone: new_env_test adds an environment and a template to the real trees,
  which the lint and smoke tests read; VA_load_caches_test deletes and edits the
  Delivery Ring lattice's verified-rewrite stamp, which any process loading that
  lattice rewrites.
- One after another, in one lane beside the others: the other VA_ tests (they share the
  lattices' cache files) and worker_stops_without_gui_test (it times a run by the wall
  clock).
"""
import argparse
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# Two math threads per test: torch and BLAS otherwise each take every core, and four such
# processes at once slow one another (and time-limited optimizers then stop short).
ENV = {**os.environ, "OMP_NUM_THREADS": "2", "MKL_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "2"}
ALONE = {"new_env_test.py", "VA_load_caches_test.py"}


def one_lane(name):
    return name.startswith("VA_") or name == "worker_stops_without_gui_test.py"


def run(path):
    t0 = time.monotonic()
    p = subprocess.run([sys.executable, str(path)], cwd=REPO, env=ENV, capture_output=True, text=True)
    ok = p.returncode == 0
    print(f"{'PASS' if ok else 'FAIL'} {time.monotonic() - t0:5.1f} s  {path.name}", flush=True)
    return path.name, ok, p.stdout + p.stderr


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("names", nargs="*", help="run only tests whose file names contain one of these")
    ap.add_argument("-j", type=int, default=4, help="tests at once (default 4)")
    a = ap.parse_args()
    tests = sorted((REPO / "tests").glob("*_test.py"))
    if a.names:
        tests = [t for t in tests if any(n in t.name for n in a.names)]
    t0 = time.monotonic()
    results = [run(t) for t in tests if t.name in ALONE]
    lane = [t for t in tests if t.name not in ALONE and one_lane(t.name)]
    rest = [t for t in tests if t.name not in ALONE and not one_lane(t.name)]
    with ThreadPoolExecutor(max(a.j, 1)) as pool:  # the lane holds one of the j workers
        lane_results = pool.submit(lambda: [run(t) for t in lane])
        results += list(pool.map(run, rest)) + lane_results.result()
    failed = [(name, out) for name, ok, out in results if not ok]
    for name, out in failed:
        print(f"\n===== FAIL {name} (last 30 lines)\n" + "\n".join(out.splitlines()[-30:]))
    print(f"\npass {len(results) - len(failed)} of {len(results)} in {time.monotonic() - t0:.0f} s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
