from copy import deepcopy
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal, QSignalBlocker
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QListWidgetItem, QPushButton,
    QLabel, QInputDialog, QMessageBox, QFileDialog, QDialog, QTextEdit,
    QCheckBox, QDialogButtonBox, QComboBox, QFormLayout, QScrollArea, QFrame,
    QMenu, QBoxLayout, QSizePolicy,
)
from i18n import t, LANGUAGES
from scenes import MAX_SHARE_BYTES


class SceneEditor(QWidget):
    settings_changed = pyqtSignal(dict)
    scene_requested = pyqtSignal(str)
    delete_active_requested = pyqtSignal(str, str)
    edit_requested = pyqtSignal(str)

    def __init__(self, library, parent=None, asr_devices=None):
        super().__init__(parent)
        self.library = library
        self._asr_devices = asr_devices or (lambda: ["cpu", "cuda"])
        self._busy = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        content = QWidget()
        area.setWidget(content)
        outer.addWidget(area)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        self.split_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.split_layout.setSpacing(24)
        self.list = QListWidget()
        self.list.setWordWrap(True)
        self.list.setMinimumHeight(130)
        self.list.currentRowChanged.connect(self._selection_changed)
        self.split_layout.addWidget(self.list)
        detail = QWidget()
        detail.setMinimumWidth(0)
        detail_layout = QVBoxLayout(detail)
        detail_layout.setContentsMargins(0, 0, 0, 0)
        detail_layout.setSpacing(16)
        self.detail_title = QLabel()
        self.detail_title.setWordWrap(True)
        self.detail_title.setProperty("role", "section")
        self.detail_title.setTextFormat(Qt.TextFormat.PlainText)
        detail_layout.addWidget(self.detail_title)
        self.details = QLabel()
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.TextFormat.PlainText)
        self.details.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        detail_layout.addWidget(self.details)
        hint = QLabel(t("scene_mapping_hint"))
        hint.setWordWrap(True)
        hint.setProperty("role", "muted")
        detail_layout.addWidget(hint)
        row = QHBoxLayout()
        self.buttons = {}
        self.more_button = QPushButton(t("scene_more"))
        self.more_button.setProperty("role", "secondary")
        self.more_menu = QMenu(self.more_button)
        self.more_button.setMenu(self.more_menu)
        self.more_actions = {}
        for key in ("new", "activate", "edit", "template", "duplicate", "rename", "delete", "map", "import", "export"):
            button = QPushButton(t("scene_" + key), self)
            button.clicked.connect(getattr(self, "_" + key))
            self.buttons[key] = button
            if key in ("new", "activate", "edit"):
                button.setProperty("role", "primary" if key == "activate" else "secondary")
                row.addWidget(button)
            else:
                button.hide()
                action = self.more_menu.addAction(button.text())
                action.triggered.connect(button.click)
                self.more_actions[key] = action
        row.addWidget(self.more_button)
        row.addStretch()
        detail_layout.addLayout(row)
        detail_layout.addStretch()
        self.split_layout.addWidget(detail, 1)
        layout.addLayout(self.split_layout, 1)
        self.refresh()

    def selected_id(self):
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def refresh(self):
        selected = self.selected_id()
        blocker = QSignalBlocker(self.list)
        self.list.clear()
        for scene in self.library.settings["scenes"]:
            text = scene["name"]
            if scene["id"] == self.library.settings["active_scene_id"]:
                text += " — " + t("scene_active")
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, scene["id"])
            self.list.addItem(item)
            if scene["id"] == selected:
                self.list.setCurrentItem(item)
        if self.list.currentRow() < 0:
            self.list.setCurrentRow(0)
        del blocker
        self._selection_changed()

    def _selection_changed(self, *_):
        scene = next((s for s in self.library.settings["scenes"] if s["id"] == self.selected_id()), None)
        self.detail_title.setText(scene["name"] if scene else "")
        if not scene:
            self.details.clear()
            return
        settings = scene["settings"]
        ref = scene.get("translation_model_id")
        model = next((m["name"] for m in self.library.settings.get("models", []) if m["id"] == ref),
                     t("desktop_transcription_only") if ref is None else t("scene_unavailable"))
        languages = dict(LANGUAGES)
        source = settings.get("asr_language", "auto")
        source = t("asr_lang_auto") if source == "auto" else languages.get(source, source)
        target = languages.get(settings.get("target_language", "zh"), settings.get("target_language", "zh"))
        audio = settings.get("audio_device")
        audio = t("audio_disabled") if audio == "__disabled__" else audio or t("system_default")
        mic = settings.get("mic_device")
        mic = t("system_default") if mic == "__default__" else mic or t("mic_disabled")
        outputs = []
        if settings.get("overlay_enabled"):
            outputs.append(t("desktop_overlay"))
        if settings.get("subtitle_mode", {}).get("enabled"):
            outputs.append(t("desktop_subtitle"))
        self.details.setText("\n\n".join((
            f"{t('desktop_model')}\n{model}",
            f"{t('scene_languages')}\n{source} → {target}",
            f"{t('status_section_audio')}\n{audio}\n{t('label_mic')} {mic}",
            f"{t('status_section_asr')}\n{settings.get('asr_engine', '')} · {settings.get('asr_device', '')}",
            f"{t('status_section_outputs')}\n{', '.join(outputs) or t('desktop_off')}",
        )))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "split_layout"):
            narrow = self.width() < 550
            self.split_layout.setDirection(QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight)
            self.list.setMaximumWidth(16777215 if narrow else 230)
            self.list.setMaximumHeight(150 if narrow else 16777215)

    def set_busy(self, busy):
        self._busy = busy
        self.setEnabled(not busy)

    def _changed(self):
        self.refresh()
        self.settings_changed.emit(deepcopy(self.library.settings))

    def create_scene(self, name, template=None):
        scene = self.library.create(name, template)
        self._changed()
        return scene

    def _new(self):
        name, ok = QInputDialog.getText(self, t("scene_new"), t("scene_name"))
        if ok:
            self._attempt(lambda: self.create_scene(name))

    def _template(self):
        labels = [t("scene_template_" + k) for k in ("video", "meeting", "obs")]
        choice, ok = QInputDialog.getItem(self, t("scene_template"), t("scene_template"), labels, editable=False)
        if ok:
            name, ok = QInputDialog.getText(self, t("scene_new"), t("scene_name"), text=choice)
            if ok:
                self._attempt(lambda: self.create_scene(name, ("video", "meeting", "obs")[labels.index(choice)]))

    def _duplicate(self):
        self.library.duplicate(self.selected_id())
        self._changed()

    def _rename(self):
        scene = next(s for s in self.library.settings["scenes"] if s["id"] == self.selected_id())
        name, ok = QInputDialog.getText(self, t("scene_rename"), t("scene_name"), text=scene["name"])
        if ok:
            self._attempt(lambda: self.rename_scene(scene["id"], name))

    def rename_scene(self, scene_id, name):
        self.library.rename(scene_id, name)
        self._changed()

    def _edit(self):
        self.edit_requested.emit(self.selected_id())

    def _delete(self):
        scene_id = self.selected_id()
        if len(self.library.settings["scenes"]) == 1:
            QMessageBox.information(self, t("scene_delete"), t("scene_last"))
            return
        if QMessageBox.question(self, t("scene_delete"), t("scene_delete_confirm")) != QMessageBox.StandardButton.Yes:
            return
        if scene_id == self.library.settings["active_scene_id"]:
            remaining = [s for s in self.library.settings["scenes"] if s["id"] != scene_id]
            names = [s["name"] for s in remaining]
            choice, ok = QInputDialog.getItem(self, t("scene_delete"), t("scene_replacement"), names, editable=False)
            if ok:
                self.delete_active_requested.emit(scene_id, remaining[names.index(choice)]["id"])
            return
        self.library.delete(scene_id)
        self._changed()

    def _activate(self):
        self.scene_requested.emit(self.selected_id())

    def _map(self):
        scene = next(s for s in self.library.settings["scenes"] if s["id"] == self.selected_id())
        if scene["id"] == self.library.settings["active_scene_id"]:
            self.edit_requested.emit(scene["id"])
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(t("scene_map"))
        layout = QFormLayout(dialog)
        model = QComboBox()
        model.addItem(t("desktop_transcription_only"), None)
        for entry in self.library.settings.get("models", []):
            model.addItem(entry["name"], entry["id"])
        def select_preserving(widget, value):
            index = widget.findData(value)
            if index < 0:
                widget.addItem(f"{value} — {t('scene_unavailable')}", value)
                index = widget.count() - 1
            widget.setCurrentIndex(index)
        select_preserving(model, scene.get("translation_model_id"))
        audio, mic, device = QComboBox(), QComboBox(), QComboBox()
        audio.addItem(t("audio_disabled"), "__disabled__")
        audio.addItem(t("system_default"), None)
        mic.addItem(t("mic_disabled"), None)
        mic.addItem(t("system_default"), "__default__")
        # 仅在用户打开映射对话框时枚举设备，导入场景时不枚举。
        from audio_capture import list_output_devices, list_input_devices
        for name in list_output_devices():
            audio.addItem(name, name)
        for name in list_input_devices():
            mic.addItem(name, name)
        for value in self._asr_devices():
            device.addItem(value, value)
        for widget, key in ((audio, "audio_device"), (mic, "mic_device"), (device, "asr_device")):
            select_preserving(widget, scene["settings"].get(key))
        layout.addRow(t("desktop_model"), model)
        layout.addRow(t("label_audio"), audio)
        layout.addRow(t("label_mic"), mic)
        layout.addRow(t("label_device"), device)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addRow(buttons)
        if dialog.exec():
            scene["translation_model_id"] = model.currentData()
            scene["settings"].update(audio_device=audio.currentData(), mic_device=mic.currentData(), asr_device=device.currentData())
            self._changed()

    def share_preview(self, scene_id, include_prompt=False):
        return self.library.export_scene(scene_id, include_prompt)

    def _export(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(t("scene_export"))
        dialog.resize(640, 480)
        layout = QVBoxLayout(dialog)
        hint = QLabel(t("scene_privacy"))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        include = QCheckBox(t("scene_include_prompt"))
        layout.addWidget(include)
        preview = QTextEdit()
        preview.setReadOnly(True)
        layout.addWidget(preview)
        consent = QCheckBox(t("scene_consent"))
        layout.addWidget(consent)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(False)
        consent.toggled.connect(buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled)
        def update():
            consent.setChecked(False)
            self._attempt(lambda: preview.setPlainText(self.share_preview(self.selected_id(), include.isChecked())))
        include.toggled.connect(update)
        update()
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() and consent.isChecked():
            path, _ = QFileDialog.getSaveFileName(self, t("scene_export"), "scene.json", "JSON (*.json)")
            if path:
                self._attempt(lambda: Path(path).write_text(preview.toPlainText(), encoding="utf-8"))

    def import_text(self, text):
        scene = self.library.import_scene(text)
        self._changed()
        return scene

    def _import(self):
        path, _ = QFileDialog.getOpenFileName(self, t("scene_import"), "", "JSON (*.json)")
        if path:
            def read():
                with open(path, "rb") as stream:
                    data = stream.read(MAX_SHARE_BYTES + 1)
                if len(data) > MAX_SHARE_BYTES:
                    raise ValueError(t("scene_too_large"))
                self.import_text(data.decode("utf-8"))
                QMessageBox.information(self, t("scene_import"), t("scene_mapping_hint"))
            self._attempt(read)

    def _attempt(self, action):
        try:
            return action()
        except (ValueError, OSError, UnicodeError) as exc:
            QMessageBox.warning(self, t("scene_error"), str(exc))
