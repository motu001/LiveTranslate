import os
import queue
import threading
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import torch  # noqa: F401
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QCoreApplication
import pytest


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def test_startup_defers_translation_client_until_saved_model_is_applied(qt_app, monkeypatch):
    import main
    from copy import deepcopy
    import yaml
    from pathlib import Path

    config = yaml.safe_load((Path(__file__).resolve().parents[1] / "config.yaml").read_text("utf-8"))
    config = deepcopy(config)
    config["translation"]["api_key"] = ""
    monkeypatch.setattr(main, "AudioCapture", lambda **kwargs: SimpleNamespace())
    monkeypatch.setattr(main, "VADProcessor", lambda **kwargs: SimpleNamespace())
    monkeypatch.setattr(main, "TranscriptWriter", lambda path: SimpleNamespace())
    constructed = []
    def forbidden_default_client(**kwargs):
        constructed.append(True)
        raise AssertionError("Default translation client must not be created before saved settings")
    monkeypatch.setattr(main, "Translator", forbidden_default_client)
    app = main.LiveTranslateApp(config)
    try:
        assert app._translator is None
        assert constructed == []
        assert not app._running
    finally:
        app._tl_executor.shutdown(wait=True)


def test_queued_output_is_rejected_at_receiver_after_clear(qt_app):
    from pipeline_output import PipelineOutput
    generation = [0]
    received = []
    output = PipelineOutput(lambda: generation[0])
    thread = threading.Thread(target=lambda: output.post(0, lambda: received.append("old")))
    thread.start()
    thread.join()
    generation[0] += 1
    QCoreApplication.processEvents()
    assert received == []
    output.post(1, lambda: received.append("new"))
    assert received == ["new"]


def runtime():
    from main import LiveTranslateApp
    app = object.__new__(LiveTranslateApp)
    app._context_generation = 0
    app._context_lock = threading.RLock()
    app._task_context = threading.local()
    app._paused = False
    app._running = False
    app._applying_scene = False
    app._scene_busy = False
    app._quitting = False
    app._asr_queue = queue.Queue()
    app._vad_lock = threading.Lock()
    app._vad = SimpleNamespace(_reset=lambda: None)
    app._transcript_pending = set()
    app._transcript = SimpleNamespace(finalize_no_translation=lambda msg_id: None)
    app._interim_pending = "old"
    app._interim_active = True
    app._overlay = None
    app._subwin = None
    app._msg_id = 99
    return app


def test_invalidation_clears_old_audio_and_pending_without_reusing_ids():
    app = runtime()
    app._enqueue_asr("vad_flush", "audio")
    assert app._asr_queue.get_nowait() == (0, "vad_flush", "audio")
    app._enqueue_asr("interim", None)
    assert app.invalidate_context() == 1
    assert app._asr_queue.empty()
    assert not app._interim_pending
    assert app._msg_id == 99


def test_paused_or_busy_pipeline_does_not_enqueue_audio():
    app = runtime()
    app._paused = True
    app._enqueue_asr("vad_flush", "old")
    app._paused = False
    app._scene_busy = True
    app._enqueue_asr("vad_flush", "old")
    assert app._asr_queue.empty()


def test_resume_before_start_starts_existing_pipeline_once():
    app = runtime()
    events = []
    def start():
        events.append("start")
        app._running = True
    app.start = start
    app.resume()
    app.resume()
    assert events == ["start"]


def test_stale_asr_return_cannot_be_committed():
    app = runtime()
    app._asr_lock = threading.RLock()
    app._asr_ready = True
    app._asr_type = "funasr"
    app._funasr_model_key = "sensevoice-small"
    app._asr_error_count = 0
    app._asr_restart_count = 0
    app._apply_pending_asr_settings = lambda *args: None
    app._log_mem_after_asr = lambda *args: None
    def recognize(audio, **kwargs):
        app.invalidate_context()
        return {"text": "late speech", "language": "en"}
    app._asr = SimpleNamespace(transcribe=recognize)
    result, elapsed = app._run_asr([0] * 16000, "segment")
    assert result is None
    assert elapsed == 0


def test_translation_captures_translator_and_discards_stale_stats(qt_app):
    from pipeline_output import PipelineOutput
    app = runtime()
    app._output = PipelineOutput(lambda: app._context_generation)
    app._translate_count = 0
    app._asr_count = 1
    app._total_prompt_tokens = app._total_completion_tokens = 0
    app._input_price = app._output_price = 0
    app._subtitle_enabled = False
    writes = []
    app._transcript.write_translation = lambda *args: writes.append(args)
    class OldTranslator:
        last_usage = (5, 6)
        def translate_iter(self, text, lang):
            yield "partial"
            app.invalidate_context()
            yield "late"
    app._translator = SimpleNamespace(translate_iter=lambda *args: pytest.fail("new translator used"))
    app._translate_async(1, "speech", "en", None, OldTranslator(), "zh", 0)
    QCoreApplication.processEvents()
    assert app._translate_count == 0
    assert writes == []


def test_transcription_only_never_submits_translation(qt_app):
    from pipeline_output import PipelineOutput
    app = runtime()
    app._output = PipelineOutput(lambda: app._context_generation)
    app._panel = None
    app._asr_count = app._translate_count = 0
    app._total_prompt_tokens = app._total_completion_tokens = 0
    app._input_price = app._output_price = 0
    app._target_language = "zh"
    app._translator = None
    app._subtitle_enabled = False
    app._subtitle_languages = set()
    events = []
    app._transcript.write_original = lambda *args: events.append(args)
    app._tl_executor = SimpleNamespace(submit=lambda *args: pytest.fail("external translation submitted"))
    app._process_segment_text("English original", "en", 20)
    assert app._asr_count == 1
    assert len(events) == 1
    assert not app._transcript_pending


def test_desktop_controller_synchronizes_start_pause_and_output(qt_app):
    from main import DesktopRuntime
    from scenes import SceneLibrary
    settings = SceneLibrary({"models": [], "active_model": None}).settings
    saved = []
    panel = SimpleNamespace(get_settings=lambda: settings.copy(), _current_settings=settings,
                            flush_pending_settings=lambda: None)
    app = runtime()
    app._translator = None
    app._panel = panel
    app._asr_ready = True
    app._subtitle_enabled = False
    app._subtitle_languages = set()
    app.start = lambda: setattr(app, "_running", True)
    views = []
    desktop = SimpleNamespace(library=SceneLibrary(settings), set_running=lambda v: views.append(v),
                              set_output_visibility=lambda *v: None, refresh_settings=lambda s: None,
                              set_busy=lambda v: None)
    overlay = SimpleNamespace(set_running=lambda v: None, setVisible=lambda v: None,
                              set_subtitle_checked=lambda v: None)
    subwin = SimpleNamespace(setVisible=lambda v: None, get_target_languages=lambda: {"zh"})
    controller = DesktopRuntime(app, panel, desktop, overlay, subwin, lambda s: saved.append(s) or True)
    assert controller.start()
    controller.pause()
    assert views == [True, False]
    controller.set_overlay(True)
    assert settings["overlay_enabled"] is True
    assert saved[-1]["overlay_enabled"] is True


def test_runtime_metadata_persistence_does_not_reapply_pipeline(qt_app):
    from main import DesktopRuntime
    from scenes import SceneLibrary
    settings = SceneLibrary({"models": [], "active_model": None}).settings
    panel = SimpleNamespace(get_settings=lambda: settings.copy(), _current_settings=settings)
    app = runtime()
    app.apply_runtime_settings = lambda s: pytest.fail("metadata reapplied pipeline")
    desktop = SimpleNamespace(library=SceneLibrary(settings), refresh_settings=lambda s: True)
    controller = DesktopRuntime(app, panel, desktop, None, None, lambda s: True)
    controller.save({**settings, "desktop_theme": "dark"})
    assert panel._current_settings["desktop_theme"] == "dark"


def test_overlay_clear_button_clears_shared_session(qt_app):
    from subtitle_overlay import SubtitleOverlay
    from session_state import SessionState
    overlay = SubtitleOverlay({})
    state = SessionState()
    state.attach(overlay)
    overlay.add_message(1, "12:00", "original", "en", 10)
    assert len(state.messages) == 1
    overlay._handle.clear_clicked.emit()
    assert state.messages == ()
    overlay.deleteLater()


def test_overlay_none_model_does_not_crash(qt_app):
    from subtitle_overlay import SubtitleOverlay
    overlay = SubtitleOverlay({})
    overlay.set_models([{"name": "Model"}], None)
    assert overlay._handle._model_combo.currentIndex() == -1
    overlay.deleteLater()


def test_switch_asr_unchanged_ready_returns_explicit_success():
    app = runtime()
    app._panel = SimpleNamespace(get_settings=lambda: {"asr_engine": "funasr", "asr_device": "cpu",
                                                       "funasr_model": "sensevoice-small"})
    app._config = {"asr": {"model_size": "medium", "compute_type": "float16"}}
    app._funasr_model_key = "sensevoice-small"
    app._asr_device = "cpu"
    app._asr = SimpleNamespace(status="ready")
    app._asr_lock = threading.RLock()
    app._asr_ready = True
    app._asr_signature = ("funasr", "sensevoice-small", "cpu", "ms", "float16")
    assert app._switch_asr_engine("funasr") is True


def test_scene_apply_suppresses_panel_signal_and_propagates_failed_engine():
    app = runtime()
    calls = []
    settings = {"active_model": None}
    class Panel:
        def load_scene_settings(self, value):
            app._on_settings_changed(value)
        def get_settings(self):
            return settings
    app._panel = Panel()
    app.apply_runtime_settings = lambda value: calls.append(value) or False
    assert app.apply_scene_settings(settings) is False
    assert calls == [settings]
    assert app._applying_scene is False


def test_queued_real_overlay_output_never_repopulates_after_invalidation(qt_app):
    from subtitle_overlay import SubtitleOverlay
    from session_state import SessionState
    from pipeline_output import PipelineOutput
    app = runtime()
    app._overlay = SubtitleOverlay({})
    state = SessionState()
    state.attach(app._overlay)
    app._output = PipelineOutput(lambda: app._context_generation)
    thread = threading.Thread(target=lambda: app._post_output(0, "add_message", 1, "12:00", "late", "en", 1))
    thread.start()
    thread.join()
    app.invalidate_context()
    app._overlay.clear()
    QCoreApplication.processEvents()
    assert state.messages == ()
    assert app._overlay._messages == {}
    app._overlay.deleteLater()


def test_quit_before_start_closes_resources_without_flushing_old_audio():
    app = runtime()
    events = []
    app._audio = SimpleNamespace(stop=lambda: events.append("audio"))
    app._capture_thread = app._asr_thread = None
    app._tl_executor = SimpleNamespace(shutdown=lambda **kwargs: events.append("executor"))
    app._transcript.close = lambda: events.append("transcript")
    app._mem_periodic_timer = None
    app._mem_snapshot = lambda: {"rss": 1, "gpu_alloc": 0, "gpu_reserved": 0}
    app._mem_baseline_mb = 1
    app._mem_asr_call_count = app._asr_count = 0
    app._shutdown_asr_worker = lambda: events.append("asr")
    app.stop()
    assert events == ["audio", "executor", "transcript", "asr"]
    assert app._quitting


def test_audio_enqueued_with_old_capture_generation_is_discarded():
    app = runtime()
    app.invalidate_context()
    app._enqueue_asr("vad_flush", "old", generation=0)
    assert app._asr_queue.empty()


def test_runtime_save_preserves_missing_active_model_reference(qt_app):
    from main import DesktopRuntime
    from scenes import SceneLibrary
    library = SceneLibrary({"models": [{"id": "gone", "name": "Old"}], "active_model": 0})
    settings = library.settings.copy()
    settings["models"] = []
    settings["active_model"] = None
    panel = SimpleNamespace(get_settings=lambda: settings.copy(), _current_settings=settings)
    desktop = SimpleNamespace(library=library, refresh_settings=lambda s: True)
    controller = DesktopRuntime(runtime(), panel, desktop, None, None, lambda s: True)
    controller.save(settings)
    assert library.settings["scenes"][0]["translation_model_id"] == "gone"


def test_failed_ordinary_settings_are_not_persisted(qt_app, monkeypatch):
    from main import QMessageBox
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: None)
    from main import DesktopRuntime
    from scenes import SceneLibrary
    settings = SceneLibrary({"models": [], "active_model": None, "target_language": "zh"}).settings
    panel = SimpleNamespace(get_settings=lambda: settings.copy(), _current_settings=settings)
    pipeline = runtime()
    pipeline.apply_runtime_settings = lambda s: False
    pipeline.apply_scene_settings = lambda s: True
    desktop = SimpleNamespace(library=SceneLibrary(settings), set_busy=lambda v: None,
                              refresh_settings=lambda s: True)
    saved = []
    controller = DesktopRuntime(pipeline, panel, desktop, None, None, lambda s: saved.append(s) or True)
    failed = {**settings, "target_language": "ja"}
    assert controller.apply_settings(failed) is False
    controller.save(failed)
    assert saved[-1]["target_language"] == "zh"
    assert panel._current_settings["target_language"] == "zh"


def test_removing_active_model_disables_deleted_translator():
    app = runtime()
    app._translator = object()
    app._panel = SimpleNamespace(get_active_model=lambda: None)
    app._on_models_list_changed([], -1)
    assert app._translator is None


def test_failure_save_does_not_discard_later_valid_output_edit(qt_app):
    from main import DesktopRuntime
    from scenes import SceneLibrary
    settings = SceneLibrary({"models": [], "active_model": None}).settings
    panel = SimpleNamespace(get_settings=lambda: settings.copy(), _current_settings=settings)
    desktop = SimpleNamespace(library=SceneLibrary(settings), refresh_settings=lambda s: True)
    saved = []
    controller = DesktopRuntime(runtime(), panel, desktop, None, None, lambda s: saved.append(s) or True)
    controller._settings_failed = True
    controller.save({**settings, "target_language": "ja"})
    controller.save({**panel._current_settings, "overlay_enabled": True})
    assert saved[-1]["overlay_enabled"] is True


def test_same_language_subtitle_keeps_original_in_translation_line(qt_app):
    from pipeline_output import PipelineOutput
    app = runtime()
    app._output = PipelineOutput(lambda: app._context_generation)
    app._panel = None
    app._asr_count = app._translate_count = 0
    app._total_prompt_tokens = app._total_completion_tokens = 0
    app._input_price = app._output_price = 0
    app._target_language = "en"
    app._translator = object()
    app._subtitle_enabled = True
    app._subtitle_languages = {"en"}
    app._transcript.write_original = lambda *args: None
    received = []
    app._subwin = SimpleNamespace(update_text=lambda text, translations: received.append(translations))
    app._process_segment_text("Original speech", "en", 10)
    assert received == [{"en": "Original speech"}]


def test_missing_selected_audio_device_rejected_before_runtime_apply():
    app = runtime()
    devices = [{"name": "Speaker", "maxOutputChannels": 2, "hostApi": 7},
               {"name": "Speaker [Loopback]", "maxInputChannels": 2, "hostApi": 7, "isLoopbackDevice": True},
               {"name": "Microphone", "maxInputChannels": 1, "hostApi": 7}]
    app._audio = SimpleNamespace(_get_wasapi_info=lambda: {"index": 7}, _pa=SimpleNamespace(
        get_device_count=lambda: len(devices), get_device_info_by_index=lambda i: devices[i]))
    app.validate_scene_settings({"audio_device": "Speaker", "mic_device": "Microphone"})
    app.validate_scene_settings({"audio_device": "__disabled__", "mic_device": "__default__"})
    with pytest.raises(ValueError, match="Audio device"):
        app.validate_scene_settings({"audio_device": "Missing speaker"})
    with pytest.raises(ValueError, match="Microphone"):
        app.validate_scene_settings({"mic_device": "Missing microphone"})


def test_delayed_subtitle_is_canceled_by_context_invalidation(qt_app):
    from subtitle_window import SubtitleWindow
    from pipeline_output import PipelineOutput
    from PyQt6.QtTest import QTest
    app = runtime()
    app._output = PipelineOutput(lambda: app._context_generation)
    subwin = SubtitleWindow({"sentences": 3})
    app._subwin = subwin
    subwin._min_display_ms = 100
    subwin.update_text("completed", {"zh": "completed"})
    subwin.update_text("old pending", {"zh": "late"})
    assert subwin._pending_segment_timers
    app.invalidate_context()
    QTest.qWait(130)
    assert [text for text, _ in subwin._sentences] == ["completed"]
    subwin.update_text("new", {"zh": "new"})
    assert [text for text, _ in subwin._sentences] == ["completed", "new"]
    subwin.deleteLater()


@pytest.mark.parametrize("settings,devices,wasapi", [
    ({"audio_device": "Foreign speaker"}, [
        {"name": "Foreign speaker", "maxOutputChannels": 2, "hostApi": 3}], {"index": 7}),
    ({"mic_device": "Foreign mic"}, [
        {"name": "Foreign mic", "maxInputChannels": 1, "hostApi": 3}], {"index": 7}),
    ({"audio_device": "No loopback"}, [
        {"name": "No loopback", "maxOutputChannels": 2, "hostApi": 7},
        {"name": "Other [Loopback]", "maxInputChannels": 2, "hostApi": 7, "isLoopbackDevice": True}], {"index": 7}),
    ({"audio_device": "Missing WASAPI"}, [
        {"name": "Missing WASAPI", "maxOutputChannels": 2, "hostApi": 3}], None),
])
def test_scene_rejects_devices_actual_wasapi_capture_cannot_map(settings, devices, wasapi):
    app = runtime()
    app._audio = SimpleNamespace(_get_wasapi_info=lambda: wasapi, _pa=SimpleNamespace(
        get_device_count=lambda: len(devices), get_device_info_by_index=lambda i: devices[i]))
    with pytest.raises(ValueError):
        app.validate_scene_settings(settings)


@pytest.mark.parametrize("failure", [False, OSError("write failed")])
def test_failed_persistence_retries_identical_settings(qt_app, monkeypatch, failure):
    from main import DesktopRuntime, QMessageBox
    from scenes import SceneLibrary
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: None)
    settings = SceneLibrary({"models": [], "active_model": None}).settings
    panel = SimpleNamespace(get_settings=lambda: settings.copy(), _current_settings=settings)
    desktop = SimpleNamespace(library=SceneLibrary(settings), refresh_settings=lambda s: True)
    attempts = []
    def persist(value):
        attempts.append(value)
        if len(attempts) == 1:
            if isinstance(failure, Exception):
                raise failure
            return failure
        return True
    controller = DesktopRuntime(runtime(), panel, desktop, None, None, persist)
    controller.save(settings)
    assert controller._last_saved is None
    controller.save(settings)
    assert len(attempts) == 2
    assert controller._last_saved == settings


def test_atomic_save_reports_failure_and_success(tmp_path, monkeypatch):
    import control_panel
    monkeypatch.setattr(control_panel, "SETTINGS_FILE", tmp_path / "settings.json")
    assert control_panel._save_settings({"value": 1}) is True
    monkeypatch.setattr(control_panel, "SETTINGS_FILE", tmp_path / "missing" / "settings.json")
    assert control_panel._save_settings({"value": 2}) is False


@pytest.mark.parametrize("exception", [False, True])
def test_apply_and_restore_failure_stays_paused_and_updates_views(qt_app, monkeypatch, exception):
    from main import DesktopRuntime, QMessageBox
    from scenes import SceneLibrary
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: errors.append(args[-1]))
    settings = SceneLibrary({"models": [], "active_model": None, "target_language": "zh"}).settings
    panel = SimpleNamespace(get_settings=lambda: settings.copy(), _current_settings=settings)
    pipeline = runtime()
    pipeline._running = True
    def fail(value):
        if exception:
            raise RuntimeError("activation failed")
        return False
    pipeline.apply_runtime_settings = pipeline.apply_scene_settings = fail
    states = []
    desktop = SimpleNamespace(library=SceneLibrary(settings), set_busy=lambda v: None,
                              refresh_settings=lambda s: None, set_running=states.append)
    overlay = SimpleNamespace(set_running=lambda v: None)
    controller = DesktopRuntime(pipeline, panel, desktop, overlay, None, lambda s: True)
    assert controller.apply_settings({**settings, "target_language": "ja"}) is False
    assert pipeline._paused
    assert states[-1] is False
    assert errors
    assert panel._current_settings["target_language"] == "zh"


def test_quit_flush_persists_latest_debounced_edit_without_restart(qt_app):
    from main import DesktopRuntime
    from scenes import SceneLibrary
    settings = SceneLibrary({"models": [], "active_model": None}).settings
    panel = SimpleNamespace(get_settings=lambda: panel._current_settings.copy(), _current_settings=settings)
    desktop = SimpleNamespace(library=SceneLibrary(settings), refresh_settings=lambda s: True)
    pipeline = runtime()
    pipeline._quitting = True
    saved = []
    controller = DesktopRuntime(pipeline, panel, desktop, None, None, lambda s: saved.append(s) or True)
    def flush():
        panel._current_settings["target_language"] = "ja"
        controller.save(panel.get_settings())
    panel.flush_pending_settings = flush
    controller.flush_for_quit()
    assert saved[-1]["target_language"] == "ja"
    assert pipeline._quitting
    assert not pipeline._running


def test_explicit_clear_removes_completed_and_pending_obs_text(qt_app):
    from subtitle_window import SubtitleWindow
    from subtitle_overlay import SubtitleOverlay
    from pipeline_output import PipelineOutput
    from PyQt6.QtTest import QTest
    app = runtime()
    app._output = PipelineOutput(lambda: app._context_generation)
    app._subwin = SubtitleWindow({"sentences": 3})
    overlay = SubtitleOverlay({})
    overlay.clear_signal.connect(app.clear_output)
    app._subwin._min_display_ms = 100
    app._subwin.update_text("completed", {"zh": "completed"})
    app._subwin.update_text("pending", {"zh": "pending"})
    overlay.clear()
    QTest.qWait(120)
    assert app._subwin._sentences == []
    assert not app._subwin._pending_segment_timers
    app._subwin.deleteLater()
    overlay.deleteLater()
