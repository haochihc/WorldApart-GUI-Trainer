# -*- coding: utf-8 -*-
"""背包物品数量工具（纯 ctypes）

数据结构（dump.cs TypeDefIndex 9914 BagItemBase）：
  +0x00 klass
  +0x10 ItemId   (int)
  +0x14 Count    (int)   ← 数量
  +0x28 Uid      (long)
物品对象在内存里连续排列（间隔 0x40），uid 从 1 递增。
灵石 = itemId 50000, uid 1（货币类，别乱改太离谱也行）。

流程：先用 itemId=50000 + uid==1 定位灵石对象 → 读它的 klass →
再用这个 klass 扫出所有同类物品（比按 count 值扫干净得多）。

实测：改 BagItem.Count 后背包界面**会刷新**（有几秒延迟 / 重开背包必刷新）。
"""
import ctypes
import struct
from ctypes import wintypes

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
k32.OpenProcess.restype = ctypes.c_void_p
k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k32.ReadProcessMemory.restype = wintypes.BOOL
k32.ReadProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.WriteProcessMemory.restype = wintypes.BOOL
k32.WriteProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                   ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.VirtualQueryEx.restype = ctypes.c_size_t
k32.VirtualQueryEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                               ctypes.c_size_t]

PROCESS_ALL = 0x1F0FFF
MEM_COMMIT = 0x1000
MEM_PRIVATE = 0x20000
RW = (0x04, 0x08, 0x40, 0x80)
LINGSHI_ITEMID = 50000
OBJ_STRIDE = 0x40


class MBI(ctypes.Structure):
    _fields_ = [('BaseAddress', ctypes.c_void_p), ('AllocationBase', ctypes.c_void_p),
                ('AllocationProtect', wintypes.DWORD), ('RegionSize', ctypes.c_size_t),
                ('State', wintypes.DWORD), ('Protect', wintypes.DWORD),
                ('Type', wintypes.DWORD)]


class BagTool:
    def __init__(self, pid):
        self.pid = pid
        self.h = k32.OpenProcess(PROCESS_ALL, False, pid)
        if not self.h:
            raise RuntimeError('OpenProcess 失败 %d' % ctypes.get_last_error())
        self._got = ctypes.c_size_t()
        self.hh = ctypes.c_void_p(self.h)
        self.klass = 0

    # ---------- 基础 ----------
    def read(self, addr, n):
        b = ctypes.create_string_buffer(n)
        ok = k32.ReadProcessMemory(self.hh, ctypes.c_void_p(addr), b, n,
                                   ctypes.byref(self._got))
        return b.raw[:self._got.value] if ok else None

    def write(self, addr, data):
        return bool(k32.WriteProcessMemory(self.hh, ctypes.c_void_p(addr), data,
                                           len(data), ctypes.byref(self._got)))

    def _scan(self, needle, max_hits=200, progress=None):
        hits = []
        addr = 0
        chunk = 4 << 20
        scanned = 0
        while addr < 0x7FFFFFFF0000:
            mbi = MBI()
            if not k32.VirtualQueryEx(self.hh, ctypes.c_void_p(addr),
                                      ctypes.byref(mbi), ctypes.sizeof(mbi)):
                break
            base = mbi.BaseAddress or 0
            size = mbi.RegionSize or 0
            if (mbi.State == MEM_COMMIT and mbi.Type == MEM_PRIVATE
                    and mbi.Protect in RW and size >= 8):
                off = 0
                while off < size:
                    n = min(chunk, size - off)
                    data = self.read(base + off, n)
                    if data:
                        scanned += len(data)
                        st = 0
                        while True:
                            i = data.find(needle, st)
                            if i < 0:
                                break
                            a = base + off + i
                            if a % 4 == 0:
                                hits.append(a)
                                if len(hits) >= max_hits:
                                    return hits, scanned
                            st = i + 1
                    off += n
            addr = base + size if size else addr + 0x1000
            if progress:
                progress(scanned)
        return hits, scanned

    # ---------- 定位 ----------
    def _klass_ok(self, klass):
        """klass 指向的内存必须可读（不强求头 8 字节一定是 Image*）"""
        if not (0x10000000 < klass < 0x7FFFFFFFFFFF):
            return False
        kb = self.read(klass, 8)
        if not kb:
            return False
        img = struct.unpack('<Q', kb)[0]
        return img > 0x10000

    def _probe(self, item_id, need_uid=None, min_cnt=0):
        """扫 itemId，按 BagItem 结构校验，返回 (klass, 命中数)"""
        hits, _ = self._scan(struct.pack('<i', item_id), max_hits=200000)
        found = []
        for a in hits:
            obj = a - 0x10
            raw = self.read(obj, 0x30)
            if not raw or len(raw) < 0x30:
                continue
            itemid = struct.unpack('<i', raw[0x10:0x14])[0]
            cnt = struct.unpack('<i', raw[0x14:0x18])[0]
            uid = struct.unpack('<q', raw[0x28:0x30])[0]
            klass = struct.unpack('<Q', raw[0:8])[0]
            if itemid != item_id:
                continue
            if not (min_cnt <= cnt <= 999_999_999):
                continue
            if not (0 <= uid <= 99_999):
                continue
            if need_uid is not None and uid != need_uid:
                continue
            if not self._klass_ok(klass):
                continue
            found.append((klass, obj, itemid, cnt, uid))
        return found

    def _count_by_klass(self, klass):
        """扫这个 klass 能匹配到几个合法 BagItem"""
        hits, _ = self._scan(struct.pack('<Q', klass), max_hits=800)
        good = 0
        for a in hits:
            raw = self.read(a, 0x30)
            if not raw or len(raw) < 0x30:
                continue
            itemid = struct.unpack('<i', raw[0x10:0x14])[0]
            cnt = struct.unpack('<i', raw[0x14:0x18])[0]
            uid = struct.unpack('<q', raw[0x28:0x30])[0]
            if 1 <= itemid <= 500000 and 0 <= cnt <= 9_000_000 and 1 <= uid <= 99999:
                good += 1
        return good

    def find_klass(self):
        """定位 BagItem 的 klass。
        先用灵石(itemId 50000, uid 小)当锚点收集候选 klass，
        再用「这个 klass 能扫出 >=2 个合法物品」验证，避免撞上配置表里的同名数值。"""
        cands = []
        for need in (1, None):
            found = self._probe(LINGSHI_ITEMID, need_uid=need, min_cnt=1)
            for f in found:
                if f[0] not in cands:
                    cands.append(f[0])
            if cands:
                break
        if not cands:
            for item_id in (100000, 100010, 100020, 100011, 100030):
                found = self._probe(item_id, min_cnt=1)
                for f in found:
                    if f[0] not in cands:
                        cands.append(f[0])
                if cands:
                    break
        for k in cands[:3]:
            if self._count_by_klass(k) >= 2:
                self.klass = k
                return k
        return 0

    def list_items(self):
        """返回 [(uid, obj, itemId, count)]"""
        if not self.klass and not self.find_klass():
            raise RuntimeError('找不到背包锚点：需先进存档，且背包里至少有灵石/材料这类堆叠物品')
        hits, _ = self._scan(struct.pack('<Q', self.klass), max_hits=600)
        rows = []
        for a in hits:
            raw = self.read(a, 0x30)
            if not raw or len(raw) < 0x30:
                continue
            itemid = struct.unpack('<i', raw[0x10:0x14])[0]
            cnt = struct.unpack('<i', raw[0x14:0x18])[0]
            uid = struct.unpack('<q', raw[0x28:0x30])[0]
            if 1 <= itemid <= 500000 and 0 <= cnt <= 9_000_000 and uid > 0:
                rows.append((uid, a, itemid, cnt))
        rows.sort()
        return rows

    # ---------- 写入 ----------
    def set_all_counts(self, target, only_stackable=True, max_uid=0):
        """把所有物品数量抬到 target。
        only_stackable=True 时只动 count>=2 的（数量为 1 的可能是唯一装备/任务品）。
        返回 (改动数, 跳过数)"""
        rows = self.list_items()
        changed = skipped = 0
        for uid, obj, itemid, cnt in rows:
            if max_uid and uid > max_uid:
                continue
            if cnt >= target:
                skipped += 1
                continue
            if only_stackable and cnt <= 1:
                skipped += 1
                continue
            if self.write(obj + 0x14, struct.pack('<i', target)):
                changed += 1
            else:
                skipped += 1
        return changed, skipped


    # ---------- 修为 ----------
    CULT_LAYER = 0x70      # CurrentLayerId
    CULT_EXP = 0x74        # _CultivateExp
    CULT_RESERVE = 0x84    # CultivateReserveExp

    def find_combat_models(self, cur_exp):
        """按「当前修为值 + CombatModel 结构特征」找候选实例。
        特征：+0x28/+0x30/+0x38/+0x48/+0x50 五个容器指针里至少 3 个指向合法内存，
              +0x70(层ID) 在 1..1000，+0x74 == cur_exp。"""
        hits, _ = self._scan(struct.pack('<i', int(cur_exp)), max_hits=200000)

        def legal(p):
            return 0x10000000 < p < 0x7FFFFFFFFFFF

        out = []
        for a in hits:
            obj = a - self.CULT_EXP
            raw = self.read(obj, 0xA0)
            if not raw or len(raw) < 0xA0:
                continue
            exp = struct.unpack('<i', raw[0x74:0x78])[0]
            if exp != cur_exp:
                continue
            layer = struct.unpack('<i', raw[0x70:0x74])[0]
            if not (1 <= layer <= 1000):
                continue
            ptrs = [struct.unpack('<Q', raw[o:o + 8])[0]
                    for o in (0x28, 0x30, 0x38, 0x48, 0x50)]
            if sum(1 for p in ptrs if legal(p)) < 3:
                continue
            out.append((obj, layer, exp))
        out.sort(key=lambda r: r[0])
        return out

    def set_cultivate(self, cur_exp, target):
        """把当前修为等于 cur_exp 的所有 CombatModel 的修为改成 target。
        改数据层会触发游戏自己的升级流程（一次性，不会循环）。"""
        rows = self.find_combat_models(cur_exp)
        ok = 0
        for obj, layer, exp in rows:
            if self.write(obj + self.CULT_EXP, struct.pack('<i', int(target))):
                ok += 1
        return len(rows), ok

    def set_one(self, itemid, target):
        rows = self.list_items()
        n = 0
        for uid, obj, iid, cnt in rows:
            if iid == itemid:
                if self.write(obj + 0x14, struct.pack('<i', target)):
                    n += 1
        return n
