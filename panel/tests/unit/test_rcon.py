import socket, threading, time
from concurrent.futures import ThreadPoolExecutor

import pytest

from l4d2panel.errors import IntegrationError
from l4d2panel.integrations.rcon import RconClient
from l4d2panel.integrations.sm_files import SERVER_CFG_LOCK, read_rcon_password


def test_run_returns_filtered_output(fake_game):
    rc = RconClient('127.0.0.1', fake_game.port, lambda: 'fakerc0n')
    assert rc.run('sm version') == 'echo: sm version'
    fake_game.status_text = 'L 09/22/2026 - 12:00:00: log echo\n[SM] Changed cvar "x" to "1".\nserver_cvar: "a" "b"\nkeep me\n\n  \nand me'
    assert rc.run('status') == 'keep me\nand me'
    assert fake_game.commands == ['sm version', 'status']


def test_status_waiting_for_config_does_not_block_difficulty_change(fake_game, game_dir):
    reading = threading.Event()

    def password():
        reading.set()
        return read_rcon_password(game_dir.cfg)

    rc = RconClient('127.0.0.1', fake_game.port, password)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with SERVER_CFG_LOCK:  # set_difficulty holds this across persistence and live verification
            status = pool.submit(rc.run, 'status')
            assert reading.wait(2)
            # Fail before attempting the reverse acquisition so a regression cannot hang pytest.
            assert not rc.lock.locked()
            rc.run('z_difficulty Hard')
            assert '"Hard"' in rc.run('z_difficulty')
        assert 'players :' in status.result(timeout=3)
    assert fake_game.commands == ['z_difficulty Hard', 'z_difficulty', 'status']


def test_target_change_during_password_lookup_aborts_before_auth(fake_game):
    def password():
        rc.port = fake_game.port
        return 'stale'

    rc = RconClient('127.0.0.1', 0, password)
    with pytest.raises(IntegrationError, match='目标'):
        rc.run('status')
    assert fake_game.auth_failures == 0
    assert fake_game.commands == []


def test_wrong_password(fake_game):
    with pytest.raises(IntegrationError, match='密码'):
        RconClient('127.0.0.1', fake_game.port, lambda: 'nope').run('status')


def test_connection_refused():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    with pytest.raises(IntegrationError, match='RCON 连接失败'):
        RconClient('127.0.0.1', port, lambda: 'x').run('status')


def test_peer_closing_mid_reply_does_not_hang():
    srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(1)
    def close_on_connect():
        c, _ = srv.accept(); c.recv(64); c.close()
    threading.Thread(target=close_on_connect, daemon=True).start()
    rc = RconClient('127.0.0.1', srv.getsockname()[1], lambda: 'x', timeout=3)
    t0 = time.time()
    with pytest.raises(IntegrationError):
        rc.run('status')
    assert time.time() - t0 < 5
    assert not rc.lock.locked()      # the lock is released on failure: the next command can run
    srv.close()
