"""BasicPacsysInterface and silent DPM servers (2026-12-20, gmpsai2: 2 of the 13
servers behind acsys-proxy accepted connections but never answered reads).
Reads: before a process's first real read, a throwaway read with growing timeouts (0.1,
0.5, 2 s) finds a server that answers, so the real read does not wait out its 15 s.
Writes: a write gets 1 s; if every device timed out, it is sent again with 15 s.

pacsys.get_many and the write backend are fakes: nothing reaches the control network.

Run from the repo root:
    pixi run test dpm_probe
"""
import sys

sys.path.insert(0, "plugins")
import pacsys  # noqa: E402
from pacsys.acnet.errors import ERR_TIMEOUT  # noqa: E402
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


class Writer:
    """A write backend whose first `dead` writes time out on every device, as pacsys
    reports a silent server (error -6 per device)."""
    def __init__(self, dead):
        self.dead, self.writes = dead, []

    def write_many(self, settings, timeout=None):
        self.writes.append((list(settings), timeout))
        code = ERR_TIMEOUT if len(self.writes) <= self.dead else 0
        return [type("R", (), {"error_code": code, "ok": code == 0, "message": ""})()
                for _ in settings]


S = [("L:MDQ1.SETTING", 1.0), ("L:MDQ2.SETTING", 2.0)]
w = Writer(dead=0)  # a live server: one write, 1 s
assert all(r.ok for r in bpi.write_with_retry(w, S, 15.0))
assert w.writes == [(S, 1.0)], w.writes
w = Writer(dead=1)  # silent server: sent again, with the full timeout
assert all(r.ok for r in bpi.write_with_retry(w, S, 15.0))
assert w.writes == [(S, 1.0), (S, 15.0)], w.writes
w = Writer(dead=2)  # still no answer: the timeouts come back, no third try
assert not any(r.ok for r in bpi.write_with_retry(w, S, 15.0)) and len(w.writes) == 2


class PartWriter(Writer):  # one device answered: an answer, not a silent server
    def write_many(self, settings, timeout=None):
        self.writes.append((list(settings), timeout))
        return [type("R", (), {"error_code": c, "ok": c == 0, "message": ""})() for c in (0, ERR_TIMEOUT)]


w = PartWriter(dead=0)
bpi.write_with_retry(w, S, 15.0)
assert len(w.writes) == 1, w.writes

# Through set_values, on the test seam: the retry is used for real writes.
intf = fresh(dead=0)
intf._backend_override = Writer(dead=1)
intf._backend_override.get_many = lambda d, timeout=None: [Reading(x) for x in d]
intf.set_values({"L:MDQ1": 1.0}, "testrole")
assert [t for _, t in intf._backend_override.writes] == [1.0, 15.0], intf._backend_override.writes

print("pacsys_dpm_probe_test ok")
