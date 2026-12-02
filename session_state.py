from dataclasses import dataclass, replace
from html import escape

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot


@dataclass(frozen=True)
class SessionMessage:
    msg_id: int
    timestamp: str
    original: str
    source_lang: str
    asr_ms: float
    translation: str = ""
    translate_ms: float = 0.0
    status: str = "pending"


class _OverlayConnection(QObject):
    """One attachment generation; retired receivers reject already queued events."""

    def __init__(self, state):
        super().__init__(state)
        self.state = state
        self.active = True

    @pyqtSlot(int, str, str, str, float)
    def add_message(self, msg_id, timestamp, original, source_lang, asr_ms):
        if self.active:
            self.state.add_message(msg_id, timestamp, original, source_lang, asr_ms)

    @pyqtSlot(int, str)
    def update_streaming(self, msg_id, partial_text):
        if self.active:
            self.state.update_streaming(msg_id, partial_text)

    @pyqtSlot(int, str, float)
    def update_translation(self, msg_id, translated, translate_ms):
        if self.active:
            self.state.update_translation(msg_id, translated, translate_ms)

    @pyqtSlot()
    def clear(self):
        if self.active:
            self.state.clear()

    @pyqtSlot(float, float, object)
    def update_monitor(self, rms, vad_conf, mic_rms):
        if self.active:
            self.state.update_monitor(rms, vad_conf, mic_rms)

    @pyqtSlot(int, int, int, int, float)
    def update_stats(self, asr_count, tl_count, prompt_tokens, completion_tokens, cost):
        if self.active:
            self.state.update_stats(asr_count, tl_count, prompt_tokens, completion_tokens, cost)

    @pyqtSlot(str)
    def update_asr_device(self, device):
        if self.active:
            self.state.update_asr_device(device)


class SessionState(QObject):
    """Thread-affine, bounded session data shared by desktop views."""

    changed = pyqtSignal()
    metrics_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._messages: dict[int, SessionMessage] = {}
        self._overlay = None
        self._receiver = None
        self._connections = []
        self._rms = 0.0
        self._vad_conf = 0.0
        self._mic_rms = None
        self._stats = (0, 0, 0, 0, 0.0)
        self._asr_device = ""

    @property
    def messages(self) -> tuple[SessionMessage, ...]:
        return tuple(self._messages.values())

    @property
    def rms(self) -> float:
        return self._rms

    @property
    def vad_conf(self) -> float:
        return self._vad_conf

    @property
    def mic_rms(self):
        return self._mic_rms

    @property
    def stats(self) -> tuple[int, int, int, int, float]:
        return self._stats

    @property
    def asr_device(self) -> str:
        return self._asr_device

    def attach(self, overlay):
        if overlay is self._overlay:
            return
        if self._receiver is not None:
            self._receiver.active = False
            self._receiver.deleteLater()
        for signal, slot in self._connections:
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass
        self._connections = []
        self._overlay = overlay
        self._receiver = receiver = _OverlayConnection(self)
        for name, slot in (
            ("add_message_signal", receiver.add_message),
            ("update_streaming_signal", receiver.update_streaming),
            ("update_translation_signal", receiver.update_translation),
            ("clear_signal", receiver.clear),
            ("update_monitor_signal", receiver.update_monitor),
            ("update_stats_signal", receiver.update_stats),
            ("update_asr_device_signal", receiver.update_asr_device),
        ):
            signal = getattr(overlay, name)
            signal.connect(slot)
            self._connections.append((signal, slot))

    @pyqtSlot(int, str, str, str, float)
    def add_message(self, msg_id, timestamp, original, source_lang, asr_ms):
        self._messages[msg_id] = SessionMessage(
            msg_id, timestamp, original, source_lang, asr_ms
        )
        if len(self._messages) > 50:
            del self._messages[next(iter(self._messages))]
        self.changed.emit()

    @pyqtSlot(int, str)
    def update_streaming(self, msg_id, partial_text):
        message = self._messages.get(msg_id)
        if message is None or message.status == "completed":
            return
        self._messages[msg_id] = replace(
            message, translation=partial_text, status="streaming"
        )
        self.changed.emit()

    @pyqtSlot(int, str, float)
    def update_translation(self, msg_id, translated, translate_ms):
        message = self._messages.get(msg_id)
        if message is None:
            return
        self._messages[msg_id] = replace(
            message, translation=translated, translate_ms=translate_ms,
            status="completed",
        )
        self.changed.emit()

    @pyqtSlot()
    def clear(self):
        self._messages.clear()
        self.changed.emit()

    @pyqtSlot(float, float, object)
    def update_monitor(self, rms, vad_conf, mic_rms):
        self._rms, self._vad_conf, self._mic_rms = rms, vad_conf, mic_rms
        self.metrics_changed.emit()

    @pyqtSlot(int, int, int, int, float)
    def update_stats(self, asr_count, tl_count, prompt_tokens, completion_tokens, cost):
        self._stats = (asr_count, tl_count, prompt_tokens, completion_tokens, cost)
        self.metrics_changed.emit()

    @pyqtSlot(str)
    def update_asr_device(self, device):
        self._asr_device = device
        self.metrics_changed.emit()

    def text(self, mode: str) -> str:
        if mode not in ("original", "translation", "both"):
            raise ValueError(f"Unsupported text mode: {mode}")
        if mode == "both":
            return "\n\n".join(
                "\n".join(text for text in (m.original, m.translation) if text)
                for m in self.messages
            )
        return "\n".join(
            text for m in self.messages if (text := getattr(m, mode))
        )

    def html(self, mode: str) -> str:
        return escape(self.text(mode)).replace("\n", "<br>")
