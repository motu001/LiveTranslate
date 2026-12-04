from copy import deepcopy
from html import escape
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QTimer, QSignalBlocker, pyqtSignal
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QListWidget,
    QStackedWidget, QTabWidget, QLabel, QPushButton, QComboBox,
    QTextBrowser, QFileDialog, QMessageBox, QSystemTrayIcon, QScrollArea, QFrame, QSizePolicy, QBoxLayout,
)
from i18n import t, LANGUAGES
from scenes import SceneLibrary
from scene_editor import SceneEditor
from runtime_status import RuntimeStatus
from status_page import StatusPage
from workspace_style import workspace_font, stylesheet, colors, transcript_css
from workspace_icons import navigation_icon, WorkspaceCheckBox


class DesktopWindow(QMainWindow):
    start_requested = pyqtSignal()
    local_asr_requested = pyqtSignal(bool)
    pause_requested = pyqtSignal()
    scene_requested = pyqtSignal(str)
    delete_active_scene_requested = pyqtSignal(str, str)
    overlay_requested = pyqtSignal(bool)
    subtitle_requested = pyqtSignal(bool)
    quit_requested = pyqtSignal()
    clear_requested = pyqtSignal()
    model_switch_requested = pyqtSignal(int)
    source_language_changed = pyqtSignal(str)
    target_language_changed = pyqtSignal(str)
    settings_changed = pyqtSignal(dict)
    log_requested = pyqtSignal()

    def __init__(self, panel, session, settings, parent=None):
        super().__init__(parent)
        self.panel, self.session = panel, session
        self.library = SceneLibrary(settings)
        self.settings = deepcopy(self.library.settings)
        self._running = False
        self._has_started = False
        self._busy = False
        self._tray_available = None
        self._tray_hint_shown = False
        self._edit_after_switch = None
        self._missing_model_refs = {}
        self.setWindowTitle(t("desktop_title"))
        self.setObjectName("workspace")
        self.setFont(workspace_font())
        screen = self.screen().availableGeometry()
        self.setMinimumSize(min(640, screen.width()), min(420, max(200, screen.height() - 60)))
        self.resize(min(1120, screen.width()), min(760, max(200, screen.height() - 60)))
        central = QWidget()
        central.setObjectName("workspaceRoot")
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.rail = QWidget()
        self.rail.setObjectName('navigationRail')
        self.rail.setFixedWidth(204)
        rail_layout = QVBoxLayout(self.rail)
        rail_layout.setContentsMargins(12, 24, 12, 20)
        branding = QHBoxLayout()
        mark = QLabel('LT')
        mark.setObjectName('brandMark')
        mark.setFixedSize(36, 36)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        branding.addWidget(mark)
        self.brand_label = QLabel('LiveTranslate')
        self.brand_label.setObjectName('brandName')
        branding.addWidget(self.brand_label)
        branding.addStretch()
        rail_layout.addLayout(branding)
        rail_layout.addSpacing(28)
        self.navigation = QListWidget()
        self.navigation.setObjectName('navigation')
        self.navigation.setIconSize(QSize(20, 20))
        self.navigation.setSpacing(2)
        self.navigation.setAccessibleName(t('desktop_navigation'))
        self.navigation.addItems([t("desktop_" + key) for key in
                                  ("live", "scenes", "models_audio", "subtitles_style", "settings", "runtime_status")])
        self.navigation.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.navigation.setWordWrap(True)
        rail_layout.addWidget(self.navigation, 1)
        rail_note = QLabel(t('desktop_workspace'))
        rail_note.setProperty("role", "caption")
        rail_layout.addWidget(rail_note)
        layout.addWidget(self.rail)
        workspace = QWidget()
        workspace_layout = QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(24, 24, 24, 20)
        workspace_layout.setSpacing(8)
        self.page_title = QLabel()
        self.page_title.setProperty("role", "title")
        self.page_subtitle = QLabel()
        self.page_subtitle.setProperty("role", "muted")
        self.page_subtitle.setWordWrap(True)
        workspace_layout.addWidget(self.page_title)
        workspace_layout.addWidget(self.page_subtitle)
        self.start_feedback = QLabel()
        self.start_feedback.setWordWrap(True)
        self.start_feedback.setTextFormat(Qt.TextFormat.PlainText)
        self.start_feedback.setProperty("role", "muted")
        self.start_feedback.hide()
        workspace_layout.addWidget(self.start_feedback)
        workspace_layout.addSpacing(12)
        self.pages = QStackedWidget()
        workspace_layout.addWidget(self.pages, 1)
        layout.addWidget(workspace, 1)
        self.pages.addWidget(self._scroll_page(self._live_page()))
        self.scene_editor = SceneEditor(self.library, asr_devices=lambda: [
            panel._asr_device.itemText(index).split(" (")[0]
            for index in range(panel._asr_device.count())])
        self.pages.addWidget(self.scene_editor)
        config_pages = panel.configuration_pages()
        for indexes in ((0, 1), (2, 3), (5, 4, 6)):
            tabs = QTabWidget()
            for index in indexes:
                title, page = config_pages[index]
                tabs.addTab(page, title)
            if indexes == (5, 4, 6):
                tabs.addTab(self._appearance_page(), t("desktop_appearance"))
                tabs.currentChanged.connect(lambda index: panel._refresh_cache() if index == 0 else None)
            self.pages.addWidget(tabs)
        self.runtime_status = RuntimeStatus(self)
        self.status_page = StatusPage(self.runtime_status)
        self.pages.addWidget(self._scroll_page(self.status_page))
        self.status_page.configure_button.clicked.connect(self.configure_asr)
        self.runtime_status.changed.connect(self._asr_issue_changed)
        panel._asr_engine.currentIndexChanged.connect(lambda *_: self.status_page.set_remote(panel._asr_engine.currentIndex() == 3))
        self.status_page.set_remote(panel._asr_engine.currentIndex() == 3)
        self.navigation.currentRowChanged.connect(self._navigate)
        self.navigation.setCurrentRow(0)
        self.scene_editor.scene_requested.connect(self._request_scene)
        self.scene_editor.edit_requested.connect(self._edit_scene)
        self.scene_editor.delete_active_requested.connect(self.delete_active_scene_requested)
        self.scene_editor.settings_changed.connect(self._library_changed)
        panel.settings_changed.connect(self._panel_changed)
        panel.models_list_changed.connect(self._models_changed)
        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(50)
        self._render_timer.timeout.connect(self._render)
        session.changed.connect(self._schedule_render)
        session.metrics_changed.connect(self._update_status)
        hints = QApplication.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(lambda *_: self._apply_theme())
        self._geometry_timer = QTimer(self)
        self._geometry_timer.setSingleShot(True)
        self._geometry_timer.setInterval(500)
        self._geometry_timer.timeout.connect(self._save_geometry)
        self.refresh_settings(self.settings)
        self._restore_geometry()
        self.set_running(False)
        self._render()

    @staticmethod
    def _scroll_page(content):
        area = QScrollArea()
        area.setWidget(content)
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setMinimumSize(0, 0)
        return area

    def _live_page(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(QLabel(t("desktop_scene")))
        self.scene_picker = QComboBox()
        self.scene_picker.setMinimumContentsLength(12)
        self.scene_picker.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.scene_picker.currentIndexChanged.connect(lambda *_: self._request_scene(self.scene_picker.currentData()))
        row.addWidget(self.scene_picker)
        row.addStretch()
        layout.addLayout(row)
        row = QHBoxLayout()
        self.start_button = QPushButton(t("desktop_start"))
        self.start_button.setProperty("role", "primary")
        self.start_button.setMinimumHeight(36)
        self.start_button.setMinimumWidth(112)
        self.start_button.clicked.connect(self._toggle_running)
        row.addWidget(self.start_button)
        self.local_asr_button = QPushButton(t("local_asr_start"))
        self.local_asr_button.setCheckable(True)
        self.local_asr_button.setProperty("role", "secondary")
        self.local_asr_button.clicked.connect(self.local_asr_requested)
        row.addWidget(self.local_asr_button)
        self.asr_issue_button = QPushButton(t("status_asr_issue"))
        self.asr_issue_button.clicked.connect(self.show_runtime_status)
        row.addWidget(self.asr_issue_button)
        self.run_state = QLabel()
        self.run_state.setProperty("role", "muted")
        self.run_state.setObjectName("runState")
        row.addWidget(self.run_state)
        row.addStretch()
        layout.addLayout(row)
        row = QHBoxLayout()
        self.overlay_button = WorkspaceCheckBox(t("desktop_overlay"))
        self.overlay_button.toggled.connect(self.overlay_requested)
        row.addWidget(self.overlay_button)
        self.subtitle_button = WorkspaceCheckBox(t("desktop_subtitle"))
        self.subtitle_button.toggled.connect(self.subtitle_requested)
        row.addWidget(self.subtitle_button)
        row.addStretch()
        layout.addLayout(row)
        row = QHBoxLayout()
        self.source_combo = QComboBox()
        self.target_combo = QComboBox()
        for code, native in LANGUAGES:
            self.source_combo.addItem(t("asr_lang_auto") if code == "auto" else native, code)
            if code != "auto":
                self.target_combo.addItem(native, code)
        self.source_combo.currentIndexChanged.connect(self._source_changed)
        self.target_combo.currentIndexChanged.connect(self._target_changed)
        row.addWidget(QLabel(t("desktop_source")))
        row.addWidget(self.source_combo)
        row.addWidget(QLabel("→"))
        row.addWidget(QLabel(t("desktop_target")))
        row.addWidget(self.target_combo)
        row.addStretch()
        layout.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel(t("desktop_model")))
        self.model_combo = QComboBox()
        self.model_combo.setMinimumContentsLength(8)
        self.model_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.model_combo.currentIndexChanged.connect(self._model_changed)
        row.addWidget(self.model_combo)
        row.addStretch()
        layout.addLayout(row)
        command_rows = [layout.takeAt(0).layout() for _ in range(5)]
        command = QVBoxLayout()
        command.setSpacing(8)
        self.command_scene = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self.command_selectors = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        for group, indexes in ((self.command_scene, (0, 1)), (self.command_selectors, (3, 4))):
            group.setSpacing(12)
            for index in indexes:
                group.addLayout(command_rows[index])
            command.addLayout(group)
        command.addLayout(command_rows[2])
        self.command_surface = QFrame()
        self.command_surface.setObjectName("commandSurface")
        surface_layout = QVBoxLayout(self.command_surface)
        surface_layout.setContentsMargins(8, 16, 8, 16)
        surface_layout.addLayout(command)
        layout.addWidget(self.command_surface)
        self.model_hint = QLabel(t("desktop_no_model"))
        self.model_hint.setWordWrap(True)
        layout.addWidget(self.model_hint)
        self.reading_surface = QFrame()
        self.reading_surface.setObjectName("readingSurface")
        reading_layout = QVBoxLayout(self.reading_surface)
        reading_layout.setContentsMargins(0, 0, 0, 0)
        reading_layout.setSpacing(0)
        reading_heading = QLabel(t("desktop_transcript"))
        reading_heading.setObjectName("readingHeading")
        reading_heading.setProperty("role", "section")
        reading_layout.addWidget(reading_heading)
        self.empty_surface = QWidget()
        self.empty_surface.setObjectName("emptySurface")
        empty_layout = QVBoxLayout(self.empty_surface)
        empty_layout.setContentsMargins(28, 28, 28, 28)
        empty_layout.addStretch()
        self.empty_mark = QLabel()
        self.empty_mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_mark)
        self.empty_state = QLabel(t("desktop_empty"))
        self.empty_state.setWordWrap(True)
        self.empty_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_state.setProperty("role", "muted")
        empty_layout.addWidget(self.empty_state)
        empty_layout.addSpacing(8)
        self.configure_button = QPushButton(t("desktop_configure"))
        self.configure_button.setProperty("role", "secondary")
        self.configure_button.setMaximumWidth(260)
        self.configure_button.clicked.connect(lambda: self.navigation.setCurrentRow(2))
        empty_layout.addWidget(self.configure_button, 0, Qt.AlignmentFlag.AlignHCenter)
        empty_layout.addStretch()
        reading_layout.addWidget(self.empty_surface, 1)
        self.transcript = QTextBrowser()
        self.transcript.setMinimumHeight(180)
        self.transcript.document().setDefaultFont(workspace_font())
        self.transcript.setLineWrapMode(QTextBrowser.LineWrapMode.WidgetWidth)
        self.transcript.setOpenExternalLinks(False)
        self.transcript.setOpenLinks(False)
        self.transcript.setAccessibleName(t("desktop_transcript"))
        reading_layout.addWidget(self.transcript, 1)
        layout.addWidget(self.reading_surface, 1)
        row = QHBoxLayout()
        self.text_mode = QComboBox()
        for key in ("both", "original", "translation"):
            self.text_mode.addItem(t("desktop_" + key), key)
        self.text_mode.currentIndexChanged.connect(self._schedule_render)
        row.addWidget(self.text_mode)
        row.addStretch()
        self.auto_scroll = WorkspaceCheckBox(t("desktop_auto_scroll"))
        self.auto_scroll.setChecked(True)
        row.addWidget(self.auto_scroll)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.copy_button = QPushButton(t("desktop_copy"))
        self.copy_button.clicked.connect(self.copy_text)
        row.addWidget(self.copy_button)
        self.export_button = QPushButton(t("desktop_export"))
        self.export_button.clicked.connect(self._export_text)
        row.addWidget(self.export_button)
        self.clear_button = QPushButton(t("desktop_clear"))
        self.clear_button.clicked.connect(self.clear_requested)
        row.addWidget(self.clear_button)
        row.addStretch()
        layout.addLayout(row)
        scope = QLabel(t("desktop_visible_scope"))
        scope.setWordWrap(True)
        scope.setProperty("role", "caption")
        layout.addWidget(scope)
        footer = QHBoxLayout()
        self.core_status = QLabel()
        self.core_status.setProperty("role", "caption")
        self.core_status.setWordWrap(True)
        footer.addWidget(self.core_status, 1)
        self.diagnostics_button = QPushButton(t("desktop_diagnostics"))
        self.diagnostics_button.setCheckable(True)
        footer.addWidget(self.diagnostics_button)
        layout.addLayout(footer)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setProperty("role", "caption")
        self.status_label.hide()
        self.diagnostics_button.toggled.connect(self.status_label.setVisible)
        layout.addWidget(self.status_label)
        for combo in (self.scene_picker, self.model_combo, self.source_combo, self.target_combo):
            combo.setMinimumWidth(0)
            combo.setMaximumWidth(260 if combo in (self.scene_picker, self.model_combo) else 120)
            combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            combo.setAccessibleName(t("desktop_scene" if combo is self.scene_picker else "desktop_model" if combo is self.model_combo else "desktop_source" if combo is self.source_combo else "desktop_target"))
        return widget

    def _appearance_page(self):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.addWidget(QLabel(t("desktop_theme")))
        self.theme_combo = QComboBox()
        for key in ("system", "light", "dark"):
            self.theme_combo.addItem(t("desktop_theme_" + key), key)
        self.theme_combo.currentIndexChanged.connect(lambda *_: self.set_theme(self.theme_combo.currentData()))
        layout.addWidget(self.theme_combo)
        for key, signal in (("show_log", self.log_requested), ("quit", self.quit_requested)):
            button = QPushButton(t("desktop_" + key))
            button.clicked.connect(signal)
            layout.addWidget(button)
        button = QPushButton(t("desktop_open_transcripts"))
        button.clicked.connect(self.panel._open_transcripts_folder)
        layout.addWidget(button)
        layout.addStretch()
        return widget

    def show_runtime_status(self):
        self.navigation.setCurrentRow(5)

    def configure_asr(self):
        self.navigation.setCurrentRow(2)
        self.pages.widget(2).setCurrentIndex(0)
        target = self.panel._remote_url_edit if self.panel._asr_engine.currentIndex() == 3 else self.panel._asr_engine
        target.setFocus()
        if hasattr(target, "selectAll"):
            target.selectAll()

    def _asr_issue_changed(self, snapshot):
        remote = self.settings.get("asr_engine") == "remote-whisper"
        self.local_asr_button.setVisible(not remote)
        self.local_asr_button.setChecked(snapshot.asr_state == "ready")
        self.local_asr_button.setText(t("local_asr_stop" if snapshot.asr_state == "ready" else "local_asr_loading" if snapshot.asr_state == "loading" else "local_asr_start"))
        self.local_asr_button.setEnabled(not self._busy and not snapshot.busy and snapshot.asr_state != "loading")
        self.asr_issue_button.setVisible(snapshot.asr_state != "ready")
        self._update_run_state()

    def _update_run_state(self):
        if not hasattr(self, "run_state"):
            return
        if self._running:
            key = "run_active"
        elif self._busy or self.runtime_status.snapshot.asr_state == "loading":
            key = "run_connecting"
        else:
            key = "run_paused" if self._has_started else "run_not_started"
        self.run_state.setText(t(key))
        return t(key)

    def show_start_feedback(self, key):
        self.start_feedback.setText(t(key))
        self.start_feedback.show()
        self.statusBar().showMessage(t(key), 8000)

    def _toggle_running(self):
        self.show_start_feedback("start_pausing" if self._running else "start_requested")
        (self.pause_requested if self._running else self.start_requested).emit()

    def set_running(self, running):
        self._running = bool(running)
        if self._running:
            self._has_started = True
        self.start_button.setText(t("desktop_pause" if running else "desktop_start"))
        self._update_status()

    def set_busy(self, busy):
        self._busy = bool(busy)
        self._asr_issue_changed(self.runtime_status.snapshot)
        for widget in (self.start_button, self.scene_picker, self.source_combo, self.target_combo,
                       self.model_combo, self.overlay_button, self.subtitle_button):
            widget.setEnabled(not busy)
        self.scene_editor.set_busy(busy)
        for index in (2, 3):
            self.pages.widget(index).setEnabled(not busy)
        self._update_status()

    def set_output_visibility(self, overlay, subtitle):
        blockers = [QSignalBlocker(self.overlay_button), QSignalBlocker(self.subtitle_button)]
        self.overlay_button.setChecked(overlay)
        self.subtitle_button.setChecked(subtitle)
        self.settings["overlay_enabled"] = bool(overlay)
        self.settings.setdefault("subtitle_mode", {})["enabled"] = bool(subtitle)
        del blockers
        self._update_status()

    def _request_scene(self, scene_id):
        if not scene_id or self._busy or scene_id == self.library.settings["active_scene_id"]:
            return
        self.panel.flush_pending_settings()
        self.scene_requested.emit(scene_id)
        # 请求不代表已经激活；协调器通过 refresh_settings 确认切换成功。
        blocker = QSignalBlocker(self.scene_picker)
        self.scene_picker.setCurrentIndex(self.scene_picker.findData(self.library.settings["active_scene_id"]))
        del blocker

    def _edit_scene(self, scene_id):
        if scene_id == self.library.settings["active_scene_id"]:
            self.navigation.setCurrentRow(2)
        elif QMessageBox.question(self, t("scene_edit"), t("scene_edit_switch")) == QMessageBox.StandardButton.Yes:
            self._edit_after_switch = scene_id
            self._request_scene(scene_id)

    def _panel_changed(self, settings):
        if self._busy:
            return
        panel_settings = {key: value for key, value in settings.items()
                          if key not in ("desktop_theme", "desktop_geometry")}
        self.library.capture({**self.settings, **panel_settings})
        self._restore_missing_refs()
        self.settings = deepcopy(self.library.settings)
        self._refresh_pickers()
        self.settings_changed.emit(deepcopy(self.settings))

    def _library_changed(self, settings):
        for scene in settings["scenes"]:
            if scene.get("translation_model_id") != self._missing_model_refs.get(scene["id"]):
                self._missing_model_refs.pop(scene["id"], None)
        self.settings = deepcopy(settings)
        self._refresh_pickers()
        self.settings_changed.emit(deepcopy(self.settings))

    def _models_changed(self, models, index):
        if self._busy:
            return
        available = {model["id"] for model in models}
        for scene in self.library.settings["scenes"]:
            ref = scene.get("translation_model_id")
            if ref is not None and ref not in available:
                self._missing_model_refs[scene["id"]] = ref
        self.settings["models"] = deepcopy(models)
        self.settings["active_model"] = None if index < 0 else index
        self.library.capture(self.settings)
        self._restore_missing_refs()
        self.settings = deepcopy(self.library.settings)
        self._refresh_pickers()
        self.settings_changed.emit(deepcopy(self.settings))

    def _refresh_pickers(self):
        blockers = [QSignalBlocker(self.scene_picker), QSignalBlocker(self.model_combo)]
        self.scene_picker.clear()
        for scene in self.library.settings["scenes"]:
            self.scene_picker.addItem(scene["name"], scene["id"])
        self.scene_picker.setCurrentIndex(self.scene_picker.findData(self.library.settings["active_scene_id"]))
        self.model_combo.clear()
        self.model_combo.addItem(t("desktop_transcription_only"), None)
        for index, model in enumerate(self.settings.get("models", [])):
            self.model_combo.addItem(model["name"], index)
        active = self.settings.get("active_model")
        self.model_combo.setCurrentIndex(max(0, self.model_combo.findData(active)))
        scene = next(s for s in self.library.settings["scenes"]
                     if s["id"] == self.library.settings["active_scene_id"])
        ref = scene.get("translation_model_id")
        missing = ref is not None and ref not in {model["id"] for model in self.settings.get("models", [])}
        self.model_hint.setText(t("desktop_missing_model" if missing else "desktop_no_model"))
        self.model_hint.setVisible(active is None or missing)
        del blockers
        self.scene_editor.refresh()

    def refresh_settings(self, settings):
        self.settings = deepcopy(settings)
        available = {model["id"] for model in settings.get("models", [])}
        self._missing_model_refs = {
            scene["id"]: scene["translation_model_id"] for scene in settings["scenes"]
            if scene.get("translation_model_id") is not None
            and scene["translation_model_id"] not in available
        }
        self.library.settings = SceneLibrary(settings).settings
        self.scene_editor.library = self.library
        blockers = [QSignalBlocker(self.source_combo), QSignalBlocker(self.target_combo), QSignalBlocker(self.theme_combo)]
        self.source_combo.setCurrentIndex(self.source_combo.findData(settings.get("asr_language", "auto")))
        self.target_combo.setCurrentIndex(self.target_combo.findData(settings.get("target_language", "zh")))
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(settings.get("desktop_theme", "system"))))
        del blockers
        self.set_output_visibility(settings.get("overlay_enabled", False), settings.get("subtitle_mode", {}).get("enabled", False))
        self._refresh_pickers()
        self._apply_theme()
        if self._edit_after_switch == self.library.settings["active_scene_id"]:
            self.navigation.setCurrentRow(2)
            self._edit_after_switch = None

    def _source_changed(self):
        code = self.source_combo.currentData()
        if code:
            self.settings["asr_language"] = code
            blocker = QSignalBlocker(self.panel._asr_lang)
            self.panel._asr_lang.setCurrentIndex(self.panel._asr_lang.findData(code))
            del blocker
            self.panel._current_settings["asr_language"] = code
            self._capture_edit()
            self.source_language_changed.emit(code)

    def _target_changed(self):
        code = self.target_combo.currentData()
        if code:
            self.settings["target_language"] = code
            self.panel._current_settings["target_language"] = code
            self._capture_edit()
            self.target_language_changed.emit(code)

    def _model_changed(self):
        index = self.model_combo.currentData()
        self._missing_model_refs.pop(self.library.settings["active_scene_id"], None)
        self.settings["active_model"] = index
        self.panel._current_settings["active_model"] = index
        self.panel._refresh_model_list()
        self._capture_edit()
        self.model_hint.setVisible(index is None)
        self.model_switch_requested.emit(-1 if index is None else index)

    def _restore_missing_refs(self):
        for scene in self.library.settings["scenes"]:
            if scene["id"] in self._missing_model_refs:
                scene["translation_model_id"] = self._missing_model_refs[scene["id"]]

    def _capture_edit(self):
        self.library.capture(self.settings)
        self._restore_missing_refs()
        self.settings = deepcopy(self.library.settings)
        self.settings_changed.emit(deepcopy(self.settings))

    def _schedule_render(self):
        if not self._render_timer.isActive():
            self._render_timer.start()

    def _render(self):
        self._asr_issue_changed(self.runtime_status.snapshot)
        scrollbar = self.transcript.verticalScrollBar()
        old_scroll = scrollbar.value()
        cursor = self.transcript.textCursor()
        position, anchor = cursor.position(), cursor.anchor()
        paragraphs = []
        for message in self.session.messages:
            translation = escape(message.translation).replace("\n", "<br>")
            original = escape(message.original).replace("\n", "<br>")
            status = t("desktop_message_" + message.status)
            mode = self.text_mode.currentData()
            body = ''
            if mode in ('both', 'translation'):
                body += f'<p class=translation>{translation}</p>'
            if mode in ('both', 'original'):
                body += f'<p class=original>{original}</p>'
            paragraphs.append(body + f'<p class=metadata>{escape(message.timestamp)} · {escape(message.source_lang)} · '
                              f'{message.asr_ms:.0f} ms / {message.translate_ms:.0f} ms · {escape(status)}</p>')
        self.transcript.setHtml('<html><head><style>' + transcript_css(self._theme_dark)
                                + '</style></head><body>' + "".join(paragraphs) + '</body></html>')
        if self.auto_scroll.isChecked():
            scrollbar.setValue(scrollbar.maximum())
        else:
            limit = max(0, self.transcript.document().characterCount() - 1)
            cursor.setPosition(min(anchor, limit))
            cursor.setPosition(min(position, limit), QTextCursor.MoveMode.KeepAnchor)
            self.transcript.setTextCursor(cursor)
            scrollbar.setValue(old_scroll)
        empty = not self.session.messages
        self.empty_surface.setVisible(empty)
        self.transcript.setVisible(not empty)
        self.empty_state.setVisible(empty)
        self.configure_button.setVisible(empty)
        self.copy_button.setEnabled(not empty)
        self.export_button.setEnabled(not empty)
        self.clear_button.setEnabled(not empty)
        self._update_status()

    def _update_status(self):
        if not hasattr(self, "status_label"):
            return
        state = t("desktop_loading" if self._busy else "desktop_running" if self._running else "desktop_ready")
        audio = self.settings.get("audio_device")
        if not self._running:
            audio_text = t("desktop_paused")
        elif audio == "__disabled__" and not self.settings.get("mic_device"):
            audio_text = t("audio_disabled")
        elif self.session.rms <= 0.001 and (self.session.mic_rms or 0) <= 0.001:
            audio_text = t("desktop_waiting_audio")
        else:
            audio_text = t("desktop_audio_active")
        if hasattr(self, "runtime_status"):
            audio_state = "paused" if not self._running else "disabled" if audio == "__disabled__" and not self.settings.get("mic_device") else "waiting_audio" if self.session.rms <= 0.001 and (self.session.mic_rms or 0) <= 0.001 else "audio_active"
            messages = self.session.messages
            translation_state = "untested" if not messages else "request_failed" if messages[-1].translation.startswith("[Translation failed]") else "completed" if messages[-1].status == "completed" and messages[-1].translation else "requesting" if messages[-1].status in ("streaming", "pending") else "untested"
            outputs = "both_outputs" if self.overlay_button.isChecked() and self.subtitle_button.isChecked() else "overlay_output" if self.overlay_button.isChecked() else "subtitle_output" if self.subtitle_button.isChecked() else "off"
            self.runtime_status.update(audio_state=audio_state, translation_state=translation_state, output_state=outputs)
        asr, translated, input_tokens, output_tokens, cost = self.session.stats
        state = self._update_run_state()
        self.core_status.setText(f"{audio_text} · ASR/TL: {asr}/{translated}")
        self.status_label.setText(
            f"{state} · {audio_text} · ASR: {self.session.asr_device or self.settings.get('asr_device', '')} · "
            f"ASR/TL: {asr}/{translated} · {t('desktop_tokens')}: {input_tokens}/{output_tokens} · "
            f"{t('desktop_cost')}: {cost:.4f} · {t('desktop_overlay')}: "
            f"{t('desktop_on' if self.overlay_button.isChecked() else 'desktop_off')} · "
            f"OBS: {t('desktop_on' if self.subtitle_button.isChecked() else 'desktop_off')}"
        )

    def copy_text(self):
        text = self.session.text(self.text_mode.currentData())
        QApplication.clipboard().setText(text)
        return text

    def export_text(self, path, mode="both"):
        Path(path).write_text(self.session.text(mode), encoding="utf-8")

    def _export_text(self):
        path, _ = QFileDialog.getSaveFileName(self, t("desktop_export"), "visible-transcript.txt", "Text (*.txt)")
        if path:
            try:
                self.export_text(path, self.text_mode.currentData())
            except OSError as exc:
                QMessageBox.warning(self, t("desktop_export"), str(exc))

    def set_theme(self, theme):
        if theme not in ("system", "light", "dark"):
            raise ValueError("Unsupported desktop theme")
        self.settings["desktop_theme"] = theme
        blocker = QSignalBlocker(self.theme_combo)
        self.theme_combo.setCurrentIndex(self.theme_combo.findData(theme))
        del blocker
        self._apply_theme()
        self._capture_edit()

    def _apply_theme(self):
        theme = self.settings.get("desktop_theme", "system")
        hints = QApplication.styleHints()
        dark = theme == "dark" or (theme == "system" and hasattr(hints, "colorScheme")
                                    and hints.colorScheme() == Qt.ColorScheme.Dark)
        self._theme_dark = dark
        self.setStyleSheet(stylesheet(dark))
        self.transcript.document().setDefaultStyleSheet(transcript_css(dark))
        for index in range(self.navigation.count()):
            self.navigation.item(index).setIcon(navigation_icon(index, colors(dark)['muted']))
        self.empty_mark.setPixmap(navigation_icon(0, colors(dark)['accent']).pixmap(48, 48))
        if hasattr(self, "_render_timer"):
            self._render()

    def _navigate(self, index):
        self.navigation.item(2).setText(t('desktop_models_audio_short' if self.width() < 800 else 'desktop_models_audio'))
        self.pages.setCurrentIndex(index)
        keys = ("live", "scenes", "models_audio", "subtitles_style", "settings", "runtime_status")
        self.page_title.setText(t("desktop_" + keys[index]))
        self.page_subtitle.setText(t("desktop_intro_" + keys[index]))

    def set_tray_available(self, available):
        self._tray_available = bool(available)

    def closeEvent(self, event):
        self.runtime_status.invalidate()
        available = self._tray_available if self._tray_available is not None else QSystemTrayIcon.isSystemTrayAvailable()
        event.ignore()
        if available:
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.statusBar().showMessage(t("desktop_tray_hint"))
                # 集成层可通过实际托盘图标显示此提示。
                self.tray_hint_requested.emit(t("desktop_tray_hint"))
        elif QMessageBox.question(self, t("desktop_quit"), t("desktop_no_tray"),
                                  QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                                  QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes:
            self.quit_requested.emit()

    tray_hint_requested = pyqtSignal(str)

    def _restore_geometry(self):
        geometry = self.settings.get("desktop_geometry")
        if isinstance(geometry, dict):
            screen = self.screen().availableGeometry()
            width = min(max(640, geometry.get("w", 1120)), screen.width())
            height = min(max(420, geometry.get("h", 760)), screen.height())
            self.resize(width, height)
            x = min(max(screen.left(), geometry.get("x", screen.left())), screen.right() - width + 1)
            y = min(max(screen.top(), geometry.get("y", screen.top())), screen.bottom() - height + 1)
            self.move(x, y)

    def moveEvent(self, event):
        super().moveEvent(event)
        if hasattr(self, "_geometry_timer"):
            self._geometry_timer.start()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "rail"):
            self.rail.setFixedWidth(172 if self.width() < 800 else 184 if self.width() < 1000 else 204)
            self.navigation.item(2).setText(t('desktop_models_audio_short' if self.width() < 800 else 'desktop_models_audio'))
        if hasattr(self, "command_scene"):
            direction = QBoxLayout.Direction.TopToBottom if self.width() < 1000 else QBoxLayout.Direction.LeftToRight
            self.command_scene.setDirection(direction)
            self.command_selectors.setDirection(direction)
        if hasattr(self, "_geometry_timer"):
            self._geometry_timer.start()

    def _save_geometry(self):
        rect = self.geometry()
        self.settings["desktop_geometry"] = {"x": rect.x(), "y": rect.y(), "w": rect.width(), "h": rect.height()}
        self._capture_edit()
