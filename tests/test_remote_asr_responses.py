import httpx
import numpy as np
import pytest
from asr_remote import RemoteASREngine


def engine_with_responses(monkeypatch, responses):
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=next(responses))))
    monkeypatch.setattr('asr_remote.httpx.Client', lambda **kwargs: client)
    return RemoteASREngine('http://test.invalid', health_verified=True)


def test_empty_transcription_does_not_disconnect_and_next_request_works(monkeypatch):
    engine = engine_with_responses(monkeypatch, iter([
        {'text': None, 'language': 'en', 'elapsed': 0.1},
        {'text': 'Hello', 'language': 'en', 'elapsed': 0.2},
    ]))
    try:
        assert engine.transcribe(np.zeros(512, dtype=np.float32)) is None
        assert engine.status == 'ready'
        assert engine.last_error == ''
        assert engine.transcribe(np.zeros(512, dtype=np.float32))['text'] == 'Hello'
    finally:
        engine.shutdown()


@pytest.mark.parametrize('body', [{'text': 12}, {'text': []}, ['invalid']])
def test_invalid_transcription_still_disconnects(monkeypatch, body):
    engine = engine_with_responses(monkeypatch, iter([body]))
    try:
        assert engine.transcribe(np.zeros(512, dtype=np.float32)) is None
        assert engine.status == 'disconnected'
    finally:
        engine.shutdown()

def test_remote_default_allows_slow_inference_but_fast_connect(monkeypatch):
    captured = {}
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={'text': ''})))
    def factory(**kwargs):
        captured.update(kwargs)
        return client
    monkeypatch.setattr('asr_remote.httpx.Client', factory)
    engine = RemoteASREngine('http://test.invalid', health_verified=True)
    try:
        assert captured['timeout'].read == 120.0
        assert captured['timeout'].connect == 5.0
    finally:
        engine.shutdown()


def test_remote_read_timeout_has_specific_reason(monkeypatch):
    def serve(request):
        raise httpx.ReadTimeout('slow inference', request=request)
    client = httpx.Client(transport=httpx.MockTransport(serve))
    monkeypatch.setattr('asr_remote.httpx.Client', lambda **kwargs: client)
    engine = RemoteASREngine('http://test.invalid', health_verified=True)
    try:
        assert engine.transcribe(np.zeros(512, dtype=np.float32)) is None
        assert engine.last_error == 'inference_timeout'
    finally:
        engine.shutdown()
