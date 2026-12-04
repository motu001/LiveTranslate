from test_desktop_window import app, panel, window  # noqa: F401
from test_desktop_integration import runtime
from test_runtime_status import wait_until
from PyQt6.QtTest import QSignalSpy
from types import SimpleNamespace


def test_local_asr_switch_tracks_real_state_and_is_hidden_for_remote(window):
    spy = QSignalSpy(window.local_asr_requested)
    window.runtime_status.set_asr('unavailable')
    window.local_asr_button.click()
    assert list(spy[0]) == [True]
    window.runtime_status.set_asr('ready')
    assert window.local_asr_button.isChecked()
    window.runtime_status.set_asr('loading')
    assert not window.local_asr_button.isEnabled()
    window.status_page.set_remote(True)
    assert window.status_page.local_asr_button.isHidden()


def test_stop_local_asr_pauses_and_releases_worker_without_quitting(window, panel):
    from main import DesktopRuntime
    pipeline = runtime()
    calls = []
    pipeline._asr_ready = True
    pipeline._asr = SimpleNamespace(shutdown=lambda: calls.append('shutdown'))
    pipeline._asr_type = 'funasr'
    pipeline.pause = lambda: calls.append('pause')
    controller = DesktopRuntime(pipeline, panel, window, None, None, lambda s: True)
    controller.set_local_asr_enabled(False)
    wait_until(lambda: controller.status.snapshot.asr_state == 'stopped')
    assert calls == ['pause', 'shutdown']
    assert not pipeline._asr_ready
    assert pipeline._asr is None
    assert not pipeline._quitting


def test_start_local_asr_loads_current_model_without_starting_capture(window, panel):
    from main import DesktopRuntime
    pipeline = runtime()
    pipeline._asr_ready = False
    calls = []
    def switch(kind, **kwargs):
        calls.append((kind, kwargs))
        pipeline._asr_ready = True
        return True
    pipeline._switch_asr_engine = switch
    controller = DesktopRuntime(pipeline, panel, window, None, None, lambda s: True)
    assert controller.set_local_asr_enabled(True)
    assert calls == [('funasr', {'force': True})]
    assert controller.status.snapshot.asr_state == 'ready'
    assert not pipeline._running

def test_manual_stop_survives_unrelated_settings_apply(window, panel):
    from main import DesktopRuntime
    pipeline = runtime()
    pipeline._asr_ready = False
    pipeline._asr = None
    pipeline.pause = lambda: None
    pipeline._config = {'asr': {'asr_engine': 'funasr'}}
    pipeline._vad.update_settings = lambda s: None
    pipeline._asr_type = None
    switches = []
    pipeline._switch_asr_engine = lambda *args, **kwargs: switches.append(args) or True
    pipeline._on_model_changed = lambda *args: None
    controller = DesktopRuntime(pipeline, panel, window, None, None, lambda s: True)
    controller.set_local_asr_enabled(False)
    wait_until(lambda: controller.status.snapshot.asr_state == 'stopped')
    pipeline.apply_runtime_settings({'asr_engine': 'funasr'})
    assert switches == []
