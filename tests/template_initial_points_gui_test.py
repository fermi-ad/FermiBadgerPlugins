"""Offscreen check of badger-1.6.0-template-initial-points.patch, in both GUIs: a
template's own `initial_points` fill the Initial Points table, replacing what its
actions (or Badger's default actions) put there, and are the run's initial points.
development/ZZ_PacsysTesting.yaml has exactly one, (-4, 4, -4, -2), near the
TwoWells decoy.

pacsys reads come from a FakeBackend: nothing reaches ACNET.

Run from the repo root:
    pixi run python tests/template_initial_points_gui_test.py
"""
from gui_harness import fake_acnet, start_gui, stop_workers
TEMPLATE = "tuning_templates/development/ZZ_PacsysTesting.yaml"
START = {"G:AMANDA": 50.0, "Z:CUBE_X": 2.0, "Z:CUBE_Y": 3.0, "Z:CUBE_Z": 4.0}  # G:AMANDA outside -10..10
WANTED = {"G:AMANDA": -4.0, "Z:CUBE_X": 4.0, "Z:CUBE_Y": -4.0, "Z:CUBE_Z": -2.0}


def main():
    import os

    app = start_gui()  # noqa: F841

    from PyQt5.QtWidgets import QMessageBox


    from badger.gui.mini.windows.main_window import BadgerMiniWindow
    from badger.gui.windows.main_window import BadgerMainWindow

    fb = fake_acnet(START)

    def fail(_parent, title, text, *a, **k):
        raise AssertionError(f"{title}: {text}")

    QMessageBox.critical = QMessageBox.warning = staticmethod(fail)

    def check(window_cls):
        window = window_cls()
        editor = window.home_page.routine_editor
        editor.load_template_yaml(False, template_path=TEMPLATE)
        routine = editor._compose_routine()
        points = routine.initial_points
        assert len(points) == 1, points  # not the current values, nor random ones
        assert {n: float(points[n].iloc[0]) for n in WANTED} == WANTED, points
        assert not fb.writes
        return window

    try:
        windows = [check(BadgerMiniWindow), check(BadgerMainWindow)]  # noqa: F841 keep alive
    except BaseException:
        import traceback

        traceback.print_exc()
        stop_workers()  # else the run worker keeps the test alive
        os._exit(1)
    stop_workers()
    print("template_initial_points_gui_test ok", flush=True)
    os._exit(0)  # skip Qt/subprocess teardown noise


if __name__ == "__main__":  # Badger spawns workers that re-import this file
    main()
