from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtWidgets import QComboBox, QWidget


class ComboWheelGuard(QObject):
    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.MouseButtonPress:
            # 可编辑下拉框的点击可能落在内部输入框。
            target = watched
            clicked_combo = None
            while isinstance(target, QWidget):
                if isinstance(target, QComboBox):
                    clicked_combo = target
                    target.setProperty("wheelActivatedByClick", True)
                    break
                target = target.parentWidget()
            if isinstance(watched, QWidget):
                for combo in watched.window().findChildren(QComboBox):
                    if combo is not clicked_combo:
                        combo.setProperty("wheelActivatedByClick", False)
        if isinstance(watched, QComboBox):
            if event.type() == QEvent.Type.FocusIn:
                for combo in watched.window().findChildren(QComboBox):
                    if combo is not watched:
                        combo.setProperty("wheelActivatedByClick", False)
            elif event.type() == QEvent.Type.FocusOut:
                if event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason, Qt.FocusReason.MouseFocusReason):
                    watched.setProperty("wheelActivatedByClick", False)
            elif event.type() == QEvent.Type.Wheel:
                if not watched.property("wheelActivatedByClick"):
                    # 忽略事件，让外层滚动区域继续处理，避免修改选项。
                    event.ignore()
                    return True
        return super().eventFilter(watched, event)


def install_combo_wheel_guard(app):
    guard = getattr(app, "_combo_wheel_guard", None)
    if guard is None:
        guard = ComboWheelGuard(app)
        app.installEventFilter(guard)
        app._combo_wheel_guard = guard
    return guard
