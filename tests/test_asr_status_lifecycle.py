from types import SimpleNamespace
import threading

import httpx
import pytest
from PyQt6.QtTest import QTest
from PyQt6.QtCore import QThread
from test_desktop_window import app, panel, window  # noqa: F401
from test_desktop_integration import runtime
from test_runtime_status import factory, wait_until


def test_latest_check_wins_and_snapshot_signal_is_main_thread(app):
    from runtime_status import RuntimeStatus
    gate = threading.Event()
    def serve(request):
        if request.url.host == "old.invalid":
            gate.wait(1)
        return httpx.Response(200, json={"status": "ok", "model": request.url.host})
    controller = RuntimeStatus(client_factory=factory(serve))
    threads = []
    controller.changed.connect(lambda _: threads.append(QThread.currentThread()))
    controller.test_remote("http://old.invalid")
    controller.test_remote("http://new.invalid")
    wait_until(lambda: controller.snapshot.model == "new.invalid")
    gate.set()
    QTest.qWait(50)
    assert controller.snapshot.model == "new.invalid"
    assert all(thread is app.thread() for thread in threads)


def test_health_deadline_finishes_inline_and_late_worker_is_ignored(app):
    from runtime_status import RuntimeStatus
    gate = threading.Event()
    def serve(request):
        gate.wait(1)
        return httpx.Response(200, json={"status": "ok", "model": "late"})
    controller = RuntimeStatus(client_factory=factory(serve))
    controller._deadline.setInterval(20)
    controller.test_remote("http://slow.invalid")
    wait_until(lambda: not controller.snapshot.busy)
    assert controller.snapshot.check_state == "timeout"
    gate.set()
    QTest.qWait(50)
    assert controller.snapshot.check_state == "timeout"


def test_close_to_tray_invalidates_pending_check(window, monkeypatch):
    gate = threading.Event()
    def serve(request):
        gate.wait(1)
        return httpx.Response(200, json={"status": "ok", "model": "late"})
    window.runtime_status._client_factory = factory(serve)
    window.runtime_status.test_remote("http://slow.invalid")
    window.set_tray_available(True)
    window.close()
    gate.set()
    QTest.qWait(50)
    assert window.runtime_status.snapshot.model == ""
    assert not window.runtime_status.snapshot.busy


def test_local_check_uses_current_unsaved_engine_and_model(window, panel, monkeypatch):
    from main import DesktopRuntime
    panel._asr_engine.setCurrentIndex(0)
    selected = panel._selected_whisper_model()
    calls = []
    monkeypatch.setattr("main.is_asr_cached", lambda *args: calls.append(args) or True)
    pipeline = runtime()
    pipeline._asr_ready = False
    controller = DesktopRuntime(pipeline, panel, window, None, None, lambda s: True)
    controller.test_asr()
    assert calls[0][:2] == ("whisper", selected)
    assert controller.status.snapshot.check_state == "worker_not_ready"


def test_remote_scene_failed_probe_never_commits_or_applies(window, panel, app):
    from main import DesktopRuntime
    pipeline = runtime()
    pipeline._asr_ready = True
    applied = []
    pipeline.apply_scene_settings = lambda settings: applied.append(settings) or True
    window.runtime_status._client_factory = factory(lambda request: httpx.Response(503))
    pipeline._subtitle_enabled = False
    overlay = SimpleNamespace(setVisible=lambda v: None, set_running=lambda v: None, set_subtitle_checked=lambda v: None)
    subwin = SimpleNamespace(setVisible=lambda v: None, get_target_languages=lambda: set())
    controller = DesktopRuntime(pipeline, panel, window, overlay, subwin, lambda s: True)
    scene = window.library.create("Remote")
    window.library._scene(scene["id"])["settings"].update(asr_engine="remote-whisper", remote_asr_url="http://unreachable.invalid")
    before = window.library.settings["active_scene_id"]
    assert controller.switch(scene["id"]) is False
    assert window.library.settings["active_scene_id"] == before
    wait_until(lambda: not controller.status.snapshot.busy)
    assert applied == []
    assert window.library.settings["active_scene_id"] == before
    assert pipeline._asr_ready


def test_new_local_scene_intent_supersedes_delayed_remote_scene(window, panel, app):
    from main import DesktopRuntime
    pipeline = runtime()
    pipeline._asr_ready = True
    pipeline._subtitle_enabled = False
    applied = []
    pipeline.apply_scene_settings = lambda settings: applied.append(settings) or True
    gate = threading.Event()
    window.runtime_status._client_factory = factory(lambda r: (gate.wait(1), httpx.Response(200, json={"status": "ok", "model": "small"}))[1])
    overlay = SimpleNamespace(setVisible=lambda v: None, set_running=lambda v: None, set_subtitle_checked=lambda v: None)
    subwin = SimpleNamespace(setVisible=lambda v: None, get_target_languages=lambda: set())
    controller = DesktopRuntime(pipeline, panel, window, overlay, subwin, lambda s: True)
    remote = window.library.create("Remote")
    window.library._scene(remote["id"])["settings"].update(asr_engine="remote-whisper", remote_asr_url="http://server.invalid")
    local = window.library.create("Local")
    controller.switch(remote["id"])
    assert controller.switch(local["id"])
    gate.set()
    QTest.qWait(150)
    assert window.library.settings["active_scene_id"] == local["id"]
    assert len(applied) == 1


def test_cached_selected_model_does_not_claim_other_worker_ready(window, panel, app, monkeypatch):
    from main import DesktopRuntime
    pipeline = runtime()
    pipeline._asr_ready = True
    pipeline._asr_type = "funasr"
    pipeline._asr = SimpleNamespace(status="ready")
    pipeline._asr_signature = ("funasr", "sensevoice-small", "cpu", "ms", "float16")
    panel._asr_engine.setCurrentIndex(0)
    monkeypatch.setattr("main.is_asr_cached", lambda *args: True)
    controller = DesktopRuntime(pipeline, panel, window, None, None, lambda s: True)
    controller.test_asr()
    assert controller.status.snapshot.check_state == "worker_not_ready"


def test_audio_validation_clears_previous_asr_failure_classification(app):
    pipeline = runtime()
    pipeline._last_apply_failure = "asr"
    pipeline.validate_scene_settings = lambda settings: (_ for _ in ()).throw(ValueError("Audio device unavailable"))
    with pytest.raises(ValueError, match="Audio device"):
        pipeline.apply_scene_settings({})
    assert pipeline._last_apply_failure != "asr"


@pytest.mark.parametrize("healthy", [True, False])
def test_delete_active_remote_replacement_deletes_only_after_success(window, panel, app, healthy):
    from main import DesktopRuntime
    pipeline = runtime()
    pipeline._asr_ready = True
    pipeline._subtitle_enabled = False
    pipeline.apply_scene_settings = lambda settings: True
    window.runtime_status._client_factory = factory(lambda r: httpx.Response(200, json={"status": "ok", "model": "small"}) if healthy else httpx.Response(503))
    overlay = SimpleNamespace(setVisible=lambda v: None, set_running=lambda v: None, set_subtitle_checked=lambda v: None)
    subwin = SimpleNamespace(setVisible=lambda v: None, get_target_languages=lambda: set())
    controller = DesktopRuntime(pipeline, panel, window, overlay, subwin, lambda s: True)
    old = window.library.settings["active_scene_id"]
    scene = window.library.create("Replacement")
    window.library._scene(scene["id"])["settings"].update(asr_engine="remote-whisper", remote_asr_url="http://server.invalid")
    controller.delete_active(old, scene["id"])
    QTest.qWait(150)
    ids = [s["id"] for s in window.library.settings["scenes"]]
    assert (old not in ids) is healthy


def test_worker_retirement_does_not_block_qt_and_cancel_rejects_activation(window, panel, app):
    from main import DesktopRuntime
    pipeline = runtime()
    pipeline._asr_lock = threading.RLock()
    pipeline._asr_ready = True
    gate = threading.Event()
    entered = threading.Event()
    def shutdown():
        entered.set()
        gate.wait(1)
    pipeline._asr = SimpleNamespace(shutdown=shutdown)
    controller = DesktopRuntime(pipeline, panel, window, None, None, lambda s: True)
    activated = []
    token = controller.status._generation
    controller._retire_then(token, lambda: activated.append(True))
    wait_until(entered.is_set)
    QTest.qWait(20)
    assert activated == []
    assert not pipeline._asr_ready
    controller.status.invalidate()
    gate.set()
    QTest.qWait(100)
    assert activated == []
    assert controller.status.snapshot.asr_state == "unavailable"


def test_remote_scene_success_commits_only_after_health(window, panel, app):
    from main import DesktopRuntime
    pipeline = runtime()
    pipeline._asr_ready = True
    pipeline._subtitle_enabled = False
    gate = threading.Event()
    def serve(request):
        gate.wait(1)
        return httpx.Response(200, json={"status": "ok", "model": "small"})
    window.runtime_status._client_factory = factory(serve)
    applied = []
    pipeline.apply_scene_settings = lambda settings: applied.append(settings) or True
    overlay = SimpleNamespace(setVisible=lambda v: None, set_running=lambda v: None, set_subtitle_checked=lambda v: None)
    subwin = SimpleNamespace(setVisible=lambda v: None, get_target_languages=lambda: set())
    controller = DesktopRuntime(pipeline, panel, window, overlay, subwin, lambda s: True)
    scene = window.library.create("Remote")
    window.library._scene(scene["id"])["settings"].update(asr_engine="remote-whisper", remote_asr_url="http://server.invalid")
    before = window.library.settings["active_scene_id"]
    assert controller.switch(scene["id"]) is False
    assert applied == []
    assert window.library.settings["active_scene_id"] == before
    gate.set()
    wait_until(lambda: bool(applied))
    assert window.library.settings["active_scene_id"] == scene["id"]


def test_local_worker_recovery_updates_status_from_loading_to_ready(app):
    from runtime_status import RuntimeStatus
    pipeline = runtime()
    status = RuntimeStatus()
    pipeline._desktop_runtime = SimpleNamespace(status=status)
    pipeline._asr_lock = threading.RLock()
    pipeline._asr_generation = 1
    pipeline._running = True
    pipeline._load_engine_client = lambda config: SimpleNamespace(status="ready")
    state = {"config": {}, "type": "funasr", "signature": (), "device": "cpu",
             "funasr_model_key": "sensevoice-small", "whisper_model_size": "medium"}
    assert pipeline._start_worker_from_state(state, 1)
    assert status.snapshot.asr_state == "ready"


def test_remote_startup_defers_connection_without_modal_model_load(window, panel, monkeypatch):
    from main import DesktopRuntime
    pipeline = runtime()
    pipeline._panel = panel
    pipeline._config = {"asr": {"model_size": "medium", "compute_type": "float16"}}
    pipeline._funasr_model_key = "sensevoice-small"
    pipeline._asr_device = "cpu"
    pipeline._asr_type = pipeline._asr_signature = pipeline._asr = None
    pipeline._asr_lock = threading.RLock()
    pipeline._asr_ready = False
    panel._current_settings.update(asr_engine="remote-whisper", remote_asr_url="http://unreachable.invalid")
    window.runtime_status._client_factory = factory(lambda request: httpx.Response(503))
    monkeypatch.setattr("main._ModelLoadDialog", lambda *args, **kwargs: pytest.fail("Startup remote modal"))
    controller = DesktopRuntime(pipeline, panel, window, None, None, lambda s: True)
    assert pipeline._switch_asr_engine("remote-whisper") is True
    wait_until(lambda: controller.status.snapshot.asr_state == "unavailable")
    assert window.isVisible()
    assert not pipeline._asr_ready
    assert window.navigation.currentRow() == 0
    assert window.start_feedback.isVisible()


def test_scene_asr_failure_then_successful_restore_has_no_popup(window, panel, monkeypatch):
    from main import DesktopRuntime, QMessageBox
    popups = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: popups.append(args))
    pipeline = runtime()
    pipeline._asr_ready = False
    attempts = []
    def apply(settings):
        attempts.append(settings)
        pipeline._last_apply_failure = "asr" if len(attempts) == 1 else None
        return len(attempts) > 1
    pipeline.apply_scene_settings = apply
    pipeline._subtitle_enabled = False
    overlay = SimpleNamespace(setVisible=lambda v: None, set_running=lambda v: None,
                              set_subtitle_checked=lambda v: None)
    subwin = SimpleNamespace(setVisible=lambda v: None, get_target_languages=lambda: set())
    controller = DesktopRuntime(pipeline, panel, window, overlay, subwin, lambda s: True)
    library = window.library
    new_scene = library.create("Other")
    assert not controller.switch(new_scene["id"] if isinstance(new_scene, dict) else new_scene)
    assert controller.status.snapshot.asr_state == "unavailable"
    assert popups == []
