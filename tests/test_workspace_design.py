from test_desktop_window import app, panel, window  # noqa: F401

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QTextCursor
from PyQt6.QtTest import QSignalSpy, QTest
import pytest


def test_scene_secondary_actions_are_available_in_more(window):
    editor = window.scene_editor
    window.navigation.setCurrentRow(1)
    assert editor.more_button.menu() is editor.more_menu
    for key in ('duplicate', 'rename', 'delete', 'template', 'map', 'import', 'export'):
        assert key in editor.more_actions
        assert not editor.buttons[key].isVisible()
    before = editor.list.count()
    editor.more_actions['duplicate'].trigger()
    assert editor.list.count() == before + 1
    requested = QSignalSpy(editor.scene_requested)
    editor.buttons['activate'].click()
    assert requested[0] == [editor.selected_id()]


def test_scene_details_show_selected_configuration_without_credentials(window):
    editor = window.scene_editor
    scene = editor.create_scene('Conference', 'meeting')
    owned = next(s for s in window.library.settings['scenes'] if s['id'] == scene['id'])
    owned['settings'].update(asr_language='ja', target_language='en', audio_device='Conference speakers')
    window.library.settings['models'] = [{'id': 'demo-model', 'name': 'Local model', 'api_key': 'PRIVATE_KEY', 'api_base': 'PRIVATE_URL'}]
    owned['translation_model_id'] = 'demo-model'
    editor.refresh()
    editor.list.setCurrentRow(editor.list.count() - 1)
    assert editor.detail_title.text() == 'Conference'
    text = editor.details.text()
    for value in ('Local model', '日本語', 'English', 'Conference speakers'):
        assert value in text
    assert 'PRIVATE_' not in text
    assert editor.details.textFormat() == Qt.TextFormat.PlainText


def test_diagnostics_disclosure_preserves_core_status_and_asr_recovery(window):
    window.session.update_stats(4, 3, 100, 80, 0.2)
    assert not window.status_label.isVisible()
    assert '4/3' in window.core_status.text()
    window.diagnostics_button.click()
    assert window.status_label.isVisible()
    assert '100/80' in window.status_label.text()
    window.diagnostics_button.click()
    window.runtime_status.set_asr('unavailable', 'connection_error')
    assert window.asr_issue_button.isVisible()
    window.asr_issue_button.click()
    assert window.navigation.currentRow() == 5


def test_transcript_has_explicit_sans_font_and_bilingual_hierarchy(window):
    window.session.add_message(1, '12:00', 'Original speech', 'en', 20)
    window.session.update_translation(1, '翻译文本', 30)
    from test_runtime_status import wait_until
    wait_until(lambda: 'Original speech' in window.transcript.toPlainText())
    document = window.transcript.document()
    assert document.defaultFont().family() in ('Segoe UI', 'Microsoft YaHei UI')
    cursor = QTextCursor(document)
    cursor.setPosition(0)
    cursor.movePosition(QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor)
    translated = cursor.charFormat()
    source = document.find('Original speech').charFormat()
    assert source.font().family() == 'Microsoft YaHei UI'
    assert translated.font().family() == 'Microsoft YaHei UI'
    assert translated.fontWeight() >= 600
    assert translated.font().pixelSize() > source.font().pixelSize()


@pytest.mark.parametrize('width', [640, 800, 1120])
def test_layout_reflows_without_horizontal_scroll(window, app, width):
    window.resize(width, 640)
    app.processEvents()
    live = window.pages.widget(0)
    assert live.horizontalScrollBar().maximum() == 0
    assert window.page_title.text()
    assert window.brand_label.isVisible()
    assert all(not window.navigation.item(i).icon().isNull() for i in range(6))
    window.navigation.setCurrentRow(1)
    app.processEvents()
    editor = window.scene_editor
    area = editor.findChild(type(live))
    assert area.horizontalScrollBar().maximum() == 0
    if width == 640:
        assert editor.split_layout.direction().name == 'TopToBottom'
    else:
        assert editor.split_layout.direction().name == 'LeftToRight'


def test_dark_theme_has_readable_page_and_immediate_document_colors(window, app):
    window.session.add_message(1, '12:00', 'Original speech', 'en', 20)
    window.session.update_translation(1, 'Translation', 30)
    QTest.qWait(100)
    window.set_theme('dark')
    app.processEvents()
    assert window.pages.widget(0).widget().palette().window().color().lightness() < 100
    assert window.transcript.document().find('Original speech').charFormat().foreground().color().lightness() > 130


def test_wide_commandbar_groups_selectors_and_start(window, app):
    window.resize(1120, 760)
    app.processEvents()
    assert abs(window.scene_picker.mapTo(window, window.scene_picker.rect().center()).y() - window.start_button.mapTo(window, window.start_button.rect().center()).y()) < 10
    assert abs(window.source_combo.mapTo(window, window.source_combo.rect().center()).y() - window.model_combo.mapTo(window, window.model_combo.rect().center()).y()) < 10


def test_settings_fields_follow_labels_not_far_right(window, panel, app):
    from PyQt6.QtWidgets import QLabel
    window.navigation.setCurrentRow(2)
    app.processEvents()
    group = panel._asr_engine.parentWidget()
    label = group.layout().itemAtPosition(0, 0).widget()
    assert isinstance(label, QLabel)
    assert panel._asr_engine.x() < group.width() // 2


def test_narrow_long_transcript_wraps_without_internal_horizontal_scroll(window, app):
    window.resize(640, 640)
    window.session.add_message(1, '12:00', 'A deliberately long source sentence with words ' * 10, 'en', 20)
    window.session.update_translation(1, 'A long translation sentence ' * 10, 30)
    QTest.qWait(100)
    app.processEvents()
    assert window.transcript.horizontalScrollBar().maximum() == 0


def test_scene_summary_distinguishes_microphone_only_from_disabled(window):
    editor = window.scene_editor
    scene = window.library.settings['scenes'][0]
    scene['settings'].update(audio_device='__disabled__', mic_device='Meeting microphone')
    editor.refresh()
    assert 'Meeting microphone' in editor.details.text()
    scene['settings']['mic_device'] = '__default__'
    editor.refresh()
    from i18n import t
    assert t('system_default') in editor.details.text()
    scene['settings']['mic_device'] = None
    editor.refresh()
    assert t('mic_disabled') in editor.details.text()


def test_dark_unchecked_checkbox_has_visible_outline(window, app):
    window.set_theme('dark')
    window.overlay_button.setChecked(False)
    app.processEvents()
    image = window.overlay_button.grab().toImage()
    # 检查原生缩放下指示框左侧像素，而非依赖 QSS 源码。
    ratio = image.devicePixelRatio()
    samples = [image.pixelColor(x, y).lightness() for x in range(round(3 * ratio)) for y in range(image.height())]
    assert max(samples) > 100
    window.overlay_button.setChecked(True)
    app.processEvents()
    checked = window.overlay_button.grab().toImage()
    assert any(checked.pixelColor(x, y).lightness() > 220 for x in range(round(3 * ratio), round(13 * ratio)) for y in range(checked.height()))


def test_narrow_navigation_preserves_complete_models_audio_label(window, app):
    from i18n import set_lang, t
    set_lang('en')
    window.resize(640, 640)
    app.processEvents()
    window._navigate(window.navigation.currentRow())
    item = window.navigation.item(2)
    assert item.text() == t('desktop_models_audio_short')
    assert window.navigation.fontMetrics().horizontalAdvance(item.text()) < window.navigation.viewport().width() - 40
    set_lang('zh')


def test_custom_checkbox_indicator_does_not_override_native_settings_checks(window, app):
    from PyQt6.QtWidgets import QCheckBox
    plain = QCheckBox('Native settings check', window.centralWidget())
    plain.setChecked(True)
    plain.resize(170, 32)
    plain.show()
    window.set_theme('dark')
    app.processEvents()
    image = plain.grab().toImage()
    # 标准设置复选框不能变成没有勾号的实心主题蓝色。
    ratio = image.devicePixelRatio()
    samples = [image.pixelColor(x, y) for x in range(round(3 * ratio), round(12 * ratio)) for y in range(round(7 * ratio), round(23 * ratio))]
    assert len({color.rgb() for color in samples}) > 4
    plain.deleteLater()


def test_status_has_compact_sections_and_bounded_actions(window):
    window.navigation.setCurrentRow(5)
    assert window.status_page.configure_button.width() < 240
    for label in window.status_page.rows.values():
        assert label.textFormat() == Qt.TextFormat.PlainText
    assert window.status_page.check_label.textFormat() == Qt.TextFormat.PlainText
