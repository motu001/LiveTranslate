from pathlib import Path
import model_manager


def test_sensevoice_skips_marker_only_modelscope_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(model_manager, 'MODELS_DIR', tmp_path)
    ms = tmp_path / 'modelscope' / 'iic' / 'SenseVoiceSmall'
    ms.mkdir(parents=True)
    (ms / '.mdl').write_text('marker')
    hf = tmp_path / 'huggingface' / 'hub' / 'models--FunAudioLLM--SenseVoiceSmall' / 'snapshots' / 'complete'
    hf.mkdir(parents=True)
    (hf / 'config.yaml').write_text('model: SenseVoiceSmall')
    (hf / 'model.pt').write_bytes(b'weights')
    assert model_manager.get_local_model_path('sensevoice', hub='ms') == str(hf)


def test_sensevoice_marker_alone_is_not_cached(tmp_path, monkeypatch):
    monkeypatch.setattr(model_manager, 'MODELS_DIR', tmp_path)
    ms = tmp_path / 'modelscope' / 'iic' / 'SenseVoiceSmall'
    ms.mkdir(parents=True)
    (ms / '.mdl').write_text('marker')
    assert not model_manager.is_asr_cached('funasr', 'sensevoice-small', 'ms')
