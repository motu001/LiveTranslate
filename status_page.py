from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QPushButton
from i18n import t


def check_text(snapshot):
    text = t("status_" + snapshot.check_state)
    if snapshot.checked_at:
        text += f" · {snapshot.checked_at} · {snapshot.latency_ms:.0f} ms"
    if snapshot.model:
        text += " · " + snapshot.model
    return text


class StatusPage(QWidget):
    test_requested = pyqtSignal()
    reconnect_requested = pyqtSignal()
    local_asr_requested = pyqtSignal(bool)

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self._remote = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        self.rows = {}
        for key in ("audio", "asr", "translation", "outputs"):
            box = QFrame()
            box.setObjectName("statusSection")
            content = QVBoxLayout(box)
            content.setContentsMargins(0, 4, 0, 12)
            content.setSpacing(8)
            heading = QLabel(t("status_section_" + key))
            heading.setProperty("role", "section" if key == "asr" else "muted")
            content.addWidget(heading)
            label = QLabel()
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            content.addWidget(label)
            self.rows[key] = label
            if key == "asr":
                self.check_label = QLabel()
                self.check_label.setWordWrap(True)
                self.check_label.setTextFormat(Qt.TextFormat.PlainText)
                self.check_label.setProperty("role", "muted")
                content.addWidget(self.check_label)
                self.local_asr_button = QPushButton(t("local_asr_start"))
                self.local_asr_button.setCheckable(True)
                self.local_asr_button.setProperty("role", "secondary")
                self.local_asr_button.clicked.connect(self.local_asr_requested)
                content.addWidget(self.local_asr_button, 0, Qt.AlignmentFlag.AlignLeft)
                buttons = QHBoxLayout()
                self.configure_button = QPushButton(t("status_configure"))
                self.test_button = QPushButton(t("status_test_connection"))
                self.reconnect_button = QPushButton(t("status_reconnect"))
                for button in (self.configure_button, self.test_button, self.reconnect_button):
                    button.setProperty("role", "secondary")
                    buttons.addWidget(button)
                buttons.addStretch()
                self.test_button.clicked.connect(self.test_requested)
                self.reconnect_button.clicked.connect(self.reconnect_requested)
                content.addLayout(buttons)
            layout.addWidget(box)
        layout.addStretch()
        controller.changed.connect(self.render)
        self.render(controller.snapshot)

    def set_remote(self, remote):
        self._remote = remote
        self.local_asr_button.setVisible(not remote)
        self.test_button.setText(t("status_test_connection" if remote else "status_check_model"))

    def render(self, snapshot):
        self.local_asr_button.setChecked(snapshot.asr_state == "ready")
        self.local_asr_button.setText(t("local_asr_stop" if snapshot.asr_state == "ready" else "local_asr_loading" if snapshot.asr_state == "loading" else "local_asr_start"))
        self.local_asr_button.setEnabled(not snapshot.busy and snapshot.asr_state != "loading")
        for key, state in (("audio", snapshot.audio_state), ("asr", snapshot.asr_state),
                           ("translation", snapshot.translation_state), ("outputs", snapshot.output_state)):
            self.rows[key].setText(t("status_" + state))
        if snapshot.error:
            if snapshot.error == "inference_timeout":
                reason = t("status_inference_timeout")
            else:
                reason = t("status_" + snapshot.check_state) if snapshot.check_state not in ("success", "untested", "checking") else t("status_connection_error") if snapshot.asr_state == "disconnected" else t("status_recovery_hint")
            self.rows["asr"].setText(t("status_" + snapshot.asr_state) + " · " + reason)
        self.check_label.setText(check_text(snapshot))
        self.test_button.setEnabled(not snapshot.busy)
        self.reconnect_button.setEnabled(not snapshot.busy and snapshot.asr_state != "loading")
