import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import torch  # noqa: F401
import pytest
import yaml
from pathlib import Path
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest, QSignalSpy
from PyQt6.QtCore import Qt

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def app():
    from PyQt6.QtGui import QFontDatabase, QFont
    application = QApplication.instance() or QApplication([])
    if not QFontDatabase.families():
        for path in ('C:/Windows/Fonts/segoeui.ttf', 'C:/Windows/Fonts/msyh.ttc'):
            if Path(path).exists():
                QFontDatabase.addApplicationFont(path)
        application.setFont(QFont('Segoe UI', 10))
    return application


@pytest.fixture
def panel(app, monkeypatch):
    import audio_capture
    import control_panel
    monkeypatch.setattr(audio_capture, "list_output_devices", lambda: ["Speaker"])
    monkeypatch.setattr(audio_capture, "list_input_devices", lambda: ["Microphone"])
    monkeypatch.setattr(control_panel, "_load_saved_settings", lambda: None)
    saves = []
    config = yaml.safe_load((ROOT / "config.yaml").read_text("utf-8"))
    widget = control_panel.ControlPanel(config, saved_settings={
        "models": [], "active_model": None, "audio_device": "__disabled__",
        "asr_engine": "funasr", "asr_device": "cpu", "target_language": "zh",
    }, embedded=True, save_callback=saves.append)
    widget.test_saves = saves
    yield widget
    widget.flush_pending_settings()
    widget.deleteLater()
    app.processEvents()


@pytest.fixture
def window(panel, app):
    from desktop_window import DesktopWindow
    from session_state import SessionState
    session = SessionState()
    widget = DesktopWindow(panel, session, panel.get_settings())
    widget.show()
    app.processEvents()
    yield widget
    widget.hide()
    widget.deleteLater()
    app.processEvents()


def test_navigation_reuses_configuration_pages_and_empty_state(window, panel):
    assert window.navigation.count() == 6
    assert window.empty_state.isVisible()
    window.navigation.setCurrentRow(1)
    assert window.pages.currentWidget() is window.scene_editor
    window.navigation.setCurrentRow(2)
    assert panel._asr_engine.window() is window
    assert panel._model_list.window() is window
    assert not window.windowFlags() & Qt.WindowType.FramelessWindowHint


def test_shared_session_safe_render_and_actions(window, app, tmp_path):
    start = QSignalSpy(window.start_requested)
    pause = QSignalSpy(window.pause_requested)
    clear = QSignalSpy(window.clear_requested)
    window.start_button.click()
    assert len(start) == 1
    window.set_running(True)
    window.start_button.click()
    assert len(pause) == 1
    window.session.add_message(7, "12:00", '<img src="secret"> & source', 'ja', 45)
    window.session.update_streaming(7, '<script>partial</script>')
    window.session.update_translation(7, '<b>final</b> & translated', 100)
    QTest.qWait(150)
    plain = window.transcript.toPlainText()
    assert '<b>final</b> & translated' in plain
    assert '<img src="secret"> & source' in plain
    assert 'partial' not in plain
    assert len(window.session.messages) == 1
    assert not window.empty_state.isVisible()
    window.copy_button.click()
    assert QApplication.clipboard().text() == window.session.text('both')
    path = tmp_path / 'transcript.txt'
    window.export_text(path)
    assert path.read_text('utf-8') == window.session.text('both')
    window.clear_button.click()
    assert len(clear) == 1
    assert len(window.session.messages) == 1


def test_restore_controls_cancels_all_pending_saves(panel, window):
    from copy import deepcopy
    panel._prompt_edit.setPlainText('old pending prompt')
    panel._min_speech.setValue(2)
    panel._subtitle_widget._width_spin.setValue(700)
    settings = deepcopy(window.settings)
    settings.update(asr_engine='remote-whisper', asr_language='ja', asr_device='cpu',
                    audio_device='Speaker', mic_device='Microphone', remote_asr_url='http://localhost:8765',
                    vad_mode='energy', vad_threshold=0.7, energy_threshold=0.04,
                    min_speech_duration=1.5, max_speech_duration=9, silence_mode='fixed',
                    silence_duration=1.2, incremental_asr=False, interim_interval=3,
                    timeout=12, whisper_pad_seconds=0.8, sensevoice_pad_seconds=0.9,
                    system_prompt='new prompt', subtitle_mode={'click_through': True, 'window_width': 850})
    changed = QSignalSpy(panel.settings_changed)
    panel.load_scene_settings(settings)
    assert len(changed) == 1
    assert panel._asr_engine.currentIndex() == 3
    assert panel._remote_group.isVisible() is False  # page is not selected
    assert not panel._remote_group.isHidden()
    assert panel._prompt_edit.toPlainText() == 'new prompt'
    assert panel._min_speech.value() == 1.5
    assert panel._silence_duration.value() == 1.2
    assert panel._silence_duration.isEnabled()
    assert panel._audio_device.currentText() == 'Speaker'
    assert panel._mic_device.currentText() == 'Microphone'
    assert panel._subtitle_widget._click_through_check.isChecked()
    assert panel._subtitle_widget._width_spin.value() == 850
    QTest.qWait(750)
    assert not panel.test_saves
    assert len(changed) == 1
    assert panel.get_active_model() is None


def test_scene_crud_requests_are_not_activation_and_share_is_private(window):
    old = window.library.settings['active_scene_id']
    changed = QSignalSpy(window.settings_changed)
    scene = window.scene_editor.create_scene('Meeting', 'meeting')
    assert len(changed) == 1
    assert scene['id'] != old
    requested = QSignalSpy(window.scene_requested)
    window.scene_picker.setCurrentIndex(window.scene_picker.findData(scene['id']))
    assert list(requested[0]) == [scene['id']]
    assert window.library.settings['active_scene_id'] == old
    assert window.scene_picker.currentData() == old
    duplicate = window.library.duplicate(scene['id'])
    assert duplicate['id'] != scene['id']
    window.scene_editor.rename_scene(scene['id'], 'Renamed')
    payload = window.scene_editor.share_preview(scene['id'])
    assert 'system_prompt' not in payload
    assert 'translation_model_id' not in payload
    assert 'api_key' not in payload
    assert 'system_prompt' in window.scene_editor.share_preview(scene['id'], True)
    imported = window.scene_editor.import_text(payload)
    assert imported['id'] != scene['id']
    assert imported['translation_model_id'] is None
    assert window.library.settings['active_scene_id'] == old
    assert len(window.library.settings['scenes']) == 4


def test_model_ids_survive_edit_duplicate_and_removal(panel, window, monkeypatch):
    import control_panel
    class Dialog:
        def __init__(self, *args):
            pass
        def exec(self):
            return True
        def get_data(self):
            return {'name': 'Edited', 'model': 'test', 'api_base': '', 'api_key': ''}
    monkeypatch.setattr(control_panel, 'ModelEditDialog', Dialog)
    panel._add_model()
    first = panel.get_settings()['models'][0]['id']
    panel._model_list.setCurrentRow(0)
    panel._edit_model()
    assert panel.get_settings()['models'][0]['id'] == first
    panel._model_list.setCurrentRow(0)
    panel._dup_model()
    second = panel.get_settings()['models'][1]['id']
    assert second != first
    panel._current_settings['active_model'] = 1
    panel._model_list.setCurrentRow(0)
    panel._remove_model()
    assert panel.get_settings()['active_model'] == 0
    assert panel.get_active_model()['id'] == second
    spy = QSignalSpy(panel.models_list_changed)
    panel._model_list.setCurrentRow(0)
    panel._remove_model()
    assert panel.get_active_model() is None
    assert spy[-1][1] == -1
    assert window.model_combo.currentData() is None


def test_theme_outputs_busy_metrics_and_tray_fallback(window, monkeypatch):
    from copy import deepcopy
    from PyQt6.QtWidgets import QMessageBox
    style = deepcopy(window.settings.get('style'))
    output = QSignalSpy(window.overlay_requested)
    window.set_output_visibility(True, True)
    assert not output
    assert window.overlay_button.isChecked()
    assert window.subtitle_button.isChecked()
    window.set_theme('dark')
    assert window.settings.get('style') == style
    assert window.palette().color(window.backgroundRole()).lightness() < 100
    QApplication.processEvents()
    assert window.transcript.palette().color(window.transcript.backgroundRole()).lightness() < 100
    assert window.navigation.palette().color(window.navigation.backgroundRole()).lightness() < 100
    window.set_theme('light')
    assert window.palette().color(window.backgroundRole()).lightness() > 200
    window.set_theme('system')
    window.set_busy(True)
    assert not window.scene_picker.isEnabled()
    assert not window.scene_editor.isEnabled()
    window.set_busy(False)
    before = window.transcript.toHtml()
    window.session.update_monitor(0.4, 0.6, None)
    window.session.update_stats(3, 2, 12, 20, 0.1234)
    assert window.transcript.toHtml() == before
    assert '3/2' in window.status_label.text()
    quit_spy = QSignalSpy(window.quit_requested)
    window.set_tray_available(True)
    window.close()
    assert not window.isVisible()
    assert not quit_spy
    window.show()
    window.set_tray_available(False)
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.Cancel)
    window.close()
    assert window.isVisible()
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.Yes)
    window.close()
    assert len(quit_spy) == 1


def test_deleted_model_reference_stays_unmapped(window, panel):
    panel._current_settings['models'] = [{'id': 'model-a', 'name': 'A', 'model': 'a', 'api_base': '', 'api_key': ''}]
    panel._current_settings['active_model'] = 0
    panel._emit_models_list_changed()
    scene_id = window.library.settings['active_scene_id']
    assert window.library.settings['scenes'][0]['translation_model_id'] == 'model-a'
    panel._refresh_model_list()
    panel._model_list.setCurrentRow(0)
    panel._remove_model()
    assert window.library.settings['scenes'][0]['translation_model_id'] == 'model-a'
    with pytest.raises(ValueError, match='reference'):
        window.library.resolve(scene_id)


def test_export_preview_requires_consent_and_prompt_opt_in(window, monkeypatch):
    from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QCheckBox, QTextEdit, QFileDialog
    scene = window.library.settings['scenes'][0]
    scene['settings']['system_prompt'] = 'private prompt'
    paths = []
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: paths.append(True))
    def inspect(dialog):
        include, consent = dialog.findChildren(QCheckBox)
        save = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save)
        preview = dialog.findChild(QTextEdit)
        assert not include.isChecked()
        assert not consent.isChecked()
        assert not save.isEnabled()
        assert 'private prompt' not in preview.toPlainText()
        consent.setChecked(True)
        assert save.isEnabled()
        include.setChecked(True)
        assert 'private prompt' in preview.toPlainText()
        assert not save.isEnabled()
        return 0
    monkeypatch.setattr(QDialog, 'exec', inspect)
    window.scene_editor.buttons['export'].click()
    assert paths == []


def test_active_delete_is_only_transaction_intent(window, monkeypatch):
    from PyQt6.QtWidgets import QMessageBox, QInputDialog
    old = window.library.settings['active_scene_id']
    replacement = window.scene_editor.create_scene('Replacement')
    window.scene_editor.list.setCurrentRow(0)
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QInputDialog, 'getItem', lambda *args, **kwargs: ('Replacement', True))
    intent = QSignalSpy(window.delete_active_scene_requested)
    window.scene_editor.buttons['delete'].click()
    assert intent[0] == [old, replacement['id']]
    assert window.library.settings['active_scene_id'] == old
    assert len(window.library.settings['scenes']) == 2


def test_autosave_flush_and_library_identity_survive_stale_panel(window, panel):
    scene = window.scene_editor.create_scene('New scene')
    panel._prompt_edit.setPlainText('edited prompt')
    panel._min_speech.setValue(1.7)
    panel.flush_pending_settings()
    assert len(panel.test_saves) >= 1
    assert window.library.settings['scenes'][0]['settings']['system_prompt'] == 'edited prompt'
    assert window.library.settings['scenes'][0]['settings']['min_speech_duration'] == 1.7
    assert scene['id'] in [s['id'] for s in window.library.settings['scenes']]
    assert len(window.library.settings['scenes']) == 2


def test_restored_global_controls_and_no_scroll_jump(window, panel):
    settings = dict(window.settings, hub='hf', ui_lang='en', auto_save_transcript=True)
    panel.load_scene_settings(settings)
    assert panel._hub_combo.currentIndex() == 1
    assert panel._ui_lang_combo.currentIndex() == 0
    assert panel._auto_save_transcript_cb.isChecked()
    for index in range(30):
        window.session.add_message(index, '12:00', 'source line ' * 12, 'en', 20)
    QTest.qWait(80)
    window.auto_scroll.setChecked(False)
    scrollbar = window.transcript.verticalScrollBar()
    scrollbar.setValue(scrollbar.maximum() // 2)
    old = scrollbar.value()
    window.session.update_streaming(29, 'translated')
    QTest.qWait(150)
    assert scrollbar.value() == old


@pytest.mark.parametrize('size', [(640, 420), (900, 600), (1120, 760)])
def test_small_window_scrolls_and_keeps_navigation_reachable(window, app, size):
    from PyQt6.QtWidgets import QScrollArea
    window.resize(*size)
    app.processEvents()
    assert window.navigation.isVisible()
    assert window.width() <= max(size[0], window.minimumWidth())
    assert isinstance(window.pages.widget(0), QScrollArea)
    assert window.pages.widget(0).widgetResizable()
    assert window.pages.widget(0).horizontalScrollBar().maximum() == 0
    for widget in (window.start_button, window.overlay_button, window.subtitle_button,
                   window.model_combo, window.copy_button, window.export_button, window.clear_button):
        point = widget.mapTo(window.pages.widget(0).viewport(), widget.rect().topLeft())
        assert point.x() >= 0
        assert point.x() + widget.width() <= window.pages.widget(0).viewport().width()
    window.navigation.setCurrentRow(1)
    assert window.scene_editor.findChild(QScrollArea).widgetResizable()
    window.navigation.setCurrentRow(4)
    assert window.theme_combo.window() is window


def test_display_text_mode_and_prompt_only_autosave(window, panel):
    window.session.add_message(1, '12:00', 'unique source', 'en', 12)
    window.session.update_translation(1, 'unique translation', 30)
    window.text_mode.setCurrentIndex(window.text_mode.findData('original'))
    QTest.qWait(150)
    assert 'unique source' in window.transcript.toPlainText()
    assert 'unique translation' not in window.transcript.toPlainText()
    window.text_mode.setCurrentIndex(window.text_mode.findData('translation'))
    QTest.qWait(150)
    assert 'unique source' not in window.transcript.toPlainText()
    assert 'unique translation' in window.transcript.toPlainText()
    panel._prompt_edit.setPlainText('prompt only change')
    QTest.qWait(800)
    assert window.library.settings['scenes'][0]['settings']['system_prompt'] == 'prompt only change'


def test_settings_log_only_reports_safe_scalar_fields(panel, caplog):
    import logging
    panel._current_settings.update(
        cache_path='PRIVATE_CACHE_PATH',
        download_proxy='http://PRIVATE_PROXY_PASSWORD@localhost',
        unknown_private='PRIVATE_UNKNOWN_VALUE',
        scenes=[{'system_prompt': 'PRIVATE_SCENE_PROMPT'}],
        custom_private={'token': 'PRIVATE_CUSTOM_TOKEN'},
        active_scene_id='PRIVATE_SCENE_ID',
    )
    panel._prompt_edit.setPlainText('PRIVATE_PROMPT')
    panel._current_settings['models'] = [{'id': 'a', 'name': 'test', 'api_key': 'PRIVATE_API_KEY'}]
    with caplog.at_level(logging.INFO, logger='LiveTranslate.Panel'):
        panel._apply_settings()
    text = '\n'.join(record.getMessage() for record in caplog.records)
    assert 'Settings applied:' in text
    assert 'timeout' in text
    assert 'PRIVATE_' not in text
    assert 'cache_path' not in text
    assert 'download_proxy' not in text
    assert 'unknown_private' not in text
    assert 'custom_private' not in text
    assert 'active_scene_id' not in text
    assert 'models' not in text
    assert 'scenes' not in text
    assert 'system_prompt' not in text


def test_refresh_preserves_unavailable_model_reference(window, panel):
    from copy import deepcopy
    settings = deepcopy(window.settings)
    settings['scenes'][0]['translation_model_id'] = 'removed-model'
    window.refresh_settings(settings)
    panel._min_speech.setValue(1.9)
    panel.flush_pending_settings()
    assert window.library.settings['scenes'][0]['translation_model_id'] == 'removed-model'


def test_panel_save_preserves_workspace_theme_and_geometry(window, panel):
    window.set_theme('dark')
    window._save_geometry()
    geometry = dict(window.settings['desktop_geometry'])
    panel._current_settings['desktop_theme'] = 'light'
    panel._current_settings['desktop_geometry'] = {'x': -100, 'y': -100, 'w': 1, 'h': 1}
    panel._min_speech.setValue(1.8)
    panel.flush_pending_settings()
    assert window.settings['desktop_theme'] == 'dark'
    assert window.settings['desktop_geometry'] == geometry


def test_active_mapping_redirects_to_authoritative_controls(window, monkeypatch):
    from PyQt6.QtWidgets import QDialog
    calls = []
    monkeypatch.setattr(QDialog, 'exec', lambda *args: calls.append(True))
    window.scene_editor.list.setCurrentRow(0)
    window.scene_editor.buttons['map'].click()
    assert not calls
    assert window.navigation.currentRow() == 2


def test_inactive_mapping_preserves_unavailable_connections(window, panel, monkeypatch):
    from PyQt6.QtWidgets import QDialog, QComboBox
    scene = window.scene_editor.create_scene('Mapped')
    owned = next(s for s in window.library.settings['scenes'] if s['id'] == scene['id'])
    owned['translation_model_id'] = 'unavailable-model'
    owned['settings'].update(asr_device='cuda:0', audio_device='Missing speaker', mic_device='Missing microphone')
    panel._asr_device.addItem('cuda:0 (GPU)')
    window.scene_editor.list.setCurrentRow(1)
    def inspect(dialog):
        model, audio, mic, device = dialog.findChildren(QComboBox)
        assert model.currentData() == 'unavailable-model'
        assert audio.currentData() == 'Missing speaker'
        assert mic.currentData() == 'Missing microphone'
        assert device.currentData() == 'cuda:0'
        assert device.findData('cuda:0') >= 0
        model.setCurrentIndex(model.findData(None))
        return 1
    monkeypatch.setattr(QDialog, 'exec', inspect)
    window.scene_editor.buttons['map'].click()
    assert owned['translation_model_id'] is None
    assert owned['settings']['asr_device'] == 'cuda:0'
    assert owned['settings']['audio_device'] == 'Missing speaker'
    assert owned['settings']['mic_device'] == 'Missing microphone'


def test_theme_changes_after_native_combo_popups_are_created(window, app):
    from PyQt6.QtWidgets import QComboBox
    for combo in window.findChildren(QComboBox):
        combo.view()
    for theme in ('dark', 'light', 'system', 'dark'):
        window.set_theme(theme)
        app.processEvents()
    assert window.transcript.palette().base().color().lightness() < 100
    assert window.navigation.palette().base().color().lightness() < 100


def test_new_i18n_keys_are_translated_in_both_languages():
    import re
    keys = set()
    for filename in ('desktop_window.py', 'scene_editor.py'):
        keys.update(re.findall(r'\bt\("((?:desktop|scene)_[a-z_]+)"\)', (ROOT / filename).read_text('utf-8')))
    for lang in ('en', 'zh'):
        strings = yaml.safe_load((ROOT / 'i18n' / (lang + '.yaml')).read_text('utf-8'))
        assert keys <= strings.keys()
