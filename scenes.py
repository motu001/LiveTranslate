"""Local scene snapshots and explicitly whitelisted, versioned JSON sharing.

No file I/O or runtime activation. Names are user-authored: callers must preview
name and optional prompt and obtain export consent; this module cannot infer
whether arbitrary user text contains private information.
"""

from copy import deepcopy
import json
import math
import re
from uuid import uuid4

SCENES_VERSION = 1
SHARE_SCHEMA = "livetranslate.scene"
MAX_SHARE_BYTES = 1024 * 1024


def _enum(*values):
    return ("enum", values)


def _number(low, high, integer=False):
    return ("integer" if integer else "number", low, high)


_TEXT = ("font", 128)
_LANGUAGE = ("language",)
_COLOR = ("color",)
_BOOL = ("bool",)
_ANIMATION = _enum("none", "fade", "slide_left", "slide_right", "slide_up", "slide_down")

_LINE_FIELDS = {
    "type": _enum("original", "translation"), "lang": _LANGUAGE,
    "enabled": _BOOL, "font_family": _TEXT, "font_size": _number(8, 120, True),
    "color": _COLOR, "opacity": _number(0, 255, True), "outline_enabled": _BOOL,
    "outline_color": _COLOR, "outline_width": _number(0, 10, True),
    "align": _enum("left", "center", "right"), "entry_animation": _ANIMATION,
    "exit_animation": _ANIMATION, "animation_duration": _number(50, 3000, True),
}
_SUBTITLE_FIELDS = {
    "enabled": _BOOL, "sentences": _number(1, 20, True),
    "window_width": _number(200, 3840, True), "line_spacing": _number(0, 40, True),
    "bg_color": _COLOR, "bg_opacity": _number(0, 255, True),
    "border_radius": _number(0, 30, True), "auto_hide_timeout": _number(0, 120),
    "auto_hide_animation": _enum("none", "fade", "slide_down"),
    "auto_hide_duration": _number(50, 3000, True), "click_through": _BOOL,
    "lines": ("list", _LINE_FIELDS, 20),
}
_STYLE_FIELDS = {
    "preset": _enum("default", "transparent", "compact", "light", "dracula", "nord",
                    "monokai", "solarized", "gruvbox", "tokyo_night", "catppuccin",
                    "one_dark", "everforest", "kanagawa"),
    "bg_color": _COLOR, "header_color": _COLOR,
    "bg_opacity": _number(0, 255, True), "header_opacity": _number(0, 255, True),
    "border_radius": _number(0, 30, True), "original_font_family": _TEXT,
    "translation_font_family": _TEXT, "font_family": _TEXT,
    "original_font_size": _number(6, 120, True), "translation_font_size": _number(6, 120, True),
    "original_color": _COLOR, "translation_color": _COLOR, "timestamp_color": _COLOR,
    "window_opacity": _number(0, 100, True),
}
_PUBLIC_FIELDS = {
    "asr_engine": _enum("whisper", "funasr", "sensevoice", "funasr-nano",
                        "funasr-mlt-nano", "anime-whisper", "remote-whisper"),
    "whisper_model_size": _enum("tiny", "tiny.en", "base", "base.en", "small", "small.en",
                                "medium", "medium.en", "large", "large-v1", "large-v2",
                                "large-v3", "large-v3-turbo", "turbo"),
    "funasr_model": _enum("sensevoice-small", "funasr-nano-2512", "funasr-mlt-nano-2512"),
    "asr_language": _LANGUAGE, "source_language": _LANGUAGE, "target_language": _LANGUAGE,
    "vad_mode": _enum("silero", "energy", "disabled"), "vad_threshold": _number(0, 1),
    "energy_threshold": _number(0, 1), "min_speech_duration": _number(0.1, 5),
    "max_speech_duration": _number(2, 30), "silence_mode": _enum("auto", "fixed"),
    "silence_duration": _number(0.1, 3), "incremental_asr": _BOOL,
    "interim_interval": _number(1, 10), "sensevoice_pad_seconds": _number(0, 5),
    "whisper_pad_seconds": _number(0, 5), "timeout": _number(1, 60),
    "system_prompt": ("text", 16384), "overlay_enabled": _BOOL,
    "style": ("dict", _STYLE_FIELDS), "subtitle_mode": ("dict", _SUBTITLE_FIELDS),
}
_LOCAL_FIELDS = frozenset(_PUBLIC_FIELDS) | {
    "audio_device", "mic_device", "asr_device", "remote_asr_url", "compute_type",
}
_SAFE_DEFAULTS = {
    "audio_device": "__disabled__", "mic_device": None, "asr_device": "cpu",
    "asr_engine": "funasr", "funasr_model": "sensevoice-small", "asr_language": "auto",
    "target_language": "zh", "vad_mode": "silero", "vad_threshold": 0.5,
    "energy_threshold": 0.03, "min_speech_duration": 1.0, "max_speech_duration": 8.0,
    "silence_mode": "auto", "silence_duration": 0.8, "incremental_asr": True,
    "interim_interval": 1.0, "timeout": 5, "overlay_enabled": False,
    "subtitle_mode": {"enabled": False},
}
_TEMPLATES = {
    "video": {"system_prompt": "Translate dialogue into {target_lang}. Return concise subtitles only."},
    "meeting": {"system_prompt": "Translate speech into {target_lang}. Preserve names, numbers and technical terms."},
    "obs": {"system_prompt": "Translate into {target_lang}. Return short broadcast-ready subtitles only.",
            "subtitle_mode": {"enabled": True, "click_through": True}},
}


def _new_id():
    return uuid4().hex


def _validate_utf8(value, path):
    try:
        value.encode("utf-8")
    except UnicodeError as exc:
        raise ValueError(f"Text must be valid UTF-8 at {path}") from exc


def _name(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise ValueError("Scene name must contain 1 to 200 characters")
    _validate_utf8(value, "name")
    return value.strip()


def _local_snapshot(settings):
    return {key: deepcopy(settings[key]) for key in _LOCAL_FIELDS if key in settings}


def _model_reference(settings):
    index = settings.get("active_model", 0)
    models = settings.get("models", [])
    if index is None or not models:
        return None
    if type(index) is not int or not 0 <= index < len(models):
        raise ValueError("Invalid active model index")
    return models[index]["id"]


def migrate_scenes(settings: dict) -> dict:
    """Copy local settings, preserving unknown fields and assigning missing IDs."""
    if not isinstance(settings, dict):
        raise ValueError("Settings must be an object")
    result = deepcopy(settings)
    version = result.get("scenes_version", SCENES_VERSION)
    if type(version) is not int or version != SCENES_VERSION:
        raise ValueError("Unsupported local scenes version")
    models = result.get("models", [])
    if not isinstance(models, list) or any(not isinstance(model, dict) for model in models):
        raise ValueError("Models must be a list of objects")
    seen = set()
    for model in models:
        if "id" not in model:
            model["id"] = _new_id()
        model_id = model["id"]
        if not isinstance(model_id, str) or not model_id or model_id in seen:
            raise ValueError("Model IDs must be unique nonempty strings")
        seen.add(model_id)
    scenes = result.get("scenes")
    if scenes is None:
        scene = {"id": _new_id(), "name": "默认场景", "version": SCENES_VERSION,
                 "settings": _local_snapshot(result),
                 "translation_model_id": _model_reference(result)}
        scenes = result["scenes"] = [scene]
        result["active_scene_id"] = scene["id"]
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("At least one local scene is required")
    scene_ids = set()
    for scene in scenes:
        if not isinstance(scene, dict):
            raise ValueError("Scene must be an object")
        scene_id = scene.get("id")
        if not isinstance(scene_id, str) or not scene_id or scene_id in scene_ids:
            raise ValueError("Scene IDs must be unique nonempty strings")
        scene_ids.add(scene_id)
        _name(scene.get("name"))
        if type(scene.get("version")) is not int or scene["version"] != SCENES_VERSION:
            raise ValueError("Unsupported local scene version")
        if not isinstance(scene.get("settings"), dict):
            raise ValueError("Scene settings must be an object")
        ref = scene.get("translation_model_id")
        if ref is not None and (not isinstance(ref, str) or not ref):
            raise ValueError("Invalid translation model reference")
    if result.get("active_scene_id") not in scene_ids:
        raise ValueError("Active scene is missing")
    result["scenes_version"] = SCENES_VERSION
    return result


def _validate(value, rule, path):
    kind = rule[0]
    if kind == "dict":
        return _public_snapshot(value, rule[1], path)
    if kind == "list":
        if not isinstance(value, list) or len(value) > rule[2]:
            raise ValueError(f"Invalid list at {path}")
        return [_public_snapshot(item, rule[1], f"{path}[{index}]")
                for index, item in enumerate(value)]
    if kind in {"number", "integer"}:
        valid_type = type(value) is int if kind == "integer" else type(value) in (int, float)
        if not valid_type or not rule[1] <= value <= rule[2] or not math.isfinite(value):
            raise ValueError(f"Invalid numeric value at {path}")
    elif kind == "bool":
        if type(value) is not bool:
            raise ValueError(f"Expected boolean at {path}")
    elif kind == "enum":
        if not isinstance(value, str) or value not in rule[1]:
            raise ValueError(f"Invalid enum at {path}")
    elif kind in {"text", "font"}:
        if not isinstance(value, str) or len(value) > rule[1]:
            raise ValueError(f"Invalid text at {path}")
        _validate_utf8(value, path)
        if kind == "font" and (not value.strip() or any(char in value for char in "/\\:")
                               or any(ord(char) < 32 for char in value)):
            raise ValueError(f"Invalid font family at {path}")
    elif kind == "language":
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{2,8})?", value):
            raise ValueError(f"Invalid language code at {path}")
    elif kind == "color":
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError(f"Invalid color at {path}")
    return deepcopy(value)


def _public_snapshot(settings, fields=None, path="settings"):
    if not isinstance(settings, dict):
        raise ValueError(f"Expected object at {path}")
    fields = _PUBLIC_FIELDS if fields is None else fields
    result = {key: _validate(settings[key], rule, f"{path}.{key}")
              for key, rule in fields.items() if key in settings}
    if "min_speech_duration" in result and "max_speech_duration" in result:
        if result["min_speech_duration"] > result["max_speech_duration"]:
            raise ValueError("Minimum speech duration exceeds maximum")
    return result


def _reject_constant(value):
    raise ValueError("Non-finite JSON constant is not allowed")


def _utf8_size(text):
    if not isinstance(text, str):
        raise ValueError("Scene JSON must be text")
    try:
        size = len(text.encode("utf-8"))
    except UnicodeError as exc:
        raise ValueError("Scene JSON must be valid UTF-8") from exc
    if size > MAX_SHARE_BYTES:
        raise ValueError("Scene JSON exceeds size limit of 1 MiB")


class SceneLibrary:
    """Owned full local settings copy; returned snapshots are independent copies."""

    def __init__(self, settings: dict):
        self.settings = migrate_scenes(settings)

    def _scene(self, scene_id):
        for scene in self.settings["scenes"]:
            if scene["id"] == scene_id:
                return scene
        raise ValueError("Unknown scene ID")

    def capture(self, settings):
        """Sync current globals and flat scene settings to this library's active scene.

        Library scenes/active_scene_id are authoritative; stale UI copies cannot
        overwrite the scene list. Caller must flush edits before scene activation.
        """
        updated = deepcopy(settings)
        updated["scenes"] = deepcopy(self.settings["scenes"])
        updated["active_scene_id"] = self.settings["active_scene_id"]
        updated["scenes_version"] = SCENES_VERSION
        updated = migrate_scenes(updated)
        active = next(scene for scene in updated["scenes"]
                      if scene["id"] == updated["active_scene_id"])
        active["settings"] = _local_snapshot(updated)
        active["translation_model_id"] = _model_reference(updated)
        self.settings = updated

    def create(self, name, template=None):
        name = _name(name)
        if template is not None and (not isinstance(template, str) or template not in _TEMPLATES):
            raise ValueError("Unknown scene template")
        settings = deepcopy(_SAFE_DEFAULTS)
        if template is not None:
            settings.update(deepcopy(_TEMPLATES[template]))
        scene = {"id": _new_id(), "name": name, "version": SCENES_VERSION,
                 "settings": settings, "translation_model_id": None}
        self.settings["scenes"].append(scene)
        return deepcopy(scene)

    def duplicate(self, scene_id):
        scene = deepcopy(self._scene(scene_id))
        scene["id"] = _new_id()
        self.settings["scenes"].append(scene)
        return deepcopy(scene)

    def rename(self, scene_id, name):
        scene = self._scene(scene_id)
        scene["name"] = _name(name)

    def delete(self, scene_id):
        self._scene(scene_id)
        if len(self.settings["scenes"]) == 1:
            raise ValueError("Cannot delete the last scene")
        remaining = [scene for scene in self.settings["scenes"] if scene["id"] != scene_id]
        if self.settings["active_scene_id"] == scene_id:
            self.settings["active_scene_id"] = remaining[0]["id"]
        self.settings["scenes"] = remaining

    def resolve(self, scene_id) -> dict:
        """Merge current global settings and scene settings, never activate a scene.

        None model reference means explicit transcription-only (active_model=None).
        Missing non-null references fail rather than silently choosing a model.
        """
        scene = self._scene(scene_id)
        ref = scene.get("translation_model_id")
        index = None
        if ref is not None:
            index = next((i for i, model in enumerate(self.settings.get("models", []))
                          if model.get("id") == ref), None)
            if index is None:
                raise ValueError("Scene translation model reference is missing")
        result = {key: deepcopy(value) for key, value in self.settings.items()
                  if key not in _LOCAL_FIELDS}
        result.update(deepcopy(_SAFE_DEFAULTS))
        result.update(_local_snapshot(scene["settings"]))
        result["active_model"] = index
        result["active_scene_id"] = scene_id
        return result

    def export_scene(self, scene_id, include_prompt=False) -> str:
        """Serialize public fields; caller must obtain consent for name/prompt.

        Prompt is excluded unless explicitly opted in. Arbitrary name/prompt/font
        text cannot be automatically guaranteed private-information-free.
        """
        if type(include_prompt) is not bool:
            raise ValueError("include_prompt must be boolean")
        scene = self._scene(scene_id)
        settings = deepcopy(scene["settings"])
        if not include_prompt:
            settings.pop("system_prompt", None)
        model_size = settings.get("whisper_model_size")
        if isinstance(model_size, str) and any(char in model_size for char in "/\\:"):
            settings.pop("whisper_model_size")
        payload = {"schema": SHARE_SCHEMA, "version": SCENES_VERSION,
                   "name": _name(scene["name"]), "settings": _public_snapshot(settings)}
        text = json.dumps(payload, ensure_ascii=False, allow_nan=False, indent=2)
        _utf8_size(text)
        return text

    def import_scene(self, text) -> dict:
        """Parse a public JSON scene, append with new ID, leave active scene alone."""
        _utf8_size(text)
        try:
            payload = json.loads(text, parse_constant=_reject_constant)
        except (ValueError, RecursionError) as exc:
            raise ValueError("Invalid scene JSON") from exc
        if not isinstance(payload, dict) or payload.get("schema") != SHARE_SCHEMA:
            raise ValueError("Invalid scene schema")
        if type(payload.get("version")) is not int or payload["version"] != SCENES_VERSION:
            raise ValueError("Unsupported shared scene version")
        name = _name(payload.get("name"))
        settings = deepcopy(_SAFE_DEFAULTS)
        settings.update(_public_snapshot(payload.get("settings")))
        scene = {"id": _new_id(), "name": name, "version": SCENES_VERSION,
                 "settings": settings, "translation_model_id": None}
        self.settings["scenes"].append(scene)
        return deepcopy(scene)
