"""Native in-memory visual review; no live audio, network or saved settings."""
import os
import sys
from pathlib import Path

os.environ.setdefault('QT_QPA_PLATFORM', 'windows')
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import torch  # noqa: F401,E402
import yaml
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFontDatabase
from PyQt6.QtCore import QPoint
import audio_capture
import control_panel
from i18n import set_lang
from session_state import SessionState
from desktop_window import DesktopWindow
from workspace_style import workspace_font

out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True, exist_ok=True)
width = int(sys.argv[2]) if len(sys.argv) > 2 else 1120
set_lang('zh')
app = QApplication([])
for path in ('C:/Windows/Fonts/msyh.ttc', 'C:/Windows/Fonts/segoeui.ttf'):
    QFontDatabase.addApplicationFont(path)
app.setFont(workspace_font())
audio_capture.list_output_devices = lambda: ['Demo speakers']
audio_capture.list_input_devices = lambda: ['Demo microphone']
control_panel._load_saved_settings = lambda: None
config = yaml.safe_load((root / 'config.yaml').read_text('utf-8'))
settings = {
    'models': [{'name': 'Demo translation model', 'model': 'demo', 'api_base': '', 'api_key': ''}],
    'active_model': 0, 'asr_engine': 'funasr', 'funasr_model': 'sensevoice-small',
    'asr_device': 'cpu', 'audio_device': '__disabled__', 'mic_device': None,
    'target_language': 'zh', 'asr_language': 'auto', 'desktop_theme': 'light',
    'auto_save_transcript': False,
}
panel = control_panel.ControlPanel(config, saved_settings=settings, embedded=True, save_callback=lambda _: None)
state = SessionState()
window = DesktopWindow(panel, state, panel.get_settings())
window.set_tray_available(True)
window.resize(width, 760)
window.show()
for index, original, translation in (
    (1, 'Choose a scene and start translating when you are ready.', '选择场景，准备好后即可开始翻译。'),
    (2, 'Your overlay and OBS subtitles can be opened independently.', '悬浮窗和 OBS 字幕可以独立开启。'),
    (3, 'This preview uses demonstration text only.', '本预览仅使用演示文本，不采集或发送音频。'),
):
    state.add_message(index, f'12:30:0{index}', original, 'en', 126)
    state.update_translation(index, translation, 312)
state.update_asr_device('SenseVoice · CPU')
state.update_stats(3, 3, 186, 92, 0)
window._render()
app.processEvents()
window.grab().save(str(out / 'desktop-light.png'))
window.set_theme('dark')
app.processEvents()
window.grab().save(str(out / 'desktop-dark.png'))
for index, name in ((1, 'scenes'), (2, 'models'), (3, 'subtitles'), (5, 'status')):
    if index == 5:
        window.runtime_status.set_asr('unavailable', 'connection_error')
    window.navigation.setCurrentRow(index)
    app.processEvents()
    window.grab().save(str(out / f'desktop-{name}.png'))
window.navigation.setCurrentRow(1)
app.processEvents()
menu = window.scene_editor.more_menu
menu.popup(window.scene_editor.more_button.mapToGlobal(QPoint(0, 32)))
app.processEvents()
menu.grab().save(str(out / 'scene-more-dark.png'))
menu.hide()
window.navigation.setCurrentRow(0)
window.source_combo.showPopup()
app.processEvents()
window.source_combo.view().window().grab().save(str(out / 'language-popup-dark.png'))
window.source_combo.hidePopup()
state.clear()
window._render()
app.processEvents()
window.grab().save(str(out / 'desktop-empty-dark.png'))
window.hide()
set_lang('en')
english = DesktopWindow(panel, state, window.settings)
english.set_tray_available(True)
english.resize(width, 760)
english.show()
app.processEvents()
english.grab().save(str(out / 'desktop-english-dark.png'))
english.set_busy(True)
app.processEvents()
english.grab().save(str(out / 'desktop-busy-dark.png'))
english.hide()
print(f'Native demo review captured at {width}px')
