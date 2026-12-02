from dataclasses import dataclass, replace
from datetime import datetime
import json
import threading
import time
from urllib.parse import urlsplit

import httpx
from PyQt6.QtCore import QObject, QTimer, pyqtSignal, pyqtSlot


@dataclass(frozen=True)
class StatusSnapshot:
    audio_state: str = "paused"
    asr_state: str = "unavailable"
    translation_state: str = "untested"
    output_state: str = "off"
    check_state: str = "untested"
    busy: bool = False
    checked_at: str = ""
    model: str = ""
    latency_ms: float = 0.0
    error: str = ""


def health_url(value):
    value = value.strip()
    try:
        parsed = urlsplit(value)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname
                or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment or "?" in value or "#" in value):
            raise ValueError("Invalid ASR URL")
        parsed.port
        return str(httpx.URL(value.rstrip("/") + "/health"))
    except (ValueError, httpx.InvalidURL):
        raise ValueError("Invalid ASR URL") from None


def probe_remote(value, client_factory=httpx.Client):
    started = time.monotonic()
    state, model = "success", ""
    try:
        url = health_url(value)
        with client_factory(timeout=httpx.Timeout(5.0), trust_env=False, follow_redirects=False) as client:
            with client.stream("GET", url) as response:
                response.raise_for_status()
                body = bytearray()
                for chunk in response.iter_bytes():
                    if time.monotonic() - started > 6:
                        raise httpx.ReadTimeout("ASR health deadline exceeded")
                    if len(body) + len(chunk) > 16384:
                        return "response_too_large", "", (time.monotonic() - started) * 1000
                    body.extend(chunk)
                info = json.loads(body)
                if not isinstance(info, dict) or info.get("status") != "ok" or not isinstance(info.get("model"), str):
                    state = "protocol_error"
                else:
                    model = info["model"][:200]
    except ValueError:
        state = "protocol_error"
    except httpx.TimeoutException:
        state = "timeout"
    except httpx.HTTPStatusError:
        state = "http_error"
    except Exception:
        state = "connection_error"
    return state, model, (time.monotonic() - started) * 1000


class RuntimeStatus(QObject):
    changed = pyqtSignal(object)
    check_finished = pyqtSignal(int, object)
    _completed = pyqtSignal(int, object)
    pipeline_changed = pyqtSignal(str, str)

    def __init__(self, parent=None, client_factory=httpx.Client):
        super().__init__(parent)
        self.snapshot = StatusSnapshot()
        self._client_factory = client_factory
        self._generation = 0
        self._closed = False
        self._deadline = QTimer(self)
        self._deadline.setSingleShot(True)
        self._deadline.setInterval(6000)
        self._deadline.timeout.connect(self._expired)
        self._completed.connect(self._finish)
        self.pipeline_changed.connect(self.set_asr)

    def update(self, **values):
        snapshot = replace(self.snapshot, **values)
        if snapshot != self.snapshot:
            self.snapshot = snapshot
            self.changed.emit(snapshot)

    @pyqtSlot(str, str)
    def set_asr(self, state, error=""):
        self.update(asr_state=state, error=error)

    def invalidate(self):
        self._generation += 1
        self._deadline.stop()
        self.update(busy=False, check_state="untested", model="", checked_at="", latency_ms=0.0,
                    asr_state="unavailable" if self.snapshot.asr_state == "loading" else self.snapshot.asr_state)

    def close(self):
        self._closed = True
        self.invalidate()

    def test_remote(self, value):
        if self._closed:
            return None
        self.invalidate()
        token = self._generation
        try:
            health_url(value)
        except ValueError:
            self._finish(token, ("invalid_url", "", 0.0))
            return token
        self.update(busy=True, check_state="checking")
        self._deadline.start()
        def work():
            result = probe_remote(value, self._client_factory)
            try:
                self._completed.emit(token, result)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()
        return token

    @pyqtSlot(int, object)
    def _finish(self, token, result):
        if self._closed or token != self._generation:
            return
        self._deadline.stop()
        state, model, latency = result
        self.update(busy=False, check_state=state, model=model, latency_ms=latency,
                    checked_at=datetime.now().strftime("%H:%M:%S"))
        self.check_finished.emit(token, self.snapshot)

    def _expired(self):
        token = self._generation
        self._finish(token, ("timeout", "", 6000.0))
        self._generation += 1

    def check_local(self, cached, ready):
        self.invalidate()
        state = "model_missing" if not cached else "worker_not_ready" if not ready else "success"
        self._finish(self._generation, (state, "", 0.0))
