"""Small native line icons without icon-font dependencies."""
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QPen, QColor
from PyQt6.QtWidgets import QCheckBox, QStyle, QStyleOptionButton


class WorkspaceCheckBox(QCheckBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.isChecked():
            return
        option = QStyleOptionButton()
        self.initStyleOption(option)
        rect = self.style().subElementRect(QStyle.SubElement.SE_CheckBoxIndicator, option, self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor('#ffffff' if self.isEnabled() else '#202c3b'), 1.7))
        painter.drawLine(rect.left() + 3, rect.center().y(), rect.left() + 6, rect.bottom() - 4)
        painter.drawLine(rect.left() + 6, rect.bottom() - 4, rect.right() - 3, rect.top() + 4)
        painter.end()


def navigation_icon(index, color):
    image = QPixmap(40, 40)
    image.setDevicePixelRatio(2)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(color), 1.4))
    if index == 0:
        painter.drawRoundedRect(3, 3, 14, 11, 2, 2)
        painter.drawLine(6, 17, 10, 14)
        painter.drawLine(6, 7, 14, 7)
        painter.drawLine(6, 10, 11, 10)
    elif index == 1:
        painter.drawRoundedRect(3, 4, 14, 13, 2, 2)
        painter.drawLine(3, 8, 17, 8)
        painter.drawLine(8, 8, 8, 17)
    elif index == 2:
        for x, y in ((5, 5), (10, 12), (15, 8)):
            painter.drawLine(x, 3, x, 17)
            painter.drawEllipse(x - 2, y - 2, 4, 4)
    elif index == 3:
        painter.drawRoundedRect(3, 4, 14, 12, 2, 2)
        painter.drawLine(5, 11, 15, 11)
        painter.drawLine(5, 14, 12, 14)
    elif index == 4:
        painter.drawEllipse(4, 4, 12, 12)
        painter.drawEllipse(8, 8, 4, 4)
        for x1, y1, x2, y2 in ((10, 1, 10, 4), (10, 16, 10, 19), (1, 10, 4, 10), (16, 10, 19, 10)):
            painter.drawLine(x1, y1, x2, y2)
    else:
        painter.drawLine(2, 11, 6, 11)
        painter.drawLine(6, 11, 8, 5)
        painter.drawLine(8, 5, 11, 16)
        painter.drawLine(11, 16, 14, 9)
        painter.drawLine(14, 9, 18, 9)
    painter.end()
    return QIcon(image)
