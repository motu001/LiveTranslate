import logging
import struct

import httpx
import numpy as np

log = logging.getLogger("LiveTranslate.ASR.Remote")


class RemoteASREngine:
    """Speech-to-text via remote faster-whisper server.

    Sends raw PCM audio to the server, receives transcription back.
    Implements the same interface as ASREngine for drop-in replacement.
    """

    def __init__(self, server_url="http://127.0.0.1:8765", timeout=120.0, health_verified=False):
        self._url = server_url.rstrip("/") + "/transcribe"
        self._health_url = server_url.rstrip("/") + "/health"
        # trust_env=False bypasses the system / HTTP(S)_PROXY: the URL points
        # straight at a LAN/localhost server, and routing localhost through a proxy
        # returns a non-JSON error page instead of connecting. Bound the connect
        # phase so an unreachable host fails fast rather than blocking the load dialog.
        self._client = httpx.Client(
            timeout=httpx.Timeout(timeout, connect=5.0), trust_env=False
        )
        self.language = None

        self.last_error = ""
        self._status = "ready"
        if not health_verified:
            try:
                r = self._client.get(self._health_url)
                r.raise_for_status()
                info = r.json()
                if not isinstance(info, dict) or info.get("status") != "ok" or not isinstance(info.get("model"), str):
                    raise ValueError("Invalid ASR health response")
            except Exception:
                self._client.close()
                self._status = "disconnected"
                raise ConnectionError("Remote ASR connection failed. Check the server and URL.") from None
        log.info("Remote ASR connection ready")

    # --- ASRClient-compatible shim ----------------------------------------
    # The pipeline drives the active ASR backend through the ASRClient interface
    # (a worker-process proxy). RemoteASREngine runs in-process, so it presents the
    # same surface to slot into _switch_asr_engine / _run_asr / _mem_snapshot etc.

    @property
    def status(self) -> str:
        return self._status

    @property
    def pid(self):
        # No worker process; a None pid makes the memory monitor and worker-recycle
        # logic skip this engine.
        return None

    def shutdown(self):
        self.unload()

    def terminate(self):
        self.unload()

    def set_input_padding(self, pad_seconds):
        pass

    def set_language(self, language: str):
        old = self.language
        self.language = language if language != "auto" else None
        log.info(f"Remote ASR language: {old} -> {self.language}")

    def to_device(self, device: str):
        # Remote server handles device management
        log.info(f"Remote ASR ignores device change (server-side): {device}")
        return True

    def unload(self):
        self._status = "closed"
        self._client.close()
        log.info("Remote ASR connection closed")

    def transcribe(
        self, audio: np.ndarray, word_timestamps: bool = False, **kwargs
    ) -> dict | None:
        """Send audio to remote server and return transcription."""
        if audio.dtype != np.float32:
            audio = audio.astype(np.float32)

        # Build request: [lang_len: uint32][language: bytes][audio: float32 bytes]
        lang_str = (self.language or "").encode("utf-8")
        header = struct.pack("<I", len(lang_str)) + lang_str
        payload = header + audio.tobytes()

        try:
            r = self._client.post(self._url, content=payload)
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, dict) or (
                data.get("text") is not None and not isinstance(data["text"], str)
            ):
                raise ValueError("Invalid ASR transcription response")
        except Exception as exc:
            self._status = "disconnected"
            self.last_error = ("inference_timeout" if isinstance(exc, httpx.ReadTimeout)
                               else "Remote ASR request failed. Test the connection and reconnect.")
            log.warning("Remote ASR request failed (%s); connection unavailable", type(exc).__name__)
            return None

        self._status = "ready"
        self.last_error = ""
        text = data.get("text")
        if not text:
            return None

        elapsed = data.get("elapsed", 0)
        log.debug(f"Remote ASR: {elapsed:.2f}s -> {text[:60]}")

        detected_lang = data.get("language", "unknown")
        return {
            "text": text,
            "language": detected_lang,
            "language_name": detected_lang,
        }
