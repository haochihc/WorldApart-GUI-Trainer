# -*- coding: utf-8 -*-
"""不问凡尘 · 属性强化注入器（纯 Python，不依赖 CE，被 GUI 直接调用）

原理
----
`AbilityActor : MonoBehaviour` 上挂 `AttributeSet Attributes`（+0x28），
数值存在 `AttributeSet._attributes`（Dictionary<StatType, AttributeValue>，+0x30），
`AttributeValue` 只有两个字段：BaseValue(+0x10) / CurrentValue(+0x14)。

4 个 getter 的形态（Steam build 26909647）：
```
sub rsp,28
xor r8d,r8d
mov edx,<StatType>
call AttributeSet::GetAttribute      ; 0x175E1D0，返回 AttributeValue*
test rax,rax / jz
movss xmm0,[rax+0x14]                ; ← 读 CurrentValue
add rsp,28 / ret
```

关键坑（都实测踩过）
--------------------
1. 绝对不能写 `[rax+0x14]` —— 写真实 AttributeValue 会立刻崩，只能改返回值。
2. **必须在函数入口 hook**：在 `movss xmm0,[rax+0x14]` 处 hook 时，rax 是
   AttributeValue*（没有 owner 字段），拿它去判敌我会读到垃圾指针然后崩。
   入口处 rcx 才是 AttributeSet*，`[rcx+0x10]` = AbilityActor*。
3. **必须区分敌我**：4 个 getter 玩家和怪物共用。不区分就双方数值一样，
   伤害 = 攻击 − 防御 ≈ 0，出现「打怪没伤害、怪打你也没伤害」。
   判据：`AbilityActor.TeamId`（+0x90），`get_IsPlayer()` 就是 `[rcx+0x90]==1`。
4. **必须挂起线程再改代码**：5 字节 jmp 不是原子写，游戏多线程正在执行时会读到
   半条指令直接崩。
5. `cmp [r10+0x90],1` 不能用 disp8 编码（0x90 会被当成 -0x70），必须 disp32。

Hook 点（覆盖 7 字节：sub rsp,28 / xor r8d,r8d）
------------------------------------------------
| 属性      | 函数 RVA  | StatType |
|-----------|-----------|----------|
| Health    | 0x1760230 | 1 |
| MaxHealth | 0x1760530 | 4 |
| Attack    | 0x175FDB0 | 2 |
| Defense   | 0x17600B0 | 3 |
"""
import ctypes
import struct
from ctypes import wintypes

k32 = ctypes.WinDLL('kernel32', use_last_error=True)

PROCESS_ALL = 0x1F0FFF
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_EXECUTE_READWRITE = 0x40
TH32CS_SNAPMODULE = 0x8
TH32CS_SNAPMODULE32 = 0x10
TH32CS_SNAPTHREAD = 0x4
THREAD_SUSPEND_RESUME = 0x0800

k32.OpenProcess.restype = ctypes.c_void_p
k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k32.ReadProcessMemory.restype = wintypes.BOOL
k32.ReadProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.WriteProcessMemory.restype = wintypes.BOOL
k32.WriteProcessMemory.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                   ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.VirtualAllocEx.restype = ctypes.c_void_p
k32.VirtualAllocEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                               wintypes.DWORD, wintypes.DWORD]
k32.VirtualFreeEx.restype = wintypes.BOOL
k32.VirtualFreeEx.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                              wintypes.DWORD]
k32.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
k32.CloseHandle.argtypes = [ctypes.c_void_p]
k32.OpenThread.restype = ctypes.c_void_p
k32.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k32.SuspendThread.argtypes = [ctypes.c_void_p]
k32.ResumeThread.argtypes = [ctypes.c_void_p]
k32.FlushInstructionCache.restype = wintypes.BOOL
k32.FlushInstructionCache.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t]


class MODULEENTRY32(ctypes.Structure):
    _fields_ = [('dwSize', wintypes.DWORD), ('th32ModuleID', wintypes.DWORD),
                ('th32ProcessID', wintypes.DWORD), ('GlblcntUsage', wintypes.DWORD),
                ('ProccntUsage', wintypes.DWORD), ('modBaseAddr', ctypes.c_void_p),
                ('modBaseSize', wintypes.DWORD), ('hModule', ctypes.c_void_p),
                ('szModule', ctypes.c_char * 256), ('szExePath', ctypes.c_char * 260)]


class THREADENTRY32(ctypes.Structure):
    _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD),
                ('th32ThreadID', wintypes.DWORD), ('th32OwnerProcessID', wintypes.DWORD),
                ('tpBasePri', ctypes.c_long), ('tpDeltaPri', ctypes.c_long),
                ('dwFlags', wintypes.DWORD)]


k32.Module32First.argtypes = [ctypes.c_void_p, ctypes.POINTER(MODULEENTRY32)]
k32.Module32Next.argtypes = [ctypes.c_void_p, ctypes.POINTER(MODULEENTRY32)]
k32.Thread32First.argtypes = [ctypes.c_void_p, ctypes.POINTER(THREADENTRY32)]
k32.Thread32Next.argtypes = [ctypes.c_void_p, ctypes.POINTER(THREADENTRY32)]

# (名字, 函数 RVA, StatType, 变量符号)
HOOKS = [
    ('Health',    0x1760230, 1, 'hpSet'),
    ('MaxHealth', 0x1760530, 4, 'mxSet'),
    ('Attack',    0x175FDB0, 2, 'atkSet'),
    ('Defense',   0x17600B0, 3, 'defSet'),
]
GETATTR_RVA = 0x175E1D0          # AttributeSet::GetAttribute(StatType)
ENTRY_ORIG = bytes.fromhex('4883EC284533C0')   # sub rsp,28 ; xor r8d,r8d
ORIG = bytes.fromhex('F30F104014')             # movss xmm0,[rax+0x14]
STUB_STRIDE = 0x100
VAR_BASE = 0x800


def module_base(pid, name=b'GameAssembly.dll'):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if not snap or snap == ctypes.c_void_p(-1).value:
        return 0
    me = MODULEENTRY32()
    me.dwSize = ctypes.sizeof(MODULEENTRY32)
    base = 0
    if k32.Module32First(ctypes.c_void_p(snap), ctypes.byref(me)):
        while True:
            if me.szModule.lower() == name.lower():
                base = me.modBaseAddr or 0
                break
            if not k32.Module32Next(ctypes.c_void_p(snap), ctypes.byref(me)):
                break
    k32.CloseHandle(ctypes.c_void_p(snap))
    return base


def suspend_threads(pid):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
    if not snap or snap == ctypes.c_void_p(-1).value:
        return []
    te = THREADENTRY32()
    te.dwSize = ctypes.sizeof(THREADENTRY32)
    handles = []
    if k32.Thread32First(ctypes.c_void_p(snap), ctypes.byref(te)):
        while True:
            if te.th32OwnerProcessID == pid:
                ht = k32.OpenThread(THREAD_SUSPEND_RESUME, False, te.th32ThreadID)
                if ht:
                    k32.SuspendThread(ctypes.c_void_p(ht))
                    handles.append(ht)
            if not k32.Thread32Next(ctypes.c_void_p(snap), ctypes.byref(te)):
                break
    k32.CloseHandle(ctypes.c_void_p(snap))
    return handles


def resume_threads(handles):
    for ht in handles:
        try:
            k32.ResumeThread(ctypes.c_void_p(ht))
            k32.CloseHandle(ctypes.c_void_p(ht))
        except Exception:
            pass


class Boost:
    # 界面顺序：血量 / 攻击 / 防御 / 血量上限
    # 桩顺序  ：Health / MaxHealth / Attack / Defense
    GUI_TO_STUB = [0, 2, 3, 1]

    def __init__(self, pid):
        self.pid = pid
        self.h = k32.OpenProcess(PROCESS_ALL, False, pid)
        if not self.h:
            raise RuntimeError('OpenProcess 失败 %d' % ctypes.get_last_error())
        self.base = module_base(pid)
        if not self.base:
            raise RuntimeError('找不到 GameAssembly.dll（游戏没进存档？）')
        self.mem = 0
        self.installed = False
        self._detect_installed()

    # ---------- 基础读写 ----------
    def read(self, addr, n):
        buf = ctypes.create_string_buffer(n)
        got = ctypes.c_size_t()
        ok = k32.ReadProcessMemory(ctypes.c_void_p(self.h), ctypes.c_void_p(addr),
                                   buf, n, ctypes.byref(got))
        return buf.raw[:got.value] if ok else None

    def write(self, addr, data):
        got = ctypes.c_size_t()
        return bool(k32.WriteProcessMemory(ctypes.c_void_p(self.h),
                                           ctypes.c_void_p(addr), data, len(data),
                                           ctypes.byref(got)))

    # ---------- 桩代码 ----------
    @staticmethod
    def _build_code(base, stat_type, var_addr, ret_to_entry, stub_addr):
        """入口桩：rcx = AttributeSet*，只对 TeamId==1（玩家）生效"""
        code = bytearray()
        code += bytes.fromhex('4C8B5110')                  # mov r10,[rcx+0x10] _owner
        code += bytes.fromhex('4D85D2')                    # test r10,r10
        jz_pos = len(code)
        code += b'\x74\x00'                                 # jz  normal
        code += bytes.fromhex('4183BA9000000001')          # cmp dword [r10+0x90],1
        jne_pos = len(code)
        code += b'\x75\x00'                                 # jne normal
        # ---- 玩家分支：完整重放 ----
        code += bytes.fromhex('4883EC28')                  # sub rsp,0x28
        code += bytes.fromhex('4533C0')                    # xor r8d,r8d
        code += b'\xBA' + struct.pack('<I', stat_type)     # mov edx,stat
        code += b'\x48\xB8' + struct.pack('<Q', base + GETATTR_RVA)  # mov rax,GetAttr
        code += bytes.fromhex('FFD0')                      # call rax
        code += bytes.fromhex('4885C0')                    # test rax,rax
        jz2_pos = len(code)
        code += b'\x74\x00'                                 # jz  done
        code += ORIG                                       # movss xmm0,[rax+14]
        code += b'\x49\xBB' + struct.pack('<Q', var_addr)  # mov r11,var
        code += bytes.fromhex('F3410F100B')                # movss xmm1,[r11]
        code += bytes.fromhex('0F57D2')                    # xorps xmm2,xmm2
        code += bytes.fromhex('0F2ECA')                    # ucomiss xmm1,xmm2
        jbe_pos = len(code)
        code += b'\x76\x00'                                 # jbe done
        code += bytes.fromhex('F30F10C1')                  # movss xmm0,xmm1
        done_pos = len(code)
        code += bytes.fromhex('4883C428')                  # add rsp,0x28
        code += b'\xC3'                                    # ret
        # ---- 非玩家：走原路径 ----
        normal_pos = len(code)
        code += bytes.fromhex('4883EC28')                  # sub rsp,0x28
        code += bytes.fromhex('4533C0')                    # xor r8d,r8d
        jmp_at = stub_addr + len(code)
        rel = (base + ret_to_entry + 7) - (jmp_at + 5)
        code += b'\xE9' + struct.pack('<i', rel)
        code[jz_pos + 1] = normal_pos - (jz_pos + 2)
        code[jne_pos + 1] = normal_pos - (jne_pos + 2)
        code[jz2_pos + 1] = done_pos - (jz2_pos + 2)
        code[jbe_pos + 1] = done_pos - (jbe_pos + 2)
        return bytes(code)

    # ---------- 安装 / 卸载 ----------
    def _detect_installed(self):
        for i, (name, rva, stat, var) in enumerate(HOOKS):
            cur = self.read(self.base + rva, 5)
            if cur and len(cur) == 5 and cur[0] == 0xE9:
                rel = struct.unpack('<i', cur[1:5])[0]
                stub = self.base + rva + 5 + rel
                self.mem = stub - i * STUB_STRIDE
                self.installed = True
                return True
        return False

    def install(self, only=None):
        self.only = only
        if not self.mem:
            size = 0x1000
            cands = [self.base + 0x10000000, self.base + 0x20000000,
                     self.base + 0x08000000, self.base - 0x10000000,
                     self.base + 0x40000000]
            for addr in cands:
                p = k32.VirtualAllocEx(ctypes.c_void_p(self.h),
                                       ctypes.c_void_p(addr), size,
                                       MEM_COMMIT | MEM_RESERVE,
                                       PAGE_EXECUTE_READWRITE)
                if p:
                    self.mem = p
                    break
            if not self.mem:
                raise RuntimeError('VirtualAllocEx 失败 %d' % ctypes.get_last_error())

        ths = suspend_threads(self.pid)
        try:
            self._write_stubs()
        finally:
            resume_threads(ths)
        self.installed = True
        return True

    def _write_stubs(self):
        for i, (name, rva, stat, var) in enumerate(HOOKS):
            if getattr(self, 'only', None) and name != self.only:
                continue
            entry = self.base + rva
            cur = self.read(entry, 7)
            if not cur:
                raise RuntimeError('%s 读不到注入点（进程已退出？）' % name)
            if cur[0] == 0xE9:
                continue                              # 已 hook
            if cur != ENTRY_ORIG:
                raise RuntimeError('%s 入口字节不符（游戏已更新？）%s'
                                   % (name, cur.hex(' ')))
            var_addr = self.mem + VAR_BASE + i * 0x10
            stub_addr = self.mem + i * STUB_STRIDE
            code = self._build_code(self.base, stat, var_addr, rva, stub_addr)
            if not self.write(stub_addr, code):
                raise RuntimeError('写桩失败 %s' % name)
            self.write(var_addr, struct.pack('<f', 0.0))
            rel_j = stub_addr - (entry + 5)
            patch = b'\xE9' + struct.pack('<i', rel_j) + b'\x90\x90'
            if not self.write(entry, patch):
                raise RuntimeError('写注入点失败 %s' % name)
            k32.FlushInstructionCache(ctypes.c_void_p(self.h),
                                      ctypes.c_void_p(entry), 8)

    def set_values(self, vals):
        """按界面顺序写入：[血量, 攻击, 防御, 血量上限]"""
        if not self.mem:
            raise RuntimeError('还没安装')
        for gui_i, v in enumerate(vals[:4]):
            stub_i = self.GUI_TO_STUB[gui_i]
            self.write(self.mem + VAR_BASE + stub_i * 0x10,
                       struct.pack('<f', float(v)))

    def get_values(self):
        out = []
        for gui_i in range(4):
            raw = self.read(self.mem + VAR_BASE + self.GUI_TO_STUB[gui_i] * 0x10, 4)
            out.append(struct.unpack('<f', raw)[0] if raw and len(raw) == 4 else None)
        return out

    def uninstall(self):
        ok = 0
        ths = suspend_threads(self.pid)
        try:
            for name, rva, stat, var in HOOKS:
                entry = self.base + rva
                cur = self.read(entry, 7)
                if cur and cur[0] == 0xE9:
                    if self.write(entry, ENTRY_ORIG):
                        k32.FlushInstructionCache(ctypes.c_void_p(self.h),
                                                  ctypes.c_void_p(entry), 8)
                        ok += 1
        finally:
            resume_threads(ths)
        if self.mem:
            k32.VirtualFreeEx(ctypes.c_void_p(self.h), ctypes.c_void_p(self.mem),
                              0, MEM_RELEASE)
            self.mem = 0
        self.installed = False
        return ok

    def status(self):
        rows = []
        for name, rva, stat, var in HOOKS:
            cur = self.read(self.base + rva, 8)
            rows.append((name, hex(self.base + rva),
                         'HOOK' if cur and cur[0] == 0xE9 else 'original',
                         cur.hex(' ').upper() if cur else 'null'))
        return rows
