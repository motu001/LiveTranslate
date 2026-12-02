import os
import importlib.util
import threading
import time
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import torch  # noqa: F401
import httpx
import numpy as np
import pytest
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def status_module():
    assert importlib.util.find_spec("runtime_status") is not None, "Runtime status controller is missing"
    import runtime_status
    return runtime_status


def wait_until(predicate):
    deadline = time.monotonic() + 2
    while not predicate() and time.monotonic() < deadline:
        QTest.qWait(10)
    assert predicate()


def factory(handler):
    return lambda **kwargs: httpx.Client(transport=httpx.MockTransport(handler), **kwargs)


def test_remote_check_only_gets_health_and_does_not_activate(qt_app):
    module = status_module()
    requests = []
    def serve(request):
        requests.append(request)
        return httpx.Response(200, json={"status": "ok", "model": "small"})
    controller = module.RuntimeStatus(client_factory=factory(serve))
    controller.test_remote("http://typed.invalid:8765/base/")
    wait_until(lambda: not controller.snapshot.busy)
    result = controller.snapshot
    assert result.check_state == "success"
    assert result.model == "small" and result.checked_at and result.latency_ms >= 0
    assert result.asr_state == "unavailable"
    assert [(r.method, str(r.url)) for r in requests] == [("GET", "http://typed.invalid:8765/base/health")]
    assert requests[0].extensions["timeout"]["read"] == 5.0


@pytest.mark.parametrize("url", ["file:///tmp/a", "http://user:secret@host", "http://host/?key=x", "http://host/#x", "http://", "garbage"])
def test_bad_url_never_reaches_transport(qt_app, url):
    controller = status_module().RuntimeStatus(client_factory=factory(lambda request: pytest.fail("Network attempted")))
    controller.test_remote(url)
    assert controller.snapshot.check_state == "invalid_url"
    assert not controller.snapshot.busy


@pytest.mark.parametrize("response,state", [
    (httpx.Response(503), "http_error"),
    (httpx.Response(302, headers={"location": "http://other.invalid"}), "http_error"),
    (httpx.Response(200, json={"status": "ok"}), "protocol_error"),
    (httpx.Response(200, json=[]), "protocol_error"),
    (httpx.Response(200, content=b"x" * 20000), "response_too_large"),
])
def test_remote_failure_is_inline_and_bounded(qt_app, response, state):
    controller = status_module().RuntimeStatus(client_factory=factory(lambda request: response))
    controller.test_remote("http://host.invalid")
    wait_until(lambda: not controller.snapshot.busy)
    assert controller.snapshot.check_state == state


def test_timeout_is_safe_and_does_not_expose_url(qt_app):
    def fail(request):
        raise httpx.ReadTimeout("private-url secret", request=request)
    controller = status_module().RuntimeStatus(client_factory=factory(fail))
    controller.test_remote("http://host.invalid")
    wait_until(lambda: not controller.snapshot.busy)
    assert controller.snapshot.check_state == "timeout"
    assert "secret" not in repr(controller.snapshot)


def test_edited_configuration_and_close_ignore_old_result(qt_app):
    gate = threading.Event()
    def slow(request):
        gate.wait(1)
        return httpx.Response(200, json={"status": "ok", "model": "old"})
    controller = status_module().RuntimeStatus(client_factory=factory(slow))
    controller.test_remote("http://old.invalid")
    controller.invalidate()
    gate.set()
    QTest.qWait(50)
    assert controller.snapshot.model == ""
    assert not controller.snapshot.busy
    controller.close()
    controller.test_remote("http://old.invalid")
    assert not controller.snapshot.busy


def test_unsaved_bad_endpoint_test_preserves_active_ready_state(qt_app):
    controller = status_module().RuntimeStatus(client_factory=factory(lambda request: httpx.Response(503)))
    controller.set_asr("ready")
    controller.test_remote("http://unsaved.invalid")
    wait_until(lambda: not controller.snapshot.busy)
    assert controller.snapshot.asr_state == "ready"
    assert controller.snapshot.check_state == "http_error"


def test_cancel_pending_reconnect_does_not_leave_loading_state(qt_app):
    controller = status_module().RuntimeStatus()
    controller.set_asr("loading")
    controller.invalidate()
    assert controller.snapshot.asr_state == "unavailable"


def test_local_check_uses_cache_and_worker_readiness_only(qt_app):
    controller = status_module().RuntimeStatus()
    controller.check_local(False, False)
    assert controller.snapshot.check_state == "model_missing"
    controller.check_local(True, False)
    assert controller.snapshot.check_state == "worker_not_ready"
    controller.check_local(True, True)
    assert controller.snapshot.check_state == "success"


def test_remote_no_speech_is_ready_but_request_failure_disconnects(monkeypatch):
    from asr_remote import RemoteASREngine
    responses = iter([httpx.Response(200, json={"status": "ok", "model": "small"}),
                      httpx.Response(200, json={"text": ""}), httpx.Response(503)])
    real_client = httpx.Client
    monkeypatch.setattr("asr_remote.httpx.Client", lambda **kwargs: real_client(
        transport=httpx.MockTransport(lambda request: next(responses)), **kwargs))
    engine = RemoteASREngine("http://host.invalid")
    assert engine.transcribe(np.zeros(512, dtype=np.float32)) is None
    assert engine.status == "ready"
    assert engine.transcribe(np.zeros(512, dtype=np.float32)) is None
    assert engine.status == "disconnected"
    assert engine.last_error
    engine.shutdown()
    assert engine.status == "closed"
