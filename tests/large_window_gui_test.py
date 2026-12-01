"""Offscreen check of badger-1.6.0-mini-large-window.patch and `safe-badger mini -L`: a
tall mini window for stacked screens (the MCR's are three high).

- the launcher drops -L / --large from Badger's arguments and sets FERMIBADGER_LARGE=1;
- the screen stack: the lowest screen (ties: leftmost) and the column above it;
- without the flag the window opens as before (1250 x 790);
- with it, on three stacked 1920 x 1080 screens: the window opens at the lower left of the
  bottom screen (790 tall, or taller if the empty Tuning tab already scrolls), its width
  kept (1250 asked, wider if its content needs it); loaded with the RIL loss-objective
  template (about 1470 px needed), it grows upward until the Tuning tab needs no
  scrolling, its bottom edge and width kept, into the middle screen;
- on a single screen it grows no higher than the screen's top (the tab scrolls);
- a docs window opens beside the main window, as tall, narrowed to the room there; a
  later show keeps where the user moved it.

The operations RIL template, every device read mid-range from a pacsys FakeBackend
(nothing reaches ACNET); screens injected (the offscreen platform has one 800 x 600).

Run from the repo root:
    pixi run python tests/large_window_gui_test.py
"""
TEMPLATE = "tuning_templates/01_Linac_LossObjective_RIL_tuning.yaml"


def stop_workers():
    """Badger pre-spawns a run worker; left alive, it holds the output pipe open."""
    import multiprocessing
    for child in multiprocessing.active_children():
        child.terminate()
        child.join()


def check_launcher():
    import os
    import tempfile
    from pathlib import Path

    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import safe_badger
    seen = []
    safe_badger._setup_logging = safe_badger._check_kerberos = safe_badger._flag_stale = lambda: None
    safe_badger.snapshot.SNAP_DIR = Path(tempfile.mkdtemp())
    safe_badger.supervise = lambda cmd, path: seen.append(cmd) or 0
    os.environ.pop("FERMIBADGER_LARGE", None)
    safe_badger.main(["mini", "-t", "x.yaml"])
    assert "FERMIBADGER_LARGE" not in os.environ and seen[-1][-2:] == ["-t", "x.yaml"], seen
    safe_badger.main(["mini", "-L", "-t", "x.yaml"])
    assert os.environ.pop("FERMIBADGER_LARGE") == "1", "flag not set"
    assert "-L" not in seen[-1] and seen[-1][-2:] == ["-t", "x.yaml"], seen[-1]
    safe_badger.main(["mini", "--large"])
    assert os.environ.pop("FERMIBADGER_LARGE") == "1" and "--large" not in seen[-1], seen[-1]


def main():
    import importlib
    import os
    import sys
    import tempfile
    from pathlib import Path

    check_launcher()

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["FERMIBADGER_SNAPSHOT"] = str(Path(tempfile.mkdtemp()) / "snap.json")
    os.environ.pop("FERMIBADGER_LAUNCHER_PID", None)

    import pacsys
    from pacsys.testing import FakeBackend
    from PyQt5.QtCore import QRect
    from PyQt5.QtWidgets import QApplication, QMessageBox

    import badger.gui.mini  # noqa: F401  Badger's Qt options before the QApplication
    app = QApplication.instance() or QApplication([])
    from badger.settings import init_settings

    init_settings("config.local.yaml")
    from badger.gui.components import large_window
    from badger.gui.mini.windows.main_window import BadgerMiniWindow

    sys.path.insert(0, "plugins")
    env = importlib.import_module("environments.01_Linac_RIL_tuning_Pacsys").Environment
    fb = FakeBackend()
    for d, (lo, hi) in env.variables.items():
        for drf in ((d,) if d.endswith(".READING") else (d, f"{d}.READING", f"{d}.SETTING")):
            fb.set_reading(drf, (lo + hi) / 2)
    for d in env.observables:
        if ":" in d:
            fb.set_reading(d, 0.01)
    pacsys.get_many = fb.get_many

    def fail(_parent, title, text, *a, **k):
        raise AssertionError(f"{title}: {text}")

    QMessageBox.critical = QMessageBox.warning = staticmethod(fail)

    def settle():
        for _ in range(10):
            app.processEvents()

    # the stack: three high at x 0, a fourth screen right of the middle one
    three = [QRect(0, 0, 1920, 1080), QRect(0, 1080, 1920, 1080), QRect(0, 2160, 1920, 1080)]
    bottom, column = large_window.stack(three + [QRect(1920, 1080, 1920, 1080)])
    assert bottom == three[2] and column == QRect(0, 0, 1920, 3240), (bottom, column)
    bottom, _ = large_window.stack([QRect(1920, 0, 1920, 1080), QRect(0, 0, 1920, 1080)])
    assert bottom.left() == 0, bottom

    # off: as before
    os.environ.pop("FERMIBADGER_LARGE", None)
    w = BadgerMiniWindow()
    w.show()
    settle()
    width = w.width()  # 1250 asked; the content's minimum width can make it wider
    assert w.height() == 790 and width >= 1250, w.geometry()
    w.close()

    def tall(screens):
        large_window.screen_rects = lambda: screens
        w = BadgerMiniWindow()
        w.show()
        settle()
        g = w.geometry()
        assert w.frameGeometry().left() == 0, w.frameGeometry()
        assert (g.bottom(), g.width()) == (screens[-1].bottom(), width) and g.height() >= 790, g
        editor = w.home_page.routine_editor
        editor.load_template_yaml(False, template_path=TEMPLATE)
        settle()
        return w, editor

    os.environ["FERMIBADGER_LARGE"] = "1"
    w, editor = tall(three)
    g, area = w.geometry(), editor.tabs.widget(1)
    content, view = area.widget().sizeHint().height(), area.viewport().height()
    assert view >= content, (view, content)  # no scrolling
    assert g.bottom() == 3239 and g.width() == width and 1080 < g.height() < 3240, g
    print(f"three screens: window {g.height()} px tall (bottom at {g.bottom()}), "
          f"Tuning tab {content} px shown in {view}")

    docs = editor.window_env_docs
    docs.show()
    settle()
    d = docs.geometry()
    room = 1920 - (w.frameGeometry().right() + 1)
    assert d.left() == w.frameGeometry().right() + 1 and d.width() == min(640, room), (d, w.frameGeometry())
    assert (d.top(), d.height()) == (g.top(), g.height()), (d, g)
    docs.hide()
    docs.move(100, 100)
    docs.show()
    settle()
    assert (docs.x(), docs.y()) == (100, 100), docs.geometry()
    docs.close()
    w.close()

    one = [QRect(0, 0, 1920, 1080)]
    w, editor = tall(one)
    g = w.geometry()
    assert w.frameGeometry().top() >= 0 and g.bottom() == 1079 and g.width() == width, (w.frameGeometry(), g)
    w.close()
    print("LARGE WINDOW GUI TEST PASSED")


if __name__ == "__main__":
    try:
        main()
    finally:
        stop_workers()
