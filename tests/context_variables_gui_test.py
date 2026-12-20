"""Offscreen check of badger-1.6.0-context-variables.patch in both GUIs: the variable
table's Context column (checked = an Xopt ContextualVariable: never moved, read and
modeled).

development/03_Booster_InjectionKnobs_MinWorstLoss_Pacsys.yaml, every device read from a pacsys
FakeBackend (nothing reaches ACNET). In each GUI:
- the column is there (header "Context", with a tooltip), unchecked by default; in the mini
  GUI the range-scaling buttons sit over the range buttons' column, not over its header;
- checking it for B:MV1 composes a routine whose VOCS has B:MV1 as a ContextualVariable,
  its domain the row's range; the initial-points table drops B:MV1;
- the template written from the GUI marks it, and loading that template checks it again;
- a past run reopened (refresh_ui, as History does) shows it checked;
- a context variable reading outside its range raises no warning and stays checked at Go
  (the outside-limits check exempts it: it is never moved); loading a template then widens
  the range to take in the reading, never recentering it.

Run from the repo root:
    pixi run python tests/context_variables_gui_test.py
"""
from gui_harness import fake_acnet, mid_range, seed, start_gui, stop_workers
TEMPLATE = "tuning_templates/development/03_Booster_InjectionKnobs_MinWorstLoss_Pacsys.yaml"


def main():
    import os
    import sys
    import tempfile
    from pathlib import Path

    app = start_gui()  # noqa: F841

    import yaml
    from PyQt5.QtWidgets import QCheckBox, QMessageBox


    from badger.gui.mini.windows.main_window import BadgerMiniWindow
    from badger.gui.windows.main_window import BadgerMainWindow
    from xopt.vocs import ContextualVariable
    from badger.gui.components.outside_limits import check_at_go

    sys.path.insert(0, "plugins")
    fb = fake_acnet(mid_range("03_Booster_Pacsys", observables=0.01))  # the mini GUI reads every variable's value

    def fail(_parent, title, text, *a, **k):
        raise AssertionError(f"{title}: {text}")

    QMessageBox.critical = QMessageBox.warning = staticmethod(fail)

    def row_of(table, name):
        for i in range(table.rowCount()):
            item = table.item(i, 1)
            if item is not None and item.text() == name:
                return i
        raise AssertionError(f"{name} not in the variable table")

    def context_box(table, name):
        col = table.columnCount() - 1
        box = table.cellWidget(row_of(table, name), col).findChild(QCheckBox)
        assert box is not None, "no Context checkbox"
        return box

    def check(window_cls):
        window = window_cls()
        editor = window.home_page.routine_editor
        table = editor.env_box.var_table
        editor.load_template_yaml(False, template_path=TEMPLATE)

        col = table.columnCount() - 1
        header = table.horizontalHeaderItem(col)
        assert header.text() == "Context" and "never moved" in header.toolTip(), header.text()
        hw = getattr(table, "_range_header_widget", None)
        if hw is not None:  # mini GUI: the range-scaling buttons over column 5, clear of Context
            window.show()
            table._position_range_header_controls()
            hh = table.horizontalHeader()
            assert hw.geometry().x() == hh.sectionViewportPosition(5), (hw.geometry(), hh.sectionViewportPosition(5))
            assert hw.geometry().right() < hh.sectionViewportPosition(col), (hw.geometry(), hh.sectionViewportPosition(col))
        assert not context_box(table, "B:MV1").isChecked()
        routine = editor._compose_routine()
        assert not isinstance(routine.vocs.variables["B:MV1"], ContextualVariable)
        assert "B:MV1" in editor.get_init_table_header()

        # check it: the composed VOCS makes it contextual, over the row's range
        context_box(table, "B:MV1").setChecked(True)
        routine = editor._compose_routine()
        var = routine.vocs.variables["B:MV1"]
        assert isinstance(var, ContextualVariable), type(var)
        lo, hi = table.bounds["B:MV1"]
        assert list(var.domain) == [lo, hi], (var.domain, lo, hi)
        assert not isinstance(routine.vocs.variables["B:MH1"], ContextualVariable)
        assert "B:MV1" not in editor.get_init_table_header(), editor.get_init_table_header()

        # reading outside its range: no warning (QMessageBox.warning fails the test), still checked
        seed(fb, "B:MV1", hi + 10 * (hi - lo))
        assert check_at_go(editor) and context_box(table, "B:MV1").isChecked()
        seed(fb, "B:MV1", (lo + hi) / 2)

        # the template written from the GUI marks it; loading that template checks it again
        saved = editor.generate_template_dict_from_gui()
        entry = saved["vocs"]["variables"]["B:MV1"]
        assert isinstance(entry, dict) and entry.get("type") == "ContextualVariable", entry
        path = Path(tempfile.mkdtemp()) / "ctx.yaml"
        path.write_text(yaml.safe_dump(saved))
        editor.load_template_yaml(False, template_path=TEMPLATE)
        assert not context_box(table, "B:MV1").isChecked()
        editor.load_template_yaml(False, template_path=str(path))
        assert context_box(table, "B:MV1").isChecked()
        assert isinstance(editor._compose_routine().vocs.variables["B:MV1"], ContextualVariable)

        # loaded again with its reading far outside the range, ranges relative to current:
        # no warning, still checked, the template's domain widened to take in the reading
        rel = dict(saved, relative_to_current=True)
        path.write_text(yaml.safe_dump(rel))
        seed(fb, "B:MV1", hi + 10 * (hi - lo))
        editor.load_template_yaml(False, template_path=str(path))
        assert context_box(table, "B:MV1").isChecked()
        var = editor._compose_routine().vocs.variables["B:MV1"]
        far = hi + 10 * (hi - lo)
        assert isinstance(var, ContextualVariable) and all(  # the mini GUI rounds inward
            abs(x - y) < 1e-6 * abs(y) for x, y in zip(var.domain, [entry["domain"][0], far])), (var, far)
        assert check_at_go(editor)
        seed(fb, "B:MV1", (lo + hi) / 2)

        # a past run reopened shows it
        editor.load_template_yaml(False, template_path=TEMPLATE)
        editor.refresh_ui(routine, silent=True)
        assert context_box(table, "B:MV1").isChecked()
        assert not fb.writes, fb.writes
        return window

    try:
        windows = [check(BadgerMiniWindow), check(BadgerMainWindow)]  # noqa: F841 keep alive
    except BaseException:
        import traceback

        traceback.print_exc()
        stop_workers()
        os._exit(1)
    stop_workers()
    print("context_variables_gui_test ok", flush=True)
    os._exit(0)


if __name__ == "__main__":  # Badger spawns workers that re-import this file
    main()
