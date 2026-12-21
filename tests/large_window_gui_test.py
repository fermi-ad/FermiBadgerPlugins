"""Offscreen check of badger-1.6.0-mini-large-window.patch and `safe-badger mini -L`: a
tall mini window for stacked screens (the MCR's are three high).

- the launcher drops -L / --large from Badger's arguments and sets FERMIBADGER_LARGE=1;
- the bottom screen: the lowest (ties: leftmost);
- without the flag the window opens as before (1250 x 790);
- with it, on three stacked 1920 x 1080 screens: the window opens at the lower left of the
  bottom screen, its contents 85 % of the screen's height (918 px; the title bar on top), its width kept (1250 asked, wider if its
  content needs it), and keeps that size: loading the RIL loss-objective template (about
  1470 px needed) does not resize it; the tab scrolls (the window grew until 2026-12-21);
- on a 2160-px screen: 85 % of it (1836 px), the whole template shown;
- a docs window opens beside the main window, as tall, narrowed to the room there; a
  later show keeps where the user moved it;
- any other window opening off the bottom monitor (at the top of the stack, or centered
  on it, as the BO viewer did on the MCR) moves over the main window, on the bottom
  monitor; a dialog already there and a menu stay put;
- one tall screen for three monitors (how Qt saw the MCR's) splits into its rows by shape;
  FERMIBADGER_SCREEN_ROWS overrides.

The operations RIL template, every device read mid-range from a pacsys FakeBackend
(nothing reaches ACNET); screens injected (the offscreen platform has one 800 x 600).

Run from the repo root:
    pixi run python tests/large_window_gui_test.py
"""
from gui_harness import fake_acnet, mid_range, start_gui, stop_workers
TEMPLATE = "tuning_templates/01_Linac_RIL_MinTK4RAD.yaml"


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
    import os
    import sys

    check_launcher()

    app = start_gui()  # noqa: F841

    from PyQt5.QtCore import QPoint, QRect, Qt
    from PyQt5.QtWidgets import QDialog, QMenu, QMessageBox, QWidget


    from badger.gui.components import large_window
    from badger.gui.mini.windows.main_window import BadgerMiniWindow

    sys.path.insert(0, "plugins")
    fake_acnet(mid_range("01_Linac_Pacsys", observables=0.01))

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
    cap = int(large_window.MAX_SCREEN_FRACTION * 1080)  # 918 px of contents; the title bar on top

    # one tall screen for three monitors (the MCR, as Qt sees it): split by its shape; a
    # top panel cut from the top monitor only; FERMIBADGER_SCREEN_ROWS overrides
    split = large_window.monitors(QRect(0, 0, 2560, 4320), QRect(0, 30, 2560, 4290))
    assert [r.getRect() for r in split] == [(0, 30, 2560, 1410), (0, 1440, 2560, 1440), (0, 2880, 2560, 1440)], split
    assert len(large_window.monitors(QRect(0, 0, 1920, 1080), QRect(0, 0, 1920, 1080))) == 1
    assert len(large_window.monitors(QRect(0, 0, 1920, 1200), QRect(0, 0, 1920, 1200))) == 1  # 16:10
    assert len(large_window.monitors(QRect(0, 0, 1920, 3600), QRect(0, 0, 1920, 3600))) == 3  # 3 x 16:10
    os.environ["FERMIBADGER_SCREEN_ROWS"] = "2"
    assert len(large_window.monitors(QRect(0, 0, 2560, 4320), QRect(0, 0, 2560, 4320))) == 2
    del os.environ["FERMIBADGER_SCREEN_ROWS"]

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
        cap = int(large_window.MAX_SCREEN_FRACTION * screens[-1].height())
        assert (g.bottom(), g.width(), g.height()) == (screens[-1].bottom(), width, cap), g  # contents; title bar on top
        editor = w.home_page.routine_editor
        editor.load_template_yaml(False, template_path=TEMPLATE)
        settle()
        assert w.geometry() == g, (w.geometry(), g)  # a fixed size: loading did not resize it
        return w, editor

    def shown(editor):
        area = editor.tabs.widget(1)
        return area.widget().sizeHint().height(), area.viewport().height()

    os.environ["FERMIBADGER_LARGE"] = "1"
    w, editor = tall(three)
    g, (content, view) = w.geometry(), shown(editor)
    assert view < content, (view, content)  # the template needs more than the cap: it scrolls
    assert g.height() == cap and g.bottom() == 3239 and g.width() == width, g
    print(f"1080-px screens: window contents {g.height()} px tall, fixed "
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

    # other windows: one opened at the top of the stack, one centered on it (the BO
    # viewer), both moved onto the bottom monitor over the main window; a dialog already
    # over the main window, and a menu, left where they are
    bottom = three[2]
    for at in ((0, 0), (900, 1300)):
        other = QWidget(None, Qt.Window)
        other.resize(600, 400)
        other.move(*at)
        other.show()
        settle()
        assert bottom.contains(other.frameGeometry()), (at, other.frameGeometry())
        assert abs(other.frameGeometry().center().x() - w.frameGeometry().center().x()) <= 1, other.frameGeometry()
        other.move(50, 60)  # moved by the user: kept on a later show
        other.hide()
        other.show()
        settle()
        assert (other.x(), other.y()) == (50, 60), other.geometry()
        other.close()
    dialog = QDialog(w)
    dialog.show()
    settle()
    kept = dialog.frameGeometry()
    assert bottom.contains(kept), kept
    dialog.close()
    menu = QMenu()
    menu.addAction("x")
    menu.popup(QPoint(10, 10))
    settle()
    assert menu.frameGeometry().top() < 1080, menu.frameGeometry()  # a popup: not moved
    menu.close()
    w.close()

    tall_screen = [QRect(0, 0, 3840, 2160)]  # room for the whole template under the cap
    w, editor = tall(tall_screen)
    g, (content, view) = w.geometry(), shown(editor)
    assert view >= content, (view, content)  # no scrolling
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
