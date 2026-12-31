"""Custom SI count and spawn interval, through HTTP and the TCP game fixture."""
import json

import pytest

CUSTOM = dict(name='custom', count=10, spawn_min=15, spawn_max=25)


def test_custom_preset_roundtrip_and_quick_choices(panel, api, fake_game):
    assert panel.client().post('/api/preset', json=CUSTOM).status_code == 401
    for count, low, high in ((10, 15, 25), (5, 30, 30), (0, 1, 180), (18, 10, 15)):
        values = dict(count=count, spawn_min=low, spawn_max=high)
        response = api.post('/api/preset', json={'name': 'custom', **values})
        assert response.status_code == 200, response.text
        assert response.json()['persisted'] is True
        assert fake_game.commands[-3:] == [f'sm_preset custom {count} {low} {high}', 'sm_preset', 'sm_config']
        status = api.get('/api/status').json()
        assert status['preset'] == 'custom' and status['preset_custom'] == values
        assert status['preset_limit'] == 18
    assert ('admin', 'game.preset') in panel.audit_actions()
    panel.stop()
    panel.start()
    assert api.get('/api/status').json()['preset_custom']['count'] == 18
    for name in ('auto', 'te8', 'te12', 'te16'):
        assert api.post('/api/preset', json={'name': name}).status_code == 200
        status = api.get('/api/status').json()
        assert status['preset'] == name and status['preset_custom'] is None
    assert not any(c.startswith(('map ', 'changelevel ', 'quit', 'exit')) for c in fake_game.commands)


@pytest.mark.parametrize('change', [
    {'count': -1}, {'count': 19}, {'count': 5.5}, {'count': True}, {'count': '5'},
    {'spawn_min': 0}, {'spawn_max': 181}, {'spawn_min': 26}, {'spawn_max': None},
    {'spawn_min': '1;quit'}, {'name': 'te8'}, {'extra': 'bad'},
])
def test_invalid_custom_preset_sends_no_command(api, fake_game, change):
    assert api.post('/api/preset', json={**CUSTOM, **change}).status_code == 400
    assert fake_game.commands == []


def test_custom_requires_positive_plugin_receipt(api, fake_game):
    reply = fake_game.reply
    fake_game.reply = lambda cmd: '无效，可选: auto te8 te12 te16' if cmd.startswith('sm_preset custom ') else reply(cmd)
    response = api.post('/api/preset', json=CUSTOM)
    assert response.status_code == 502 and 'SI Preset' in response.json()['error']
    assert fake_game.state['preset'] == 'te12'


def test_custom_requires_matching_readback(api, fake_game):
    reply = fake_game.reply
    fake_game.reply = lambda cmd: '当前: auto | SI_CAP=18' if cmd == 'sm_preset' else reply(cmd)
    response = api.post('/api/preset', json=CUSTOM)
    assert response.status_code == 502 and '核对' in response.json()['error']


def test_custom_obeys_managed_engine_capacity(api, panel, game_dir, fake_game):
    for name in ('steam.inf', 'gameinfo.txt', 'bin/server_srv.so'):
        path = game_dir.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(b'fixture')
    state = panel.dir / 'pack_state'
    state.mkdir()
    (state / 'receipt.json').write_text(json.dumps(dict(schema=1, game_dir=str(game_dir.root), packs={'infected': {}}, files={})))
    assert api.post('/api/preset', json={**CUSTOM, 'count': 14}).status_code == 409
    assert fake_game.commands == []
    assert api.post('/api/preset', json={**CUSTOM, 'count': 13}).status_code == 200


@pytest.mark.parametrize('reply, status', [('SI_ERROR=profile', 502), ('SI_ERROR=capacity', 409), ('SI_ERROR=save', 502)])
def test_custom_plugin_errors_are_not_success(api, fake_game, reply, status):
    fake_game.reply = lambda cmd: reply
    assert api.post('/api/preset', json=CUSTOM).status_code == status
    assert fake_game.commands == ['sm_preset custom 10 15 25']


def test_quick_choice_surfaces_failed_save(api, fake_game):
    fake_game.reply = lambda cmd: 'SI_ERROR=save'
    assert api.post('/api/preset', json={'name': 'auto'}).status_code == 502


def test_legacy_plugin_still_exposes_quick_choices(api, fake_game):
    reply = fake_game.reply
    fake_game.reply = lambda cmd: '[预设] 当前: te12 | 可选: auto te8 te12 te16' if cmd == 'sm_preset' else reply(cmd)
    status = api.get('/api/status').json()
    assert status['preset'] == 'te12' and status['preset_limit'] is None and status['preset_custom'] is None
    assert api.post('/api/preset', json={'name': 'te8'}).status_code == 200


@pytest.mark.parametrize(('runtime', 'applied', 'message'), [
    ('  max_specials: 10\n  spawn_time_min: 15.0\n  spawn_time_max: 25.0', True, '已生效'),
    ('  max_specials: 4\n  spawn_time_min: 40.0\n  spawn_time_max: 60.0', False, '仍在使用其他参数'),
    ('  max_specials: 10\n  spawn_time_min: 15.0\n  spawn_time_max: 22.0', False, '仍在使用其他参数'),
    ('  max_specials: 10\n  witch_spawn_time_min: 15.0\n  spawn_time_max: 25.0', None, '未能确认'),
    ('Unknown command "sm_config"', None, '未能确认'),
])
def test_custom_reports_actual_infected_bots_state(api, fake_game, runtime, applied, message):
    reply = fake_game.reply
    fake_game.reply = lambda cmd: runtime if cmd == 'sm_config' else reply(cmd)
    response = api.post('/api/preset', json=CUSTOM)
    assert response.status_code == 200
    result = response.json()
    assert result['persisted'] is True
    assert result['applied'] is applied
    assert message in result['out']
