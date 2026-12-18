"""Offscreen check of badger-1.6.0-constraints-at-go.patch, in both GUIs.

What happened on 2026-12-16: three RIL runs stopped a second in with "No feasible
points found in the data; cannot compute expected improvement" (L:TK4RAD read 56-58,
limit 50, before anything moved) and left the RIL at the last random point.

1. Go reads the checked constraints before anything is written. One already broken:
   a dialog lists it (reading, limit, a proposed limit the reading meets); Cancel
   starts nothing; accepting the proposal, or a typed limit, sets that threshold;
   unticking Use leaves the constraint out of the run; a limit still broken (or a
   constraint with no reading, unless unticked) keeps Start disabled. Constraints
   that are met raise no dialog.
2. A run that stops on an error (the worker's error message, or Abort after a failed
   measurement) makes the runner emit stopped_on_error; once the run is over, the run
   monitor offers to put the variables back to the run's start: Revert (the default)
   writes them back, Keep writes nothing; nothing is asked if nothing moved.

ZZ_PacsysTesting template (copy with three constraints), pacsys reads from a
FakeBackend, run_monitor.start stubbed: nothing reaches ACNET.

Run from the repo root:
    pixi run python tests/constraints_at_go_gui_test.py
"""
TEMPLATE = "tuning_templates/development/ZZ_PacsysTesting.yaml"
START = {"G:AMANDA": 2.0, "Z:CUBE_X": 2.0, "Z:CUBE_Y": 3.0, "Z:CUBE_Z": 4.0}
# each *_sq reads (device - 0.5)**2: CUBE_X_sq 2.25 (broken), CUBE_Y_sq 6.25 (broken),
# AMANDA_sq 2.25 (met)
CONSTRAINTS = {"CUBE_X_sq": ["LESS_THAN", 1.0], "CUBE_Y_sq": ["LESS_THAN", 4.0],
               "AMANDA_sq": ["GREATER_THAN", 0.5]}


def stop_workers():
    """Badger pre-spawns a run worker; left alive, it holds the output pipe open."""
    import multiprocessing
    for child in multiprocessing.active_children():
        child.terminate()
        child.join()


def check_proposals():
    from badger.gui.components.constraints_at_go import is_met, propose_limit

    assert propose_limit(56.15, "<", 50.0) == 62.0  # L:TK4RAD on 2026-12-16
    assert propose_limit(4.0, "<", 1.0) == 4.4
    assert propose_limit(10.0, ">", 12.0) == 9.0
    assert propose_limit(0.0, "<", -2.0) == 0.2  # a zero reading: 10 % of the limit
    assert propose_limit(-10.0, "<", -20.0) == -9.0
    assert propose_limit(float("nan"), "<", 1.0) is None
    assert is_met(1.0, "<", 1.0) and is_met(1.0, ">", 1.0)  # Xopt: x - d <= 0
    assert not is_met(float("nan"), "<", 1.0)
    for r, rel, lim in ((56.15, "<", 50), (0.0167, "<", 0.005), (-3.2, ">", 1), (1349, "<", 790)):
        assert is_met(r, rel, propose_limit(r, rel, lim)), (r, rel, lim)


def main():
    import os
    import tempfile
    from pathlib import Path
    from queue import Queue

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ["FERMIBADGER_SNAPSHOT"] = str(Path(tempfile.mkdtemp()) / "snap.json")
    os.environ.pop("FERMIBADGER_LAUNCHER_PID", None)

    import pacsys
    import yaml
    from pacsys.testing import FakeBackend
    from PyQt5.QtWidgets import QApplication, QDialog, QMessageBox

    import badger.gui.mini  # noqa: F401  Badger's Qt options before the QApplication
    app = QApplication.instance() or QApplication([])  # noqa: F841
    from badger.settings import init_settings

    init_settings("config.local.yaml")
    from badger.errors import BadgerError
    from badger.gui.components import constraints_at_go as cag
    from badger.gui.components.routine_runner import BadgerRoutineSubprocess
    from badger.gui.mini.windows.main_window import BadgerMiniWindow
    from badger.gui.windows.main_window import BadgerMainWindow
    from badger.errors import MEASUREMENT_ERROR_TYPE

    check_proposals()

    t = yaml.safe_load(open(TEMPLATE))
    t["vocs"]["constraints"] = CONSTRAINTS
    template = Path(tempfile.mkdtemp()) / "ZZ_PacsysTesting_constraints.yaml"
    template.write_text(yaml.safe_dump(t))

    fb = FakeBackend()

    def set_device(d, v):
        for drf in (d, f"{d}.READING", f"{d}.SETTING"):
            fb.set_reading(drf, v)

    def reset_devices():
        for d, v in START.items():
            set_device(d, v)

    reset_devices()
    pacsys.get_many = fb.get_many

    class Writer:  # the interface opens a DPM session per write; keep the shared fake open
        write_many = staticmethod(fb.write_many)
        close = staticmethod(lambda: None)

    def no_acnet(*a, **k):
        raise AssertionError("a write reached pacsys outside the fake backend")

    pacsys.KerberosAuth = lambda *a, **k: None  # read by the interface at its import
    pacsys.dpm = lambda *a, **k: Writer
    pacsys.write = pacsys.write_many = no_acnet

    def fail(_parent, title, text, *a, **k):
        raise AssertionError(f"{title}: {text}")

    QMessageBox.critical = staticmethod(fail)
    QMessageBox.warning = staticmethod(fail)
    BadgerError.show_message_box = lambda self: None

    # The dialog, driven by a script per Go: script(dialog) -> accept?
    script = {"run": None, "seen": []}
    real_exec = cag.ConstraintsAtGoDialog.exec_

    def fake_exec(dialog):
        script["seen"].append(dict(dialog.broken))
        return QDialog.Accepted if script["run"](dialog) else QDialog.Rejected

    cag.ConstraintsAtGoDialog.exec_ = fake_exec

    # The revert box: answer by clicking the named button
    answer = {"button": None, "asked": []}

    def box_exec(box):
        if box.windowTitle() != "Run stopped":
            raise AssertionError(f"unexpected box {box.windowTitle()}: {box.text()}")
        answer["asked"].append(box.text())
        next(b for b in box.buttons() if b.text() == answer["button"]).click()
        return 0

    QMessageBox.exec_ = box_exec

    def thresholds(editor):
        vocs, _ = editor.env_box.compose_vocs()
        return {n: (type(c).__name__, c.value) for n, c in vocs.constraints.items()}

    def check(window_cls):
        reset_devices()
        writes_before = len(fb.writes)  # one fake backend for both windows
        window = window_cls()
        page = window.home_page
        editor = page.routine_editor
        editor.load_template_yaml(False, template_path=str(template))
        started = []
        page.run_monitor.start = lambda **k: started.append(k)
        before = thresholds(editor)
        assert before == {"CUBE_X_sq": ("LessThanConstraint", 1.0),
                          "CUBE_Y_sq": ("LessThanConstraint", 4.0),
                          "AMANDA_sq": ("GreaterThanConstraint", 0.5)}, before

        # Cancel: nothing starts, nothing changes; only the broken two are listed.
        script["seen"].clear()
        script["run"] = lambda d: False
        page.start_run()
        assert not started
        assert script["seen"] == [{"CUBE_X_sq": (2.25, "<", 1.0), "CUBE_Y_sq": (6.25, "<", 4.0)}], script["seen"]
        assert thresholds(editor) == before

        # The dialog's own rules: proposals filled in and met; a limit still broken or
        # empty disables Start, unticking the row enables it again.
        def rules(d):
            ok = d.buttons.button(d.buttons.Ok)
            assert d.limit_edits["CUBE_X_sq"].text() == "2.5", d.limit_edits["CUBE_X_sq"].text()
            assert d.limit_edits["CUBE_Y_sq"].text() == "6.9"
            assert ok.isEnabled()
            d.limit_edits["CUBE_X_sq"].setText("2")  # 2.25 < 2 still broken
            assert not ok.isEnabled() and "still broken" in d.problem.text(), d.problem.text()
            d.limit_edits["CUBE_X_sq"].setText("")
            assert not ok.isEnabled() and "enter a new limit" in d.problem.text()
            d.use_boxes["CUBE_X_sq"].setChecked(False)
            assert ok.isEnabled()
            d.use_boxes["CUBE_X_sq"].setChecked(True)
            d.limit_edits["CUBE_X_sq"].setText("5")  # typed: 2.25 < 5 met
            assert ok.isEnabled()
            d.use_boxes["CUBE_Y_sq"].setChecked(False)  # leave it out
            return True

        script["run"] = rules
        page.start_run()
        assert len(started) == 1, started
        after = thresholds(editor)
        assert after == {"CUBE_X_sq": ("LessThanConstraint", 5.0),
                         "AMANDA_sq": ("GreaterThanConstraint", 0.5)}, after
        assert page.current_routine.vocs.constraints["CUBE_X_sq"].value == 5.0

        # Now all met: no dialog, Go starts.
        script["seen"].clear()
        page.start_run()
        assert not script["seen"] and len(started) == 2

        # A constraint with no reading: Start stays disabled until it is unticked.
        nan = cag.ConstraintsAtGoDialog(page, {"CUBE_Z_sq": (float("nan"), "<", 1.0)})
        assert not nan.buttons.button(nan.buttons.Ok).isEnabled()
        assert not nan.limit_edits["CUBE_Z_sq"].isEnabled()
        nan.use_boxes["CUBE_Z_sq"].setChecked(False)
        assert nan.buttons.button(nan.buttons.Ok).isEnabled()
        assert nan.choices() == {"CUBE_Z_sq": None}

        assert fb.writes[writes_before:] == [], fb.writes[writes_before:]  # Go wrote nothing
        check_revert(page)
        return window

    def check_revert(page):
        """The run monitor after a run that stopped on an error."""
        monitor = page.run_monitor
        monitor.routine = page.current_routine
        names = monitor.vocs.variable_names
        monitor.init_vars = [START[n] for n in names]
        moved = {n: START[n] + 0.5 for n in names}
        mark = [0]  # fb.writes is a copy: count the writes since each stop

        def new_writes():
            return fb.writes[mark[0]:]

        def stopped(button, move=True):
            reset_devices()
            if move:
                for n, v in moved.items():
                    set_device(n, v)
            mark[0] = len(fb.writes)
            answer["button"], answer["asked"] = button, []
            monitor.running = False
            monitor.on_stopped_on_error("RuntimeError: No feasible points found in the data")
            app.processEvents()

        stopped("Revert")
        assert len(answer["asked"]) == 1 and "No feasible points" in answer["asked"][0]
        assert "Run start" in answer["asked"][0]
        written = {drf.split(".")[0]: v for drf, v in new_writes()}
        assert written == {n: START[n] for n in names}, new_writes()
        assert monitor.stop_reason is None

        stopped("Keep")
        assert len(answer["asked"]) == 1 and not new_writes(), new_writes()

        stopped("Revert", move=False)  # nothing moved: nothing asked
        assert not answer["asked"] and not new_writes()

        # While the run is still going, the offer waits for it to finish.
        reset_devices()
        for n, v in moved.items():
            set_device(n, v)
        answer["button"], answer["asked"] = "Keep", []
        monitor.running = True
        monitor.on_stopped_on_error("RuntimeError: later")
        app.processEvents()
        assert not answer["asked"]
        monitor.running = False
        monitor.offer_revert()  # as routine_finished does
        assert len(answer["asked"]) == 1 and "later" in answer["asked"][0]

    def check_runner():
        """The runner turns the worker's error message, and Abort after a failed
        measurement, into stopped_on_error; Retry does not."""
        runner = BadgerRoutineSubprocess.__new__(BadgerRoutineSubprocess)
        BadgerRoutineSubprocess.__init__(runner, None, None)
        got = []
        runner.signals.stopped_on_error.connect(got.append)

        class Alive:
            def is_alive(self):
                return True

        class NoData:
            def poll(self):
                return False

        runner.routine_process, runner.evaluate_queue = Alive(), (None, NoData())
        runner.dialog_action_queue = Queue()
        runner.data_and_error_queue = Queue()
        runner.data_and_error_queue.put(("RuntimeError: No feasible points", "traceback"))
        runner.check_queue()
        assert got == ["RuntimeError: No feasible points"], got

        for action, expect in (("abort", ["Measurement failed: x"]), ("retry", [])):
            got.clear()
            runner.handle_measurement_error = lambda msg, a=action: (
                __import__("badger.errors", fromlist=["x"]).MEASUREMENT_ACTION_ABORT
                if a == "abort" else
                __import__("badger.errors", fromlist=["x"]).MEASUREMENT_ACTION_RETRY)
            runner.data_and_error_queue.put({"type": MEASUREMENT_ERROR_TYPE,
                                             "title": "Measurement failed: x"})
            runner.check_queue()
            assert got == expect, (action, got)

    try:
        windows = [check(BadgerMiniWindow), check(BadgerMainWindow)]  # noqa: F841 keep alive
        check_runner()
    except BaseException:
        import traceback

        traceback.print_exc()
        stop_workers()
        os._exit(1)
    cag.ConstraintsAtGoDialog.exec_ = real_exec
    stop_workers()
    print("constraints_at_go_gui_test ok", flush=True)
    os._exit(0)


if __name__ == "__main__":  # Badger spawns workers that re-import this file
    main()
