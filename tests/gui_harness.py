"""Setup shared by the offscreen GUI tests (tests/*_gui_test.py).

    from gui_harness import fake_acnet, mid_range, start_gui, stop_workers
    app = start_gui()                                # before importing Badger's windows
    fb = fake_acnet(mid_range("01_Linac_Pacsys"))    # pacsys reads now come from fb
    ...
    stop_workers()                                   # else the run worker keeps the test alive
"""
import importlib
import multiprocessing
import os
import sys
import tempfile
from pathlib import Path


def start_gui():
    """Qt offscreen, Badger's settings from config.local.yaml, and a session snapshot file
    of the test's own (never the user's). Returns the QApplication."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["FERMIBADGER_SNAPSHOT"] = str(Path(tempfile.mkdtemp()) / "snap.json")
    os.environ.pop("FERMIBADGER_LAUNCHER_PID", None)
    import badger.gui.mini  # noqa: F401  Badger's Qt options, which must come before the QApplication
    from PyQt5.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from badger.settings import init_settings
    init_settings("config.local.yaml")
    return app


def stop_workers():
    """Badger pre-spawns a run worker; left alive, it holds the output pipe open."""
    for child in multiprocessing.active_children():
        child.terminate()
        child.join()


def seed(fb, name, value):
    """Give a variable's devices a value in the FakeBackend: both devices of a read/set pair
    'READ,SET,tolN@T', a '.READING' name itself, a plain device its reading and setting."""
    if "," in name:
        read, setting = name.split(",")[:2]
        drfs = (read, f"{setting}.SETTING")
    elif name.endswith(".READING"):
        drfs = (name,)
    else:
        drfs = (name, f"{name}.READING", f"{name}.SETTING")
    for drf in drfs:
        fb.set_reading(drf, value)


def fake_acnet(values):
    """Route pacsys reads to a new FakeBackend holding values ({name: value}); returns it."""
    import pacsys
    from pacsys.testing import FakeBackend
    fb = FakeBackend()
    for name, value in values.items():
        seed(fb, name, value)
    pacsys.get_many = fb.get_many
    return fb


def mid_range(env_name, observables=None):
    """{variable: the middle of its hard limits} for every variable of the environment, and,
    given a value, {observable: that value} for every device observable (names with ':')."""
    sys.path.insert(0, "plugins")
    env = importlib.import_module(f"environments.{env_name}").Environment
    values = {d: (lo + hi) / 2 for d, (lo, hi) in env.variables.items()}
    if observables is not None:
        values |= {d: observables for d in env.observables if ":" in d and d not in values}
    return values
