import pytest
from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtGui import QWheelEvent
from PyQt6.QtWidgets import QApplication, QComboBox, QFontComboBox, QVBoxLayout, QWidget
from PyQt6.QtTest import QTest
from test_desktop_window import app  # noqa: F401


def wheel(widget):
    point = widget.rect().center()
    event = QWheelEvent(QPointF(point), QPointF(widget.mapToGlobal(point)), QPoint(),
                        QPoint(0, -120), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(widget, event)


@pytest.mark.parametrize('font', [False, True])
def test_combo_requires_mouse_click_before_wheel(app, font):
    from combo_wheel import install_combo_wheel_guard
    install_combo_wheel_guard(app)
    window = QWidget()
    layout = QVBoxLayout(window)
    combo = QFontComboBox() if font else QComboBox()
    if not font:
        combo.addItems(['First', 'Second', 'Third'])
    other = QComboBox()
    other.addItems(['One', 'Two'])
    layout.addWidget(combo)
    layout.addWidget(other)
    window.show()
    app.processEvents()
    combo.setCurrentIndex(0)
    combo.setFocus(Qt.FocusReason.TabFocusReason)
    wheel(combo)
    assert combo.currentIndex() == 0
    QTest.mouseClick(combo, Qt.MouseButton.LeftButton, pos=QPoint(combo.width() - 10, combo.height() // 2))
    combo.hidePopup()
    window.activateWindow()
    combo.setFocus(Qt.FocusReason.PopupFocusReason)
    app.processEvents()
    wheel(combo)
    if combo.count() > 1:
        assert combo.currentIndex() == 1
    other.setFocus()
    app.processEvents()
    before = combo.currentIndex()
    wheel(combo)
    assert combo.currentIndex() == before
    window.close()
    window.deleteLater()
    app.processEvents()
