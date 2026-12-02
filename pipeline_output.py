from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot


class PipelineOutput(QObject):
    dispatch = pyqtSignal(int, object)

    def __init__(self, generation, parent=None):
        super().__init__(parent)
        self.generation = generation
        self.dispatch.connect(self._receive)

    def post(self, generation, callback):
        self.dispatch.emit(generation, callback)

    @pyqtSlot(int, object)
    def _receive(self, generation, callback):
        # 发送前检查不足以阻止已经排队的 Qt 事件。
        if generation == self.generation():
            callback()
