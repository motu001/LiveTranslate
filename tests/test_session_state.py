import importlib.util
import threading
from dataclasses import FrozenInstanceError

import pytest
from PyQt6.QtCore import QEventLoop, QObject, QThread, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import QApplication


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def state(qapp):
    assert importlib.util.find_spec("session_state") is not None, "SessionState module is not implemented"
    from session_state import SessionState

    return SessionState()


class OverlaySignals(QObject):
    add_message_signal = pyqtSignal(int, str, str, str, float)
    update_translation_signal = pyqtSignal(int, str, float)
    update_streaming_signal = pyqtSignal(int, str)
    clear_signal = pyqtSignal()
    update_monitor_signal = pyqtSignal(float, float, object)
    update_stats_signal = pyqtSignal(int, int, int, int, float)
    update_asr_device_signal = pyqtSignal(str)


class Receiver(QObject):
    def __init__(self, state):
        super().__init__()
        self.state = state
        self.snapshots = []
        self.threads = []
        self.metrics_count = 0

    @pyqtSlot()
    def content(self):
        self.snapshots.append(self.state.messages)
        self.threads.append(QThread.currentThread())

    @pyqtSlot()
    def metrics(self):
        self.metrics_count += 1


def test_out_of_order_finals_update_by_id(state):
    state.add_message(1, "10:00", "Hello", "en", 10)
    state.add_message(2, "10:01", "Goodbye", "en", 11)
    state.update_translation(2, "再见", 22)
    state.update_translation(1, "你好", 21)
    assert [(m.msg_id, m.translation, m.translate_ms) for m in state.messages] == [
        (1, "你好", 21), (2, "再见", 22)
    ]


def test_late_translation_after_clear_is_ignored(state):
    state.add_message(1, "10:00", "Hello", "en", 10)
    state.clear()
    state.update_translation(1, "你好", 20)
    state.update_streaming(1, "迟到")
    assert state.text("both") == ""


def test_streaming_replaces_partial_and_final_replaces_streaming(state):
    state.add_message(1, "10:00", "Hello", "en", 10)
    assert state.messages[0].status == "pending"
    state.update_streaming(1, "你")
    state.update_streaming(1, "你好")
    assert len(state.messages) == 1
    assert state.messages[0].translation == "你好"
    assert state.messages[0].status == "streaming"
    state.update_translation(1, "您好", 20)
    state.update_streaming(1, "late partial")
    assert state.messages[0].translation == "您好"
    assert state.messages[0].status == "completed"


def test_message_snapshots_are_immutable_and_do_not_change(state):
    state.add_message(1, "10:00", "Hello", "en", 10)
    snapshot = state.messages
    assert isinstance(snapshot, tuple)
    assert (snapshot[0].timestamp, snapshot[0].source_lang, snapshot[0].asr_ms) == (
        "10:00", "en", 10
    )
    with pytest.raises(FrozenInstanceError):
        snapshot[0].original = "changed"
    state.update_translation(1, "你好", 20)
    assert snapshot[0].translation == ""
    assert state.messages[0].translation == "你好"


def test_fifty_rows_bound_and_evicted_updates_are_ignored(state):
    for msg_id in range(55):
        state.add_message(msg_id, "10:00", f"source {msg_id}", "en", 10)
    assert len(state.messages) == 50
    assert [m.msg_id for m in state.messages] == list(range(5, 55))
    before = state.messages
    state.update_translation(0, "late", 20)
    state.update_streaming(1, "late")
    assert state.messages == before


def test_duplicate_id_replaces_without_adding_a_row(state):
    state.add_message(1, "10:00", "first", "en", 10)
    state.add_message(2, "10:01", "second", "en", 11)
    state.add_message(1, "10:02", "replacement", "ja", 12)
    assert [m.msg_id for m in state.messages] == [1, 2]
    assert state.messages[0].original == "replacement"


def test_export_modes_and_html_escape_without_changing_plain_text(state):
    state.add_message(1, "10:00", "<Hello & world>", "en", 10)
    state.update_translation(1, '你好 "朋友"', 20)
    state.add_message(2, "10:01", "Pending", "en", 11)
    assert state.text("original") == "<Hello & world>\nPending"
    assert state.text("translation") == '你好 "朋友"'
    assert state.text("both") == '<Hello & world>\n你好 "朋友"\n\nPending'
    assert state.html("both") == (
        "&lt;Hello &amp; world&gt;<br>你好 &quot;朋友&quot;<br><br>Pending"
    )
    with pytest.raises(ValueError, match="Unsupported"):
        state.text("invalid")


def test_attach_is_idempotent_and_reattach_disconnects_old(state):
    old, new = OverlaySignals(), OverlaySignals()
    receiver = Receiver(state)
    state.changed.connect(receiver.content)
    state.metrics_changed.connect(receiver.metrics)
    state.attach(old)
    state.attach(old)
    old.add_message_signal.emit(1, "10:00", "old", "en", 10)
    assert len(receiver.snapshots) == 1
    state.attach(new)
    old.add_message_signal.emit(2, "10:00", "ignored", "en", 10)
    old.update_streaming_signal.emit(1, "ignored")
    old.update_translation_signal.emit(1, "ignored", 20)
    old.clear_signal.emit()
    old.update_monitor_signal.emit(9, 9, None)
    old.update_stats_signal.emit(9, 9, 9, 9, 9)
    old.update_asr_device_signal.emit("ignored")
    assert len(receiver.snapshots) == 1
    assert receiver.metrics_count == 0
    new.update_streaming_signal.emit(1, "partial")
    new.update_translation_signal.emit(1, "final", 20)
    assert state.messages[0].translation == "final"
    new.clear_signal.emit()
    assert state.messages == ()


def test_metrics_are_separate_from_content_and_clear_preserves_metrics(state):
    overlay = OverlaySignals()
    state.attach(overlay)
    receiver = Receiver(state)
    state.changed.connect(receiver.content)
    state.metrics_changed.connect(receiver.metrics)
    assert (state.rms, state.vad_conf, state.mic_rms) == (0.0, 0.0, None)
    assert state.stats == (0, 0, 0, 0, 0.0)
    assert state.asr_device == ""
    overlay.update_monitor_signal.emit(0.25, 0.8, 0.1)
    overlay.update_stats_signal.emit(2, 1, 100, 50, 0.012)
    overlay.update_asr_device_signal.emit("cpu")
    assert (state.rms, state.vad_conf, state.mic_rms) == (0.25, 0.8, 0.1)
    assert state.stats == (2, 1, 100, 50, 0.012)
    assert state.asr_device == "cpu"
    assert receiver.metrics_count == 3
    assert receiver.snapshots == []
    state.add_message(1, "10:00", "Hello", "en", 10)
    state.clear()
    assert state.stats == (2, 1, 100, 50, 0.012)
    assert state.asr_device == "cpu"
    assert receiver.metrics_count == 3


@pytest.mark.parametrize(
    "signal_name,args",
    [
        ("clear_signal", ()),
        ("add_message_signal", (99, "old", "stale", "en", 99)),
        ("update_streaming_signal", (1, "stale partial")),
        ("update_translation_signal", (1, "stale final", 99)),
        ("update_monitor_signal", (9.0, 9.0, 9.0)),
        ("update_stats_signal", (9, 9, 9, 9, 9.0)),
        ("update_asr_device_signal", ("stale device",)),
    ],
)
@pytest.mark.parametrize("reattach_old", [False, True])
def test_queued_old_signals_are_ignored_after_reattach(
    state, qapp, signal_name, args, reattach_old
):
    old, new = OverlaySignals(), OverlaySignals()
    state.attach(old)
    worker = threading.Thread(target=lambda: getattr(old, signal_name).emit(*args))
    worker.start()
    worker.join(timeout=2)
    assert not worker.is_alive()
    state.attach(new)
    if reattach_old:
        state.attach(old)
    state.add_message(1, "new", "current", "en", 10)
    state.update_streaming(1, "current partial")
    state.update_monitor(0.1, 0.2, None)
    state.update_stats(1, 2, 3, 4, 0.5)
    state.update_asr_device("current device")
    expected = state.messages
    receiver = Receiver(state)
    state.changed.connect(receiver.content)
    state.metrics_changed.connect(receiver.metrics)
    qapp.processEvents()
    assert state.messages == expected
    assert (state.rms, state.vad_conf, state.mic_rms) == (0.1, 0.2, None)
    assert state.stats == (1, 2, 3, 4, 0.5)
    assert state.asr_device == "current device"
    assert receiver.snapshots == []
    assert receiver.metrics_count == 0


def test_background_signals_deliver_in_order_on_qt_thread(state, qapp):
    overlay = OverlaySignals()
    state.attach(overlay)
    receiver = Receiver(state)
    state.changed.connect(receiver.content)

    def emit():
        overlay.add_message_signal.emit(7, "10:00", "Hello", "en", 10)
        overlay.update_streaming_signal.emit(7, "你")
        overlay.update_streaming_signal.emit(7, "你好")
        overlay.update_translation_signal.emit(7, "您好", 20)

    worker = threading.Thread(target=emit)
    worker.start()
    worker.join(timeout=2)
    assert not worker.is_alive()
    assert state.messages == ()
    loop = QEventLoop()
    QTimer.singleShot(30, loop.quit)
    loop.exec()
    assert [snapshot[0].translation for snapshot in receiver.snapshots] == [
        "", "你", "你好", "您好"
    ]
    assert [snapshot[0].status for snapshot in receiver.snapshots] == [
        "pending", "streaming", "streaming", "completed"
    ]
    assert all(thread == qapp.thread() for thread in receiver.threads)
