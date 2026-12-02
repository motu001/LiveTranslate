import copy
import json

import pytest

from scenes import SceneLibrary, migrate_scenes


def test_migration_preserves_model_and_is_idempotent():
    original = {'models': [{'name': 'Local', 'api_key': 'private'}, {'id': 'kept'}],
                'active_model': 1, 'target_language': 'ja', 'future_local': {'token': 'keep'},
                'subtitle_mode': {'x': 42, 'bg_image': 'C:/private', 'future': True}}
    first = migrate_scenes(original)
    assert first['models'][0]['api_key'] == 'private'
    assert first['models'][0]['id']
    assert first['models'][1]['id'] == 'kept'
    assert first['active_model'] == 1
    assert first['scenes'][0]['translation_model_id'] == 'kept'
    assert first['scenes'][0]['settings']['target_language'] == 'ja'
    assert first['future_local'] == original['future_local']
    assert first['subtitle_mode'] == original['subtitle_mode']
    assert migrate_scenes(first) == first
    assert 'id' not in original['models'][0]


def test_capture_syncs_active_scene_and_current_globals_with_copies():
    lib = SceneLibrary({'models': [{'id': 'a', 'api_key': 'old'}], 'active_model': 0})
    settings = copy.deepcopy(lib.settings)
    settings.update(target_language='ko', cache_path='D:/cache', unknown_local=123)
    settings['models'][0]['api_key'] = 'new'
    lib.capture(settings)
    scene = lib.settings['scenes'][0]
    assert scene['settings']['target_language'] == 'ko'
    assert 'cache_path' not in scene['settings']
    assert 'unknown_local' not in scene['settings']
    assert lib.settings['unknown_local'] == 123
    resolved = lib.resolve(scene['id'])
    assert resolved['models'][0]['api_key'] == 'new'
    assert resolved['active_model'] == 0
    resolved['models'][0]['api_key'] = 'changed'
    settings['models'][0]['api_key'] = 'changed'
    assert lib.settings['models'][0]['api_key'] == 'new'


def test_resolve_stable_reference_after_reorder_and_missing_reference():
    lib = SceneLibrary({'models': [{'id': 'a'}, {'id': 'b'}], 'active_model': 1})
    scene_id = lib.settings['active_scene_id']
    lib.settings['models'].reverse()
    assert lib.resolve(scene_id)['active_model'] == 0
    lib.settings['models'] = [{'id': 'a'}]
    with pytest.raises(ValueError, match='model'):
        lib.resolve(scene_id)
    with pytest.raises(ValueError, match='scene'):
        lib.resolve('missing')


def test_crud_fresh_ids_safe_defaults_and_delete_active():
    lib = SceneLibrary({'models': [{'id': 'private-model'}], 'audio_device': 'Private'})
    first = lib.settings['active_scene_id']
    created = lib.create(' Blank ')
    assert created['name'] == 'Blank'
    assert created['translation_model_id'] is None
    assert created['settings']['audio_device'] == '__disabled__'
    assert created['settings']['mic_device'] is None
    assert lib.settings['active_scene_id'] == first
    resolved = lib.resolve(created['id'])
    assert resolved['active_model'] is None
    assert resolved['active_scene_id'] == created['id']
    assert lib.settings['active_scene_id'] == first
    duplicate = lib.duplicate(first)
    assert len({first, created['id'], duplicate['id']}) == 3
    lib.rename(duplicate['id'], 'Renamed')
    assert lib.settings['scenes'][-1]['name'] == 'Renamed'
    lib.delete(first)
    assert lib.settings['active_scene_id'] == created['id']
    lib.delete(duplicate['id'])
    with pytest.raises(ValueError, match='last'):
        lib.delete(created['id'])
    for operation in (lib.duplicate, lib.delete):
        with pytest.raises(ValueError):
            operation('missing')
    for name in ('', '   ', 3, 'x' * 201):
        with pytest.raises(ValueError):
            lib.create(name)
        with pytest.raises(ValueError):
            lib.rename(created['id'], name)


@pytest.mark.parametrize('template', ['video', 'meeting', 'obs'])
def test_templates_only_use_safe_defaults(template):
    lib = SceneLibrary({'remote_asr_url': 'http://private', 'asr_device': 'GPU',
                        'models': [{'api_key': 'secret'}], 'system_prompt': 'private'})
    scene = lib.create('Template', template=template)
    assert scene['translation_model_id'] is None
    assert scene['settings']['audio_device'] == '__disabled__'
    assert scene['settings']['mic_device'] is None
    assert 'remote_asr_url' not in scene['settings']
    assert 'secret' not in repr(scene)
    assert 'private' not in repr(scene)
    with pytest.raises(ValueError):
        lib.create('Bad', template='missing')


def test_export_recursive_whitelist_and_prompt_opt_in():
    lib = SceneLibrary({
        'models': [{'id': 'local-id', 'api_key': 'secret', 'api_base': 'http://private'}],
        'active_model': 0, 'remote_asr_url': 'http://private', 'audio_device': 'Private Device',
        'asr_device': 'Private GPU', 'cache_path': 'C:/private', 'system_prompt': 'private prompt',
        'style': {'bg_color': '#123456', 'api_key': 'secret', 'x': 991},
        'subtitle_mode': {'enabled': True, 'x': 991, 'bg_image': 'C:/private',
                          'lines': [{'type': 'translation', 'lang': 'zh', 'font_size': 28,
                                     'api_key': 'secret', 'x': 991, 'bg_image': 'C:/private',
                                     'nested': {'token': 'secret'}}]},
    })
    scene_id = lib.settings['active_scene_id']
    text = lib.export_scene(scene_id)
    for private in ('secret', 'http://private', 'Private Device', 'Private GPU', 'C:/private',
                    'local-id', 'private prompt', '991', 'nested'):
        assert private not in text
    payload = json.loads(text)
    assert payload['settings']['style'] == {'bg_color': '#123456'}
    assert payload['settings']['subtitle_mode']['lines'][0]['font_size'] == 28
    assert 'system_prompt' not in payload['settings']
    assert json.loads(lib.export_scene(scene_id, include_prompt=True))['settings']['system_prompt'] == 'private prompt'


def shared(settings=None, **extra):
    return json.dumps({'schema': 'livetranslate.scene', 'version': 1, 'name': 'Imported',
                       'settings': {} if settings is None else settings, **extra})


def test_import_new_id_no_activation_no_connections_or_global_changes():
    lib = SceneLibrary({'models': [{'id': 'a', 'api_key': 'secret'}], 'active_model': 0,
                        'remote_asr_url': 'http://local'})
    before = copy.deepcopy(lib.settings)
    payload = shared({'target_language': 'ja', 'audio_device': 'injected',
                      'remote_asr_url': 'http://injected', 'models': [{'api_key': 'injected'}],
                      'subtitle_mode': {'x': 99, 'lines': [{'font_size': 25, 'token': 'injected'}]}},
                     id=before['active_scene_id'], translation_model_id='a')
    imported = lib.import_scene(payload)
    assert imported['id'] != before['active_scene_id']
    assert imported['translation_model_id'] is None
    assert imported['settings']['audio_device'] == '__disabled__'
    assert imported['settings']['target_language'] == 'ja'
    assert 'remote_asr_url' not in imported['settings']
    assert imported['settings']['subtitle_mode']['lines'] == [{'font_size': 25}]
    assert lib.settings['active_scene_id'] == before['active_scene_id']
    assert lib.settings['models'] == before['models']
    assert lib.settings['remote_asr_url'] == before['remote_asr_url']
    assert lib.import_scene(payload)['id'] != imported['id']
    imported['settings']['target_language'] = 'ko'
    assert lib.settings['scenes'][-2]['settings']['target_language'] == 'ja'


@pytest.mark.parametrize('text', [
    'not json', '[]', '{}', shared(version=2), shared(version=True), shared(schema='bad'),
    shared(unknown=float('nan')), shared(unknown=float('inf')),
    shared(name=''), shared(name='x' * 201), shared(settings=[]),
    shared({'vad_threshold': float('nan')}), shared({'vad_threshold': float('inf')}),
    shared({'vad_threshold': -0.1}), shared({'vad_threshold': True}),
    shared({'timeout': 0}), shared({'incremental_asr': 'yes'}), shared({'asr_engine': 'bad'}),
    shared({'target_language': 'http://private'}), shared({'whisper_model_size': 'C:/private'}),
    shared({'system_prompt': 'x' * 16385}), shared({'style': []}),
    shared({'style': {'window_opacity': 101}}),
    shared({'style': {'original_font_family': 'C:/private'}}),
    shared({'style': {'translation_font_family': 'http://private'}}),
    shared({'subtitle_mode': {'lines': [{'font_family': 'C:\\private'}]}}),
    shared({'subtitle_mode': {'lines': [{'font_family': ''}]}}),
    shared({'subtitle_mode': {'lines': [{'font_family': 'font\nprivate'}]}}),
    shared({'subtitle_mode': {'lines': {}}}),
    shared({'subtitle_mode': {'lines': [1]}}),
    shared({'subtitle_mode': {'lines': [{'font_size': -1}]}}),
    shared({'subtitle_mode': {'lines': [{'opacity': 256}]}}),
    shared({'subtitle_mode': {'lines': [{'align': 'bad'}]}}),
    shared({'subtitle_mode': {'lines': [{'color': 'not color'}]}}),
    shared({'subtitle_mode': {'auto_hide_timeout': float('inf')}}),
    shared({'subtitle_mode': {'lines': [{'entry_animation': 'execute'}]}}),
    shared({'min_speech_duration': 10, 'max_speech_duration': 2}),
])
def test_import_rejects_invalid_data_atomically(text):
    lib = SceneLibrary({})
    before = copy.deepcopy(lib.settings)
    with pytest.raises(ValueError):
        lib.import_scene(text)
    assert lib.settings == before


def test_utf8_byte_limit_and_export_validation():
    lib = SceneLibrary({})
    for oversized in (shared(unknown='字' * 350000),
                      json.dumps({'unknown': '字' * 350000}, ensure_ascii=False)):
        assert len(oversized.encode('utf-8')) > 1024 * 1024
        with pytest.raises(ValueError, match='size'):
            lib.import_scene(oversized)
    active = lib.settings['scenes'][0]
    active['settings']['subtitle_mode'] = {'lines': [{'font_size': float('nan')}]}
    with pytest.raises(ValueError):
        lib.export_scene(active['id'])


def test_canonical_remote_engine_and_overlay_output_round_trip():
    lib = SceneLibrary({'asr_engine': 'remote-whisper', 'overlay_enabled': False})
    scene = lib.settings['scenes'][0]
    text = lib.export_scene(scene['id'])
    settings = json.loads(text)['settings']
    assert settings['asr_engine'] == 'remote-whisper'
    assert settings['overlay_enabled'] is False
    assert lib.import_scene(text)['settings']['overlay_enabled'] is False


def test_transcript_setting_is_global_and_survives_scene_resolution():
    lib = SceneLibrary({'auto_save_transcript': True})
    assert 'auto_save_transcript' not in lib.settings['scenes'][0]['settings']
    created = lib.create('Blank')
    assert 'auto_save_transcript' not in created['settings']
    assert lib.resolve(created['id'])['auto_save_transcript'] is True
    imported = lib.import_scene(shared({'auto_save_transcript': False}))
    assert 'auto_save_transcript' not in imported['settings']
    assert lib.resolve(imported['id'])['auto_save_transcript'] is True
    assert 'auto_save_transcript' not in json.loads(lib.export_scene(created['id']))['settings']


def test_export_omits_local_custom_whisper_path():
    lib = SceneLibrary({'whisper_model_size': 'C:/private/model', 'target_language': 'ja'})
    text = lib.export_scene(lib.settings['active_scene_id'])
    assert 'C:/private' not in text
    assert 'whisper_model_size' not in json.loads(text)['settings']
    assert json.loads(text)['settings']['target_language'] == 'ja'


@pytest.mark.parametrize('settings', [
    {'system_prompt': '\ud800'},
    {'style': {'original_font_family': '\ud800'}},
    {'subtitle_mode': {'lines': [{'font_family': '\ud800'}]}},
])
def test_import_rejects_decoded_surrogate_text_atomically(settings):
    lib = SceneLibrary({})
    before = copy.deepcopy(lib.settings)
    with pytest.raises(ValueError):
        lib.import_scene(shared(settings))
    assert lib.settings == before


def test_surrogate_scene_names_rejected_before_mutation():
    lib = SceneLibrary({})
    before = copy.deepcopy(lib.settings)
    for operation in (
        lambda: lib.import_scene(shared(name='\ud800')),
        lambda: lib.create('\ud800'),
        lambda: lib.rename(lib.settings['active_scene_id'], '\ud800'),
    ):
        with pytest.raises(ValueError):
            operation()
        assert lib.settings == before


def test_safe_overlay_default_preserves_saved_preferences():
    lib = SceneLibrary({'overlay_enabled': True})
    active = lib.settings['active_scene_id']
    assert lib.resolve(active)['overlay_enabled'] is True
    assert lib.create('Blank')['settings']['overlay_enabled'] is False
    assert lib.import_scene(shared())['settings']['overlay_enabled'] is False
    assert lib.import_scene(shared({'overlay_enabled': True}))['settings']['overlay_enabled'] is True
    assert lib.resolve(active)['overlay_enabled'] is True


def test_migration_rejects_unknown_versions_and_duplicate_model_ids():
    with pytest.raises(ValueError):
        migrate_scenes({'scenes_version': 99})
    with pytest.raises(ValueError):
        migrate_scenes({'models': [{'id': 'same'}, {'id': 'same'}]})
