from types import SimpleNamespace
import threading

import pytest
from PyQt6.QtTest import QSignalSpy, QTest
from test_desktop_window import app, panel, window  # noqa: F401
from test_desktop_integration import runtime


def test_sixth_status_navigation_configure_and_issue_link(window, panel):
    assert window.navigation.count() == 6
    window.asr_issue_button.click()
    assert window.navigation.currentRow() == 5
    panel._asr_engine.setCurrentIndex(3)
    window.status_page.configure_button.click()
    assert window.navigation.currentRow() == 2
    assert window.pages.widget(2).currentIndex() == 0
    assert panel._remote_url_edit.hasFocus()


def test_unsaved_test_button_emits_typed_url_without_save(panel):
    spy = QSignalSpy(panel.test_requested)
    panel._remote_url_edit.setText("http://unsaved.invalid")
    panel._remote_test_button.click()
    assert list(spy[0]) == ["http://unsaved.invalid"]
    assert panel.test_saves == []


def test_unready_start_updates_status_instead_of_popup(app, monkeypatch):
    from main import DesktopRuntime, QMessageBox
    from scenes import SceneLibrary
    from runtime_status import RuntimeStatus
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: pytest.fail("ASR popup"))
    settings = SceneLibrary({"models": [], "active_model": None}).settings
    pipeline = runtime()
    pipeline._asr_ready = False
    panel = SimpleNamespace(get_settings=lambda: settings.copy(), _current_settings=settings)
    visited = []
    desktop = SimpleNamespace(library=SceneLibrary(settings), runtime_status=RuntimeStatus(),
                              show_runtime_status=lambda: visited.append(True))
    controller = DesktopRuntime(pipeline, panel, desktop, None, None, lambda s: True)
    assert controller.start() is False
    assert visited == []
    assert controller.status.snapshot.asr_state == "unavailable"


def test_remote_runtime_disconnect_drops_queue_without_auto_restart(app):
    pipeline = runtime()
    pipeline._asr_lock = threading.RLock()
    pipeline._asr_ready = True
    pipeline._asr_type = "remote-whisper"
    pipeline._funasr_model_key = "sensevoice-small"
    pipeline._apply_pending_asr_settings = lambda *args: None
    pipeline._log_mem_after_asr = lambda *args: None
    pipeline._asr_error_count = pipeline._asr_restart_count = 0
    client = SimpleNamespace(status="disconnected", last_error="Connection failed", transcribe=lambda *args: None)
    pipeline._asr = client
    pipeline._enqueue_asr("vad_flush", "old")
    pipeline._run_asr([0] * 512, "segment")
    assert not pipeline._asr_ready
    assert pipeline._asr_queue.empty()
    pipeline._enqueue_asr("vad_flush", "new")
    assert pipeline._asr_queue.empty()
    assert pipeline._asr is client


def test_remote_reconnect_health_then_explicit_recovery_not_same_signature_noop(window, panel, app):
    from main import DesktopRuntime
    from runtime_status import RuntimeStatus
    from test_runtime_status import factory, wait_until
    import httpx
    panel._asr_engine.setCurrentIndex(3)
    panel._remote_url_edit.setText("http://desired.invalid")
    pipeline = runtime()
    pipeline._panel = panel
    pipeline._asr_ready = False
    pipeline._asr = SimpleNamespace(status="disconnected", shutdown=lambda: None)
    calls = []
    pipeline._switch_asr_engine = lambda kind, **kwargs: calls.append((kind, kwargs)) or True
    window.runtime_status = RuntimeStatus(client_factory=factory(lambda r: httpx.Response(200, json={"status": "ok", "model": "small"})))
    controller = DesktopRuntime(pipeline, panel, window, None, None, lambda s: True)
    controller.reconnect_asr()
    wait_until(lambda: bool(calls))
    assert calls == [("remote-whisper", {"force": True, "health_verified": True})]


def test_asr_apply_failure_keeps_desired_url_and_no_cascade_popup(window, panel, app, monkeypatch):
    from main import DesktopRuntime, QMessageBox
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: pytest.fail("Cascading ASR popup"))
    pipeline = runtime()
    pipeline._asr_ready = False
    pipeline._last_apply_failure = "asr"
    pipeline.apply_runtime_settings = lambda s: False
    pipeline.apply_scene_settings = lambda s: pytest.fail("Failed ASR must not revert desired URL")
    controller = DesktopRuntime(pipeline, panel, window, None, None, lambda s: True)
    desired = {**panel.get_settings(), "asr_engine": "remote-whisper", "remote_asr_url": "http://desired.invalid"}
    assert not controller.apply_settings(desired)
    assert panel._current_settings["remote_asr_url"] == "http://desired.invalid"
    assert controller.status.snapshot.asr_state == "unavailable"

def test_inference_timeout_is_not_reported_as_network_failure(window):
    from i18n import t
    window.runtime_status.set_asr('disconnected', 'inference_timeout')
    assert t('status_inference_timeout') in window.status_page.rows['asr'].text()
    assert t('status_connection_error') not in window.status_page.rows['asr'].text()
