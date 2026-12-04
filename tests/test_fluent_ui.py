from test_desktop_window import app, panel, window  # noqa: F401
from PyQt6.QtWidgets import QTextEdit
from PyQt6.QtTest import QTest
import pytest
from test_runtime_status import wait_until


def test_fluent_live_surfaces_and_width_wrapping(window):
    assert window.command_surface.objectName() == 'commandSurface'
    assert window.reading_surface.objectName() == 'readingSurface'
    assert window.transcript.parentWidget() is window.reading_surface
    assert window.transcript.lineWrapMode() == QTextEdit.LineWrapMode.WidgetWidth
    assert window.start_button.minimumHeight() >= 36


def test_fluent_empty_state_replaced_by_transcript(window, app):
    assert window.empty_surface.isVisible()
    assert not window.transcript.isVisible()
    window.session.add_message(1, '12:00', 'Original speech', 'en', 20)
    window.session.update_translation(1, 'Translated text', 30)
    wait_until(lambda: 'Translated text' in window.transcript.toPlainText())
    assert not window.empty_surface.isVisible()
    assert window.transcript.isVisible()
    assert window.transcript.toPlainText().startswith('Translated text')


@pytest.mark.parametrize('theme', ['light', 'dark'])
def test_fluent_theme_preserves_bilingual_hierarchy(window, app, theme):
    window.set_theme(theme)
    window.session.add_message(1, '12:00', 'Original speech', 'en', 20)
    window.session.update_translation(1, 'Translated text', 30)
    wait_until(lambda: 'Translated text' in window.transcript.toPlainText())
    document = window.transcript.document()
    translation = document.find('Translated text').charFormat()
    original = document.find('Original speech').charFormat()
    assert translation.font().pixelSize() > original.font().pixelSize()
    assert original.font().family() == 'Microsoft YaHei UI'
    window.resize(640, 640)
    app.processEvents()
    assert window.command_surface.width() <= window.pages.width()
    assert window.reading_surface.width() <= window.pages.width()

def test_fluent_primary_action_has_visible_blue_fill(window, app):
    from PyQt6.QtGui import QColor
    from workspace_style import colors
    window.set_theme('light')
    app.processEvents()
    image = window.start_button.grab().toImage()
    pixel = image.pixelColor(round(8 * image.devicePixelRatio()), round(8 * image.devicePixelRatio()))
    assert pixel == QColor(colors(False)['accent'])


def test_fluent_overlay_toolbar_keeps_compact_mode_and_actions(app):
    from subtitle_overlay import DragHandle
    from PyQt6.QtWidgets import QPushButton
    from PyQt6.QtTest import QSignalSpy
    handle = DragHandle()
    try:
        assert handle.font().family() == 'Segoe UI'
        assert all(button.height() >= 24 for button in handle.findChildren(QPushButton))
        started = QSignalSpy(handle.start_clicked)
        handle._start_stop_btn.click()
        assert len(started) == 1
        handle.set_mode('compact')
        assert handle.height() >= 28
        handle.set_mode('full')
        assert handle.height() >= 74
    finally:
        handle.deleteLater()
        app.processEvents()
