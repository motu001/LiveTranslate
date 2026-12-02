from copy import deepcopy

from PyQt6.QtCore import QObject, pyqtSignal


class SceneCoordinator(QObject):
    busy_changed = pyqtSignal(bool)
    result = pyqtSignal(str, bool, str)

    def __init__(self, library, get_settings, apply_settings, pause, resume,
                 is_running, invalidate, parent=None):
        super().__init__(parent)
        self.library = library
        self.get_settings = get_settings
        self.apply_settings = apply_settings
        self.pause = pause
        self.resume = resume
        self.is_running = is_running
        self.invalidate = invalidate
        self.busy = False

    def switch(self, scene_id):
        if self.busy:
            return False
        old_library = deepcopy(self.library.settings)
        try:
            settings = self.get_settings()
            available = {model.get("id") for model in settings.get("models", [])}
            unresolved = {scene["id"]: scene["translation_model_id"]
                          for scene in self.library.settings["scenes"]
                          if scene.get("translation_model_id") is not None
                          and scene["translation_model_id"] not in available}
            self.library.capture(settings)
            for scene in self.library.settings["scenes"]:
                if scene["id"] in unresolved:
                    scene["translation_model_id"] = unresolved[scene["id"]]
            target = self.library.resolve(scene_id)
        except Exception as exc:
            self.library.settings = old_library
            self.result.emit(scene_id, False, str(exc))
            return False
        previous = deepcopy(self.library.settings)
        running = self.is_running()
        self.busy = True
        self.busy_changed.emit(True)
        success = False
        restored = True
        error = ""
        try:
            self.pause()
            self.invalidate()
            if self.apply_settings(target) is not True:
                raise RuntimeError("Scene activation failed")
            self.library.settings = deepcopy(target)
            self.library.capture(target)
            success = True
        except Exception as exc:
            error = str(exc)
            self.library.settings = previous
            try:
                restored = self.apply_settings(previous) is True
            except Exception as restore_exc:
                restored = False
                error += f"; restore failed: {restore_exc}"
            if not restored:
                error += "; previous scene restore failed; pipeline remains paused"
        finally:
            if running and (success or restored):
                self.resume()
            self.busy = False
            self.busy_changed.emit(False)
            self.result.emit(scene_id, success, error)
        return success
