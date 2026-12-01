"""Offscreen check of badger-1.6.0-mini-large-window.patch and `safe-badger mini -L`: a
tall mini window for stacked screens (the MCR's are three high).

- the launcher drops -L / --large from Badger's arguments and sets FERMIBADGER_LARGE=1;
- the bottom screen: the lowest (ties: leftmost);
- without the flag the window opens as before (1250 x 790);
- with it, on three stacked 1920 x 1080 screens: the window opens at the lower left of the
  bottom screen (790 tall, or taller if the empty Tuning tab already scrolls), its width
  kept (1250 asked, wider if its content needs it); loaded with the RIL loss-objective
  template (about 1470 px needed), it grows upward, its bottom edge and width kept, to
  85 % of the bottom screen's height (918 px) and no more: the tab scrolls;
- on a 2160-px screen, the cap is not reached: it grows until the tab needs no scrolling;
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

    # the bottom screen: three high at x 0, a fourth right of the middle one; ties leftmost
    three = [QRect(0, 0, 1920, 1080), QRect(0, 1080, 1920, 1080), QRect(0, 2160, 1920, 1080)]
    assert large_window.bottom_screen(three + [QRect(1920, 1080, 1920, 1080)]) == three[2]
    assert large_window.bottom_screen([QRect(1920, 0, 1920, 1080), QRect(0, 0, 1920, 1080)]).left() == 0
    cap = int(large_window.MAX_SCREEN_FRACTION * 1080)  # 918 px, frame included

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

    def shown(editor):
        area = editor.tabs.widget(1)
        return area.widget().sizeHint().height(), area.viewport().height()

    os.environ["FERMIBADGER_LARGE"] = "1"
    w, editor = tall(three)
    g, (content, view) = w.geometry(), shown(editor)
    assert view < content, (view, content)  # the template needs more than the cap: it scrolls
    assert w.frameGeometry().height() == cap and g.bottom() == 3239 and g.width() == width, g
    print(f"1080-px screens: window {w.frameGeometry().height()} px tall, capped "
          f"(bottom at {g.bottom()}); Tuning tab {content} px, {view} shown")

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

    tall_screen = [QRect(0, 0, 3840, 2160)]  # room under the cap: grows only as needed
    w, editor = tall(tall_screen)
    g, (content, view) = w.geometry(), shown(editor)
    assert view >= content, (view, content)  # no scrolling
    assert w.frameGeometry().height() < int(large_window.MAX_SCREEN_FRACTION * 2160), w.frameGeometry()
    assert g.bottom() == 2159 and g.width() == width, g
    print(f"2160-px screen: window {w.frameGeometry().height()} px tall, Tuning tab "
          f"{content} px all shown")
    w.close()
    print("LARGE WINDOW GUI TEST PASSED")


if __name__ == "__main__":
    try:
        main()
    finally:
        stop_workers()
