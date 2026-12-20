"""Offscreen check of badger-1.6.0-read-only-banner.patch in both GUIs: the bold banner
"NOSETTINGS - READ ONLY MODE" across the top of the window shows exactly while the
environment parameters hold settings_role: nosettings.

Every device read from a pacsys FakeBackend (nothing reaches ACNET). In each GUI:
- no template: no banner;
- development/03_Booster_Pacsys.yaml (nosettings): shown, bold, at the top of the page;
- the role typed over with 'testing': hidden; typed back: shown;
- development/ZZ_PacsysTesting.yaml (role testing): hidden;
- the Booster template again, then the environment cleared: hidden.

Run from the repo root:
    pixi run python tests/read_only_banner_gui_test.py
"""
from gui_harness import fake_acnet, mid_range, start_gui, stop_workers
BOOSTER = "tuning_templates/development/03_Booster_Pacsys.yaml"
TESTING = "tuning_templates/development/ZZ_PacsysTesting.yaml"


def main():
    import os

    app = start_gui()

    from PyQt5.QtCore import Qt
    from badger.gui.components.read_only_banner import TEXT
    from badger.gui.mini.windows.main_window import BadgerMiniWindow
    from badger.gui.windows.main_window import BadgerMainWindow

    fb = fake_acnet(mid_range("03_Booster_Pacsys", observables=0.01) | mid_range("ZZ_PacsysTesting"))

    def check(window_cls, editor_of):
        window = window_cls()
        page = window.home_page
        editor = editor_of(page.routine_editor)
        banner = page.read_only_banner
        assert banner.text() == TEXT and "bold" in banner.styleSheet(), banner.styleSheet()
        assert page.layout().itemAt(0).widget() is banner  # first in the page, above all
        assert banner.isHidden()

        page.routine_editor.load_template_yaml(False, template_path=BOOSTER)
        app.processEvents()
        assert not banner.isHidden(), "nosettings template: no banner"

        item = editor.findItems("settings_role", Qt.MatchFlag.MatchExactly, 0)[0]
        line = editor.itemWidget(item, editor.value_col)
        line.setText("testing")
        assert banner.isHidden(), "role typed over: banner stayed"
        line.setText("nosettings")
        assert not banner.isHidden(), "role typed back: no banner"

        page.routine_editor.load_template_yaml(False, template_path=TESTING)
        app.processEvents()
        assert banner.isHidden(), "role testing: banner shown"

        page.routine_editor.load_template_yaml(False, template_path=BOOSTER)
        assert not banner.isHidden()
        editor.clear()
        assert banner.isHidden(), "environment cleared: banner stayed"
        assert not fb.writes, fb.writes
        return window

    try:
        windows = [check(BadgerMiniWindow, lambda r: r.env_box.edit_env_params),  # noqa: F841
                   check(BadgerMainWindow, lambda r: r.env_box.edit)]
    except BaseException:
        import traceback

        traceback.print_exc()
        stop_workers()
        os._exit(1)
    stop_workers()
    print("read_only_banner_gui_test ok", flush=True)
    os._exit(0)


if __name__ == "__main__":  # Badger spawns workers that re-import this file
    main()
