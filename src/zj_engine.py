# -*- coding: utf-8 -*-
"""进阶功能引擎（进程内直调）

功能实现来自「不问凡尘修改器-铁胆龟龟侠制作」的 backend（纯标准库 Python，
IL2CPP 反射 + 远程 shellcode 代码洞），本文件只做一层封装：

  connect()   找进程 + 校验接口 + 解析当前存档的主控角色与背包
  command()   执行一个功能（内部自动读回校验，未通过会抛异常）
  read()      读当前值
  inventory() / npcs() / artifact_details() / npc_details()

所有调用都必须串行（backend 有全局状态），调用方自己加锁。
"""
import os
import pathlib
import sys
import threading
import traceback

_LOCK = threading.RLock()


def _find_backend():
    """定位 backend 目录。打包成 onefile 后 __file__ 可能指向 .pyc 或 __pycache__，
    所以按几个候选路径依次探测，取第一个含 features.json 的。"""
    cands = []
    here = os.path.dirname(os.path.abspath(__file__))
    cands.append(os.path.join(here, 'zj'))
    cands.append(os.path.join(os.path.dirname(here), 'zj'))
    meipass = getattr(sys, '_MEIPASS', '')
    if meipass:
        cands.append(os.path.join(meipass, 'zj'))
    cands.append(os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), 'zj'))
    for c in cands:
        try:
            if os.path.isfile(os.path.join(c, 'features.json')):
                return c
        except Exception:
            continue
    return cands[0] if cands else 'zj'


_BACKEND_DIR = _find_backend()
_loaded = False
_state = {'pid': 0, 'game': {}, 'connected': False}
_ticker = {'thread': None, 'stop': threading.Event(), 'err': '', 'beats': 0}
_last_error = ''


def _ensure_path():
    global _loaded
    if _BACKEND_DIR not in sys.path:
        sys.path.insert(0, _BACKEND_DIR)
    if _loaded:
        return
    # backend 的模块名很通用（catalog/service/...），单独占一个前缀命名空间，
    # 避免和主程序的同名模块打架
    _loaded = True


def backend_dir():
    return _BACKEND_DIR


def is_connected():
    return bool(_state['connected'] and _state['pid'])


def game_info():
    return dict(_state['game'] or {})


def pid():
    return _state['pid']


def clean_trace(exc):
    tb = ''.join(traceback.format_exception_only(type(exc), exc)).strip()
    return tb.replace('RuntimeError: ', '') if tb.startswith('RuntimeError:') else tb


# ---------------- 连接 ----------------

def connect(progress=None):
    """连接游戏。返回 (ok, 信息文本)。"""
    global _last_error
    with _LOCK:
        _ensure_path()
        _state['connected'] = False
        _state['pid'] = 0
        try:
            from discovery import discover_game
            from connection import ensure_reports
            from readonly_runtime import RuntimeReader
            from runtime_probe import build_check

            if progress:
                progress('正在查找游戏进程…')
            hit = discover_game()
            cand = hit['pid']
            if progress:
                progress('正在校验游戏接口…')
            # build_check 用 pathlib 的 / 运算符拼路径，必须传 Path 不能传 str
            hit['compatibility'] = build_check(pathlib.Path(_BACKEND_DIR), cand)

            def on_progress(msg):
                if progress:
                    progress(msg)

            conn = ensure_reports(cand, on_progress)
            if not conn.get('player_and_bag_resolved'):
                raise RuntimeError(
                    '进程能读，但还没解析到当前存档的角色和背包'
                    '（阶段：%s）。进存档后重试。' % conn.get('resolution_stage'))

            reader = RuntimeReader(cand)
            try:
                name = reader.string(reader.reference(reader.objects['player'], 'playerName'))
            finally:
                reader.close()
            hit['player_name'] = name
            _state['pid'] = cand
            _state['game'] = hit
            _state['connected'] = True
            _last_error = ''
            start_ticker()
            return True, '已连接 %s（PID %d）' % (name or '角色', cand)
        except Exception as e:
            _last_error = clean_trace(e)
            return False, _last_error


def disconnect():
    with _LOCK:
        try:
            from feature_locks import close
            from live_time import close_all as r_time
            from live_steal import close_all as r_steal
            from combat_switches import close_all as r_combat
            from revision_hooks import close_all as r_npc
            from gain_hooks import close_all as r_gain
            from exploration_gain import close_all as r_exp
            from persistent_transport import close_all as r_port
            for fn in (close, r_time, r_steal, r_combat, r_npc, r_gain, r_exp, r_port):
                try:
                    fn()
                except Exception:
                    pass
        finally:
            stop_ticker()
            _polling_on.clear()
            _state['connected'] = False
            _state['pid'] = 0


# ---------------- 常驻功能心跳 ----------------
# 双修/炼丹/炼器/自动学功法这几项是「轮询式」开关：configure() 只登记状态，
# 真正干活靠 feature_locks.tick() 每轮去游戏里看有没有待结算的会话。
# 主程序不跑 engine 的事件循环，所以这里自己起一个心跳线程。

TICK_INTERVAL = 1.5
_TICK_LOCK = threading.RLock()
# 只有这些「轮询式」开关被打开时才需要跑心跳，平时零开销
_POLLING = {'basic.complete_dual', 'basic.complete_pill',
            'basic.complete_artifact', 'basic.learn_inventory',
            'basic.gift_max_intimacy', 'basic.infinite_exploration_exp',
            'basic.infinite_health', 'basic.infinite_stamina',
            'basic.infinite_mana', 'basic.interaction_uses',
            'basic.harvest_no_cooldown', 'basic.freeze_world_time'}
_polling_on = set()


def _tick_once():
    if not is_connected() or not _polling_on:
        return
    # 心跳用独立锁，不跟用户操作抢：一轮 tick 要 1~3 秒，共用锁会让按钮卡住
    if not _TICK_LOCK.acquire(blocking=False):
        return
    try:
        from feature_locks import tick
        tick(_state['pid'])
        _ticker['beats'] += 1
        _ticker['err'] = ''
    except Exception as e:
        _ticker['err'] = clean_trace(e)
    finally:
        _TICK_LOCK.release()


def _tick_loop():
    while not _ticker['stop'].is_set():
        try:
            _tick_once()
        except Exception:
            pass
        _ticker['stop'].wait(TICK_INTERVAL)


def start_ticker():
    th = _ticker.get('thread')
    if th is not None and th.is_alive():
        return
    _ticker['stop'].clear()
    th = threading.Thread(target=_tick_loop, daemon=True, name='zj-tick')
    _ticker['thread'] = th
    th.start()


def stop_ticker():
    _ticker['stop'].set()
    _ticker['beats'] = 0
    _ticker['err'] = ''


def ticker_status():
    th = _ticker.get('thread')
    return {'alive': bool(th and th.is_alive()), 'beats': _ticker['beats'],
            'error': _ticker['err']}


# ---------------- 功能清单 ----------------

def features():
    """返回 [(id, 名称, 参数schema, 是否可执行)]"""
    with _LOCK:
        _ensure_path()
        import json
        from live_core import SUPPORTED
        path = os.path.join(_BACKEND_DIR, 'features.json')
        raw = json.loads(open(path, encoding='utf-8').read())
        out = []
        for f in raw:
            fid = f['id']
            ok = (fid == 'items.add') or (fid in SUPPORTED)
            out.append((fid, f.get('name', fid), f.get('parameters') or {}, ok))
        return out


def catalog_table(name):
    with _LOCK:
        _ensure_path()
        from catalog import Catalog
        return Catalog().table(name)


def item_catalog():
    """物品目录（给物品页用）：[{id,name,bag,type,stack_limit}]"""
    with _LOCK:
        _ensure_path()
        from catalog import Catalog
        c = Catalog()
        rows = []
        for it in c.search(include_hidden=True):
            if it.get('ea_placeholder'):
                continue
            rows.append({'id': it['id'], 'name': it['name'], 'bag': it['bag'],
                         'type': it['type'], 'stack_limit': it.get('stack_limit') or 9999})
        return rows


def attribute_catalog():
    """属性列表（给人物属性页下拉用）"""
    with _LOCK:
        _ensure_path()
        from catalog import Catalog
        from catalog import localize
        c = Catalog()
        out = []
        for row in c.table('tbattribute'):
            out.append({'id': row['id'],
                        'name': localize(row.get('name', row.get('attributeName', row['id'])))})
        return out


# ---------------- 执行 ----------------

def command(feature, **params):
    """执行一个功能。返回 (ok, 结果或错误文本)。"""
    global _last_error
    with _LOCK:
        _ensure_path()
        if not is_connected():
            return False, '还没连接游戏'
        try:
            from live_core import execute_core
            from live_items import add_item
            if feature == 'items.add':
                r = add_item(_state['pid'], **params)
            else:
                r = execute_core(_state['pid'], feature, params)
            if not r.get('verified'):
                msg = r.get('error') or '本次修改没有得到游戏读回确认，请不要重复提交'
                _last_error = msg
                return False, msg
            # 记住哪些轮询开关被打开了，心跳只在非空时跑
            if feature in _POLLING:
                if params.get('enabled'):
                    _polling_on.add(feature)
                else:
                    _polling_on.discard(feature)
            _last_error = ''
            return True, r
        except Exception as e:
            _last_error = clean_trace(e)
            return False, _last_error


def command_async(feature, done, **params):
    """后台线程执行，done(ok, result) 在调用线程外回调"""
    def run():
        ok, r = command(feature, **params)
        try:
            done(ok, r)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


def read(feature, **params):
    with _LOCK:
        _ensure_path()
        if not is_connected():
            return None, '还没连接游戏'
        try:
            from live_core import CoreSession
            s = CoreSession(_state['pid'])
            try:
                return s.read(feature, params), ''
            finally:
                s.close()
        except Exception as e:
            return None, clean_trace(e)


def inventory():
    with _LOCK:
        _ensure_path()
        if not is_connected():
            return None, '还没连接游戏'
        try:
            from readonly_runtime import RuntimeReader
            rd = RuntimeReader(_state['pid'])
            try:
                return rd.inventory(), ''
            finally:
                rd.close()
        except Exception as e:
            return None, clean_trace(e)


def npcs():
    with _LOCK:
        _ensure_path()
        if not is_connected():
            return None, '还没连接游戏'
        try:
            from readonly_runtime import RuntimeReader
            from npc_reader import npc_instances
            rd = RuntimeReader(_state['pid'])
            try:
                return npc_instances(rd, brief=True), ''
            finally:
                rd.close()
        except Exception as e:
            return None, clean_trace(e)


def npc_details(npc_eid):
    with _LOCK:
        _ensure_path()
        if not is_connected():
            return None, '还没连接游戏'
        try:
            from live_core import CoreSession
            from npc_details import details
            s = CoreSession(_state['pid'])
            try:
                return details(s, npc_eid), ''
            finally:
                s.close()
        except Exception as e:
            return None, clean_trace(e)


def npc_attribute_update(npc_eid, attribute_id, value):
    with _LOCK:
        _ensure_path()
        if not is_connected():
            return False, '还没连接游戏'
        try:
            from live_core import CoreSession
            from npc_attribute_hook import apply
            s = CoreSession(_state['pid'])
            try:
                r = apply(s, {'npc_eid': npc_eid, 'attribute_id': attribute_id, 'value': value})
                if not r.get('verified'):
                    return False, 'NPC 属性未通过读回确认'
                return True, r
            finally:
                s.close()
        except Exception as e:
            return False, clean_trace(e)


def artifact_details(uid):
    with _LOCK:
        _ensure_path()
        if not is_connected():
            return None, '还没连接游戏'
        try:
            from live_core import CoreSession
            from live_artifacts import details
            s = CoreSession(_state['pid'])
            try:
                return details(s, uid), ''
            finally:
                s.close()
        except Exception as e:
            return None, clean_trace(e)


def artifact_update(**params):
    with _LOCK:
        _ensure_path()
        if not is_connected():
            return False, '还没连接游戏'
        try:
            from live_core import CoreSession
            from live_artifacts import replace
            s = CoreSession(_state['pid'])
            try:
                r = replace(s, params)
                if not r.get('verified'):
                    return False, '法宝编辑未通过读回确认，请勿重复提交'
                return True, r
            finally:
                s.close()
        except Exception as e:
            return False, clean_trace(e)


def artifact_passives():
    """法宝词条池（下拉用）"""
    with _LOCK:
        _ensure_path()
        from catalog import Catalog, localize
        c = Catalog()
        out = []
        for row in c.table('tbalchemyartifactaffixpool'):
            remark = row.get('remark', '')
            if '待程序支持' in remark or '待启用' in remark:
                continue
            out.append({'id': row['id'],
                        'name': '%s · %s' % (row['id'], localize(row['desc'])),
                        'desc': localize(row['desc'])})
        return out


def npc_skills():
    with _LOCK:
        _ensure_path()
        from catalog import Catalog
        from npc_details import skill_catalog
        return skill_catalog(Catalog())


def reputation_targets():
    with _LOCK:
        _ensure_path()
        from catalog import Catalog
        from live_reputation import targets
        return targets(Catalog())
