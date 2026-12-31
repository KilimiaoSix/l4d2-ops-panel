"""Live game state and settings: players, cached flags (preset / whitelist / difficulty / damage factors),
and the RCON-driven actions of the 游戏设置 and 玩家 pages."""
import re, threading, time

from ..errors import ApiError, IntegrationError
from ..integrations.rcon import RconClient
from ..integrations.sm_files import persist_cvars
from ..integrations.srcds import parse_status
from ..settings import Paths
from ..store.audit import AuditLog
from .game_modes import GameModes

PRESETS = ('auto', 'te8', 'te12', 'te16')
CUSTOM_VALUES = re.compile(r'\bSI_CUSTOM=(\d+),(\d+),(\d+)\b')
DIFFICULTIES = ('easy', 'normal', 'hard', 'impossible')
DAMAGE_CVARS = {
    'ff':   ['survivor_friendly_fire_factor_' + d for d in ('easy', 'normal', 'hard', 'expert')],
    'burn': ['survivor_burn_factor_' + d          for d in ('easy', 'normal', 'hard', 'expert')],
}
MAP_NAME = re.compile(r'^[a-z0-9_]+$')


def quote_arg(s: str) -> str:
    """One double-quoted srcds command argument (embedded quotes are dropped: srcds has no escaping)."""
    return '"' + str(s).replace('"', '') + '"'


class GameService:
    def __init__(self, paths: Paths, rcon: RconClient, audit: AuditLog, flags_ttl=15):
        self.paths, self.rcon, self.audit, self.flags_ttl = paths, rcon, audit, flags_ttl
        self.modes = GameModes(rcon, audit, paths.server_cfg)
        self.preset_guard = lambda name, count=None: None
        self._preset_lock = threading.Lock()
        # 15 s cache cuts RCON churn and, crucially, keeps last-good values so one flaky RCON call doesn't blank the tiles
        self._flags = {'t': 0, 'preset': '', 'whitelist': None, 'difficulty': '', 'ff': None, 'burn': None}

    def players(self):
        """-> (human rows, summary counts, raw status text)"""
        if not self.paths.server_cfg.is_file():
            return [], {'humans': 0, 'bots': 0, 'max': 0, 'map': ''}, '游戏尚未安装'
        out = self.rcon.run('status'); rows, summary = parse_status(out); return rows, summary, out

    def invalidate_flags(self):
        self._flags['t'] = 0

    def flags(self, online: bool, features: dict) -> dict:
        g = self._flags
        if online and time.time() - g['t'] >= self.flags_ttl:
            if features.get('preset'):
                try:
                    output = self.rcon.run('sm_preset')
                    m = re.search(r'当前: (\w+)', output)
                    if m:
                        limit = re.search(r'\bSI_CAP=(\d+)\b', output)
                        custom = CUSTOM_VALUES.search(output) if m[1] == 'custom' else None
                        g.update(preset=m[1], preset_limit=int(limit[1]) if limit else None,
                                 preset_custom=dict(zip(('count', 'spawn_min', 'spawn_max'), map(int, custom.groups()))) if custom else None)
                except Exception: pass
            if features.get('whitelist'):
                try:
                    w = re.search(r'"sm_whitelist_enable"[^"]*"(\d)"', self.rcon.run('sm_cvar sm_whitelist_enable'))
                    if w: g['whitelist'] = (w.group(1) == '1')
                except Exception: pass
            try:
                dd = re.search(r'"z_difficulty" = "(\w+)"', self.rcon.run('z_difficulty'))
                if dd: g['difficulty'] = dd.group(1).lower()
            except Exception: pass
            # damage factors: set_damage keeps all four difficulty variants equal, so the expert one is representative
            for key, cv in (('ff', 'survivor_friendly_fire_factor_expert'), ('burn', 'survivor_burn_factor_expert')):
                try:
                    m = re.search(r'"%s" = "([0-9.]+)"' % cv, self.rcon.run(cv))
                    if m: g[key] = float(m.group(1))
                except Exception: pass
            g['t'] = time.time()
        return {k: g.get(k) for k in ('preset', 'preset_limit', 'preset_custom', 'whitelist', 'difficulty', 'ff', 'burn')}

    # ---- actions ----
    def run_command(self, cmd: str, actor: str) -> str:
        cmd = cmd.strip()
        if not cmd: raise ApiError(400, 'empty')
        self.audit.add(actor, 'rcon', cmd)
        return self.rcon.run(cmd)

    def set_preset(self, name: str, actor: str) -> str:
        if name not in PRESETS: raise ApiError(400, 'bad preset')
        with self._preset_lock:
            self.preset_guard(name)
            out = self.rcon.run('sm_preset ' + name)
            self.invalidate_flags()
            if 'SI_ERROR=' in out:
                raise ApiError(502, '特感预设未能保存或应用，请检查 SI Preset 插件和写入权限')
            self.audit.add(actor, 'game.preset', name)
            return out

    def set_custom_preset(self, count: int, low: int, high: int, actor: str):
        if not (0 <= count <= 18 and 1 <= low <= high <= 180):
            raise ApiError(400, '请检查特感上限和刷新间隔，最短间隔不能大于最长间隔')
        with self._preset_lock:
            self.preset_guard('custom', count)
            command = f'custom {count} {low} {high}'
            try:
                reply = self.rcon.run('sm_preset ' + command)
                if 'SI_ERROR=capacity' in reply:
                    raise ApiError(409, '当前服务器可用槽位不足，请降低特感上限')
                if 'SI_ERROR=' in reply:
                    raise ApiError(502, 'SI Preset 未能应用预设，请检查特感数据文件和写入权限')
                if 'SI_SAVED' not in reply:
                    raise ApiError(502, '未收到保存确认，请检查是否已更新 SI Preset 插件')
                current = self.rcon.run('sm_preset')
                values = CUSTOM_VALUES.search(current)
                if not values or '当前: custom' not in current or tuple(map(int, values.groups())) != (count, low, high):
                    raise ApiError(502, '特感预设回读不一致，请刷新核对')
            except IntegrationError as exc:
                raise ApiError(502, '无法确认特感预设，请检查游戏连接并刷新核对') from exc
            finally:
                self.invalidate_flags()
            self.audit.add(actor, 'game.preset', command)
            # A hibernating game can still report the previous settings even after
            # SI Preset has saved and selected the new file. Never repeat the write.
            try:
                runtime = self.rcon.run('sm_config')
            except IntegrationError:
                return None
            actual = dict(re.findall(
                r'(?m)^[ \t]*(max_specials|spawn_time_min|spawn_time_max):[ \t]*(\d+(?:\.\d+)?)(?=\s|$)',
                runtime))
            if len(actual) != 3:
                return None
            return (float(actual['max_specials']), float(actual['spawn_time_min']),
                    float(actual['spawn_time_max'])) == (count, low, high)

    def set_difficulty(self, level: str, actor: str) -> str:
        if level not in DIFFICULTIES: raise ApiError(400, 'bad difficulty')
        cap = level.capitalize()
        try: self.rcon.run('l4d2_force_difficulty ' + cap)   # plugin locks z_difficulty to this; survives map/campaign resets
        except Exception: pass
        out = self.rcon.run('z_difficulty ' + cap); self.invalidate_flags(); self.audit.add(actor, 'game.difficulty', level)
        return out

    def set_damage(self, ff, burn, actor: str):
        """-> (rcon output, persisted to server.cfg?)"""
        pairs = []
        for key, val in (('ff', ff), ('burn', burn)):
            if val is None: continue
            v = max(0.0, min(1.0, float(val)))
            pairs += [(cv, f'{v:g}') for cv in DAMAGE_CVARS[key]]
        if not pairs: raise ApiError(400, 'nothing to set')
        out = '\n'.join(self.rcon.run(f'sm_cvar {n} {v}') for n, v in pairs)
        persisted = True
        try: persist_cvars(self.paths.server_cfg, pairs)
        except Exception as e: persisted = False; out += f'\n(server.cfg not updated: {e})'
        self.invalidate_flags(); self.audit.add(actor, 'game.damage', ' '.join(f'{k}={v}' for k, v in (('ff', ff), ('burn', burn)) if v is not None))
        return out, persisted

    def change_map(self, m: str, actor: str) -> str:
        if not MAP_NAME.match(m): raise ApiError(400, 'bad map name')
        self.audit.add(actor, 'game.map', m)
        return self.rcon.run('changelevel ' + m)

    def give_points(self, target, amount: int, actor: str) -> str:
        tgt = str(target or '@all').strip() or '@all'
        tgt = tgt if tgt.startswith('@') or tgt.startswith('#') else quote_arg(tgt)
        self.audit.add(actor, 'game.points', f'{tgt} {amount}')
        return self.rcon.run(f'sm_givepoints {tgt} {int(amount)}')

    def kick(self, userid: int, reason: str, actor: str) -> str:
        self.audit.add(actor, 'game.kick', f'#{userid} {reason}')
        return self.rcon.run(f'kickid {int(userid)} {quote_arg(reason)}')
