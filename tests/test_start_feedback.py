import pytest
from PyQt6.QtTest import QTest
from test_desktop_window import app, panel, window  # noqa: F401
from test_desktop_integration import runtime


def controller_for(window, panel):
    from main import DesktopRuntime
    pipeline = runtime()
    pipeline._asr_ready = False
    controller = DesktopRuntime(pipeline, panel, window, None, None, lambda settings: True)
    window.start_requested.connect(controller.start)
    window.pause_requested.connect(controller.pause)
    return controller, pipeline


def test_click_start_without_asr_gives_visible_feedback_each_time(window, panel, monkeypatch):
    from main import QMessageBox
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: pytest.fail("Unexpected popup"))
    controller, pipeline = controller_for(window, panel)
    calls = []
    pipeline.resume = lambda: calls.append(True)
    window.start_button.click()
    assert window.navigation.currentRow() == 0
    assert window.start_feedback.isVisible()
    from i18n import t
    assert window.start_feedback.text() == t("start_blocked_asr")
    assert calls == []
    assert not window._running
    assert window.run_state.text() == t("run_not_started")
    window.navigation.setCurrentRow(0)
    window.start_feedback.clear()
    window.start_button.click()
    assert window.start_feedback.text() == t("start_blocked_asr")
    assert window.start_feedback.isVisible()


def test_click_while_connecting_preserves_loading_and_explains_wait(window, panel):
    controller, pipeline = controller_for(window, panel)
    controller.status.set_asr("loading")
    controller.status.update(busy=True, check_state="checking")
    window.start_button.click()
    from i18n import t
    assert window.start_feedback.text() == t("start_wait_asr")
    assert controller.status.snapshot.asr_state == "loading"
    assert not pipeline._running
    assert window.navigation.currentRow() == 0
    assert window.run_state.text() == t("run_connecting")


def test_ready_start_updates_button_and_feedback_without_real_audio(window, panel):
    controller, pipeline = controller_for(window, panel)
    pipeline._asr_ready = True
    pipeline._translator = None
    def resume():
        pipeline._running = True
        pipeline._paused = False
    pipeline.resume = resume
    window.start_button.click()
    from i18n import t
    assert pipeline._running
    assert window._running
    assert window.start_button.text() == t("desktop_pause")
    assert window.start_feedback.text() == t("start_succeeded")
    window.pause_requested.emit()
    assert window.start_feedback.text() == t("start_paused")
    assert window.run_state.text() == t("run_paused")


def test_background_connection_failure_does_not_move_live_page(window, panel):
    from types import SimpleNamespace
    controller, pipeline = controller_for(window, panel)
    token = controller.status._generation
    controller._reconnect_token = token
    controller._reconnect_url = "http://example.invalid"
    controller._check_finished(token, SimpleNamespace(check_state="timeout"))
    assert window.navigation.currentRow() == 0
    from i18n import t
    assert window.run_state.text() == t("run_not_started")
    assert window.start_feedback.isVisible()
    window.asr_issue_button.click()
    assert window.navigation.currentRow() == 5
