"""BasicPacsysInterface's DPM probe: before a process's first real read, a throwaway read
with growing timeouts (0.1, 0.5, 2 s) finds a DPM server that answers, so the real read
does not wait out its 15 s timeout on a dead one (2026-12-20, gmpsai2: 1 or 2 of the ~10
servers behind acsys-proxy accepted connections but never answered reads).

pacsys.get_many is replaced by a fake: nothing reaches the control network.

Run from the repo root:
    pixi run test dpm_probe
"""
import sys

sys.path.insert(0, "plugins")
import pacsys  # noqa: E402
from pacsys.errors import ReadError  # noqa: E402

import interfaces.BasicPacsysInterface as bpi  # noqa: E402


class Reading:
    def __init__(self, drf):
        self.drf, self.ok, self.value = drf, True, 1.5
        self.facility_code = self.error_code = 0
        self.message = ""


calls = []


def fake_get_many(dead):
    """The first `dead` calls time out (a dead server), as pacsys raises then."""
    def get_many(drfs, timeout=None):
        calls.append((list(drfs), timeout))
        if len(calls) <= dead:
            raise ReadError([], "Request timeout")
        return [Reading(d) for d in drfs]
    return get_many


def fresh(dead):
    bpi._dpm_probed = False
    calls.clear()
    pacsys.get_many = fake_get_many(dead)
    return bpi.Interface()


# A live server: one probe at 0.1 s (immediate form of the first device), then the read.
intf = fresh(dead=0)
assert intf._get_many(["L:MDQ1.SETTING@I", "L:MDQ2.SETTING@I"]) == [1.5, 1.5]
assert calls == [(["L:MDQ1.SETTING@I"], 0.1),
                 (["L:MDQ1.SETTING@I", "L:MDQ2.SETTING@I"], 15.0)], calls
# Later reads in the process: no probe.
intf._get_many(["L:TK4RAD@p,1000"])
assert calls[-1] == (["L:TK4RAD@p,1000"], 15.0) and len(calls) == 3, calls

# Two dead servers: 0.1 and 0.5 s time out, 2 s answers; then the real read.
intf = fresh(dead=2)
assert intf._get_many(["L:TK4RAD@p,1000"]) == [1.5]
assert [t for _, t in calls] == [0.1, 0.5, 2.0, 15.0], calls
assert calls[0][0] == ["L:TK4RAD@I"], "the probe reads immediately, not on an event"

# No answer to any probe: the real read still runs, with its own timeout.
intf = fresh(dead=3)
assert intf._get_many(["G:AMANDA"]) == [1.5]
assert [t for _, t in calls] == [0.1, 0.5, 2.0, 15.0], calls

# The test seam (FakeBackend) is not probed.
intf = fresh(dead=0)
intf._backend_override = type("B", (), {"get_many": lambda self, d, timeout=None: [Reading(x) for x in d]})()
intf._get_many(["G:AMANDA"])
assert calls == [], calls

print("pacsys_dpm_probe_test ok")
