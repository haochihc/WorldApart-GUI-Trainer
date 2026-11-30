# -*- coding: utf-8 -*-
"""直接连 WABridge 的命名管道，等于点原版修改器的按钮

协议（全部从 UGM.Hub.Protocol.dll 的字符串表逆出，索引见 strtable.json）：

  管道名  Zhujidan_world-apart_v1_<游戏PID>
  帧格式  int32 长度（小端） + UTF-8 JSON，单帧上限 4MB
  认证    HMAC-SHA256(key = Xor({225,74,...},165,13), "gameId|pid|clientNonce|ts")

  hello          握手，带 clientNonce / ts / auth / pid / protocol / gameId
                 服务端回 serverAuth，要反向校验
  set_feature    {"featureId": "wa.invincible", "enabled": true}
  apply_feature  {"featureId": "wa.add_exp", "value": 10000}
  add_item       {"itemId": 50000, "count": 99999}
  list_entities / update_entity / mutate_entity_tag / catalog / capabilities

前提：**必须由原版修改器先连上游戏**，是它把 WABridge.dll 注入进去、
在游戏进程里创建这个管道服务端的。我们只是连上去发命令。
"""
import hashlib
import hmac
import json
import os
import struct
import sys
import time
import uuid

# 管道认证密钥：Xor({225,74,155,...}, 165, 13)
_RAW = bytes([225, 74, 155, 34, 125, 200, 21, 111, 51, 142,
              164, 81, 217, 7, 178, 100, 76, 243, 24, 149,
              46, 122, 193, 59, 134, 13, 89, 231, 66, 169,
              31, 104])
PIPE_KEY = bytes(((b ^ (165 + i * 13)) & 0xFF) for i, b in enumerate(_RAW))

PREFIX = 'Zhujidan'
GAME_ID = 'world-apart'
PROTOCOL = 1
MAX_FRAME = 4 * 1024 * 1024


def pipe_name(pid):
    return '%s_%s_v1_%d' % (PREFIX, GAME_ID, pid)


def auth_hex(payload):
    return hmac.new(PIPE_KEY, payload.encode('utf-8'), hashlib.sha256).hexdigest()


def _read_exact(f, n):
    buf = b''
    while len(buf) < n:
        chunk = f.read(n - len(buf))
        if not chunk:
            raise IOError('管道已关闭')
        buf += chunk
    return buf


def _write_frame(f, obj):
    data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
    if not (0 < len(data) <= MAX_FRAME):
        raise ValueError('帧长度非法: %d' % len(data))
    f.write(struct.pack('<i', len(data)))
    f.write(data)
    f.flush()


def _read_frame(f):
    n = struct.unpack('<i', _read_exact(f, 4))[0]
    if not (0 < n <= MAX_FRAME):
        raise ValueError('响应长度非法: %d' % n)
    return json.loads(_read_exact(f, n).decode('utf-8'))


class Bridge:
    def __init__(self, game_pid, timeout=1.5):
        self.game_pid = game_pid
        self.name = pipe_name(game_pid)
        self.path = r'\\.\pipe\%s' % self.name
        self.session = str(uuid.uuid4())
        self.f = None
        self.timeout = timeout

    def connect(self):
        deadline = time.time() + self.timeout
        last = None
        while time.time() < deadline:
            try:
                self.f = open(self.path, 'r+b', buffering=0)
                break
            except Exception as e:
                last = e
                time.sleep(0.15)
        if self.f is None:
            raise IOError('连不上管道 %s：%s' % (self.name, last))
        # hello 握手
        nonce = uuid.uuid4().hex
        ts = int(time.time())
        payload = '%s|%d|%s|%d' % (GAME_ID, self.game_pid, nonce, ts)
        _write_frame(self.f, {
            'command': 'hello',
            'clientNonce': nonce,
            'ts': ts,
            'auth': auth_hex(payload),
            'pid': self.game_pid,
            'protocol': PROTOCOL,
            'gameId': GAME_ID,
        })
        resp = _read_frame(self.f)
        if not resp.get('ok'):
            raise IOError('握手被拒: %s' % resp.get('message'))
        srv = resp.get('serverAuth') or ''
        want = auth_hex('srv|%s|%d|%s' % (GAME_ID, self.game_pid, nonce))
        if srv and srv.lower() != want.lower():
            raise IOError('服务端签名不符，可能连到了别的进程')
        self.session = resp.get('session') or self.session
        return resp

    def request(self, command, **kw):
        if not self.f:
            raise IOError('还没连接')
        rid = str(uuid.uuid4())
        body = {'command': command, 'requestId': rid,
                'session': self.session, 'clientPid': os.getpid()}
        body.update(kw)
        _write_frame(self.f, body)
        resp = _read_frame(self.f)
        if resp.get('requestId') not in (None, rid):
            raise IOError('响应请求号不匹配')
        return resp

    # ---------- 高层 ----------
    def set_toggle(self, feature_id, enabled, value=None):
        kw = {'featureId': feature_id, 'enabled': bool(enabled)}
        if value is not None:
            kw['value'] = value
        return self.request('set_feature', **kw)

    def apply(self, feature_id, value=None):
        kw = {'featureId': feature_id}
        if value is not None:
            kw['value'] = value
        return self.request('apply_feature', **kw)

    def add_item(self, item_id, count):
        return self.request('add_item', itemId=int(item_id), count=int(count))

    def close(self):
        try:
            if self.f:
                self.f.close()
        except Exception:
            pass
        self.f = None


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        print('用法: python pipe_client.py <游戏PID> [命令] [参数...]')
        print('  python pipe_client.py 1234 probe')
        print('  python pipe_client.py 1234 toggle wa.invincible on')
        print('  python pipe_client.py 1234 apply wa.add_exp 10000')
        print('  python pipe_client.py 1234 item 50000 99999')
        print('  python pipe_client.py 1234 list')
        sys.exit(1)

    pid = int(sys.argv[1])
    cmd = sys.argv[2] if len(sys.argv) > 2 else 'probe'
    b = Bridge(pid)
    try:
        r = b.connect()
        print('✅ 握手成功 session=%s' % b.session)
        if cmd == 'probe':
            print('  serverAuth 校验通过')
            print('  capabilities:', b.request('capabilities'))
        elif cmd == 'toggle':
            fid = sys.argv[3]
            on = (len(sys.argv) < 5) or sys.argv[4].lower() in ('1', 'on', 'true', '开')
            print(' ', b.set_toggle(fid, on))
        elif cmd == 'apply':
            fid = sys.argv[3]
            val = float(sys.argv[4]) if len(sys.argv) > 4 else None
            print(' ', b.apply(fid, val))
        elif cmd == 'item':
            iid, cnt = int(sys.argv[3]), int(sys.argv[4])
            print(' ', b.add_item(iid, cnt))
        elif cmd == 'list':
            print(' ', b.request('list_entities'))
        elif cmd == 'raw':
            print(' ', b.request(sys.argv[3], **json.loads(sys.argv[4] if len(sys.argv) > 4 else '{}')))
        else:
            print('未知命令', cmd)
    finally:
        b.close()
