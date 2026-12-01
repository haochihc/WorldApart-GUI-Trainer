# -*- coding: utf-8 -*-
"""不问凡尘修改器 V1.0 - tkinter 版启动器

设计原则：整个 UI 只有一个线程（Tk 主循环），所有操作通过 after() 定时器驱动，
不存在任何跨线程 UI 调用，从根本上避免卡死/崩溃。
"""
import os
import sys
import time
import json
import struct
import queue
import ctypes
import zipfile
import threading
import shutil
import subprocess
import tkinter as tk
from ctypes import wintypes
from tkinter import ttk, messagebox

APP_NAME = "不问凡尘修改器"
VERSION = "3.1.0"
RT_VER = "90"          # runtime 资源版本：与旧目录不一致时强制重新解压覆盖

TMP = os.environ.get('TEMP') or os.environ.get('TMP') or r'C:\Windows\Temp'
LOCAL = os.environ.get('LOCALAPPDATA') or TMP
APP_DIR = os.path.join(LOCAL, 'BWFMod')
RT_DIR = os.path.join(APP_DIR, 'runtime')
STAMP = os.path.join(APP_DIR, 'v1.stamp')
CMD_FILE = os.path.join(TMP, 'bwf_cmd.txt')
STATUS_FILE = os.path.join(TMP, 'bwf_status.txt')

RESOURCES_URL = "https://link3.cc/haochihc"
UPDATE_DOWNLOAD_URL = "https://pan.quark.cn/s/96b6f8257d73"   # 夸克网盘下载页

DISCLAIMER = (
    "1. 本修改器仅供个人学习、研究交流使用，请勿用于任何商业用途。\n"
    "2. 使用本工具产生的一切后果（包括但不限于游戏账号封禁、数据异常）由使用者自行承担。\n"
    "3. 请在下载后 24 小时内删除本程序，支持正版游戏。\n"
    "4. 本程序不收集任何个人信息，所有数据均保留在本地。\n"
    "5. 数据来源于 B 站 UP 主「缤纷颜色」，本工具仅在其公开资料基础上做界面封装与自动化整合，相关版权归原作者所有。\n"
    "6. 新版功能（进阶 11 项）借鉴自 B 站 UP 主「筑基蛋」，特此致谢，相关实现与创意归原作者所有。\n"
    "7. 使用中如遇问题欢迎反馈：B 站搜索「缤纷颜色」或「筑基蛋」，可在视频评论区留言或私信。\n"
    "8. 继续使用即表示您已阅读并同意以上条款。"
)

FEATURES = [
    {"id": 1, "group": "old", "name": "创建人物修改", "hint": "建号界面：数值是问号时上下调一下就能读", "values": [
        (2, "道途点"), (1429, "灵根点数 / 本源点数"), (12, "昵称长度"), (13, "昵称"),
]},
    {"id": 23, "group": "old", "name": "灵石 / 宗派贡献修改", "hint": "卖出一件物品（不是买），再读取", "values": [(24, "修改数值")]},
    {"id": 39, "group": "old", "name": "NPC 友好度修改", "hint": "送礼界面：点一下要送的物品（不用确认）", "values": [(40, "当前友好度"), (42, "当前人物友好度上限")]},
    {"id": 1500, "group": "old", "name": "属性强化（战斗中生效）", "kind": "boost",
     "hint": "填值→应用→进战斗即按新值算；0 或留空=不改。血量上限要重进战斗才刷新显示，平时只填血量就够",
     "values": [(1501, "血量"), (1502, "攻击"), (1503, "防御"), (1504, "血量上限")]},
    {"id": 1600, "group": "old", "name": "物品数量（一键全改）", "kind": "bag",
     "hint": "扫描背包把堆叠物品数量抬到指定值；扫描约 20~40 秒，期间别关游戏",
     "values": [(1601, "目标数量")]},
    {"id": 44, "group": "old", "name": "炼器修改", "hint": "打开炼器界面后再点读取", "values": [(45, "器契"), (47, "火力值")]},
    {"id": 50, "group": "old", "name": "炼丹修改", "hint": "打开炼丹界面后再点读取", "values": [(51, "丹毒")]},
    {"id": 1432, "group": "old", "name": "炼丹危险度修改", "hint": "打开炼丹界面，勾上炼丹修改后再点读取", "values": [(1433, "炼丹危险度")]},
    {"id": 2100, "adv_fid": "wa.invincible", "group": "new", "kind": "advf", "name": "战斗无敌", "adv_mode": "toggle", "adv_default": 0, "adv_min": 0, "adv_max": 0, "adv_unit": "", "adv_impl": "api"},
    {"id": 2101, "adv_fid": "wa.one_hit", "group": "new", "kind": "advf", "name": "一击秒杀", "adv_mode": "toggle", "adv_default": 0, "adv_min": 0, "adv_max": 0, "adv_unit": "", "adv_impl": "api"},
    {"id": 2102, "adv_fid": "wa.inf_mana", "group": "new", "kind": "advf", "name": "无限灵力", "adv_mode": "toggle", "adv_default": 0, "adv_min": 0, "adv_max": 0, "adv_unit": "", "adv_impl": "api"},
    {"id": 2103, "adv_fid": "wa.battle_speed", "group": "new", "kind": "advf", "name": "游戏速度倍率", "adv_mode": "togglev", "adv_default": 2.0, "adv_min": 0.5, "adv_max": 10.0, "adv_unit": "x", "adv_impl": "api"},
    {"id": 2104, "adv_fid": "wa.restore_all", "group": "new", "kind": "advf", "name": "一键恢复全部状态", "adv_mode": "apply", "adv_default": 0, "adv_min": 0, "adv_max": 0, "adv_unit": "", "adv_impl": "api"},
    {"id": 2105, "adv_fid": "wa.steal_100", "group": "new", "kind": "advf", "name": "偷盗 100% 成功", "adv_mode": "toggle", "adv_default": 0, "adv_min": 0, "adv_max": 0, "adv_unit": "", "adv_impl": "api"},
    {"id": 2106, "adv_fid": "wa.complete_quest", "group": "new", "kind": "advf", "name": "直接完成当前追踪任务", "adv_mode": "apply", "adv_default": 0, "adv_min": 0, "adv_max": 0, "adv_unit": "", "adv_impl": "api"},
    {"id": 2107, "adv_fid": "wa.add_exp", "group": "new", "kind": "advf", "name": "增加修为", "adv_mode": "value", "adv_default": 10000, "adv_min": 1, "adv_max": 99999999, "adv_unit": "点", "adv_impl": "exp"},
    {"id": 2108, "adv_fid": "wa.add_spirit_stone", "group": "new", "kind": "advf", "name": "设置灵石数量", "adv_mode": "value", "adv_default": 100000, "adv_min": 0, "adv_max": 999999999, "adv_unit": "颗", "adv_impl": "stone"},
    {"id": 2109, "adv_fid": "wa.add_dao_points", "group": "new", "kind": "advf", "name": "设置道途点", "adv_mode": "value", "adv_default": 50, "adv_min": 0, "adv_max": 9999, "adv_unit": "点", "adv_impl": "api"},
    {"id": 2110, "adv_fid": "wa.add_spirit_points", "group": "new", "kind": "advf", "name": "设置灵根点", "adv_mode": "value", "adv_default": 50, "adv_min": 0, "adv_max": 9999, "adv_unit": "点", "adv_impl": "api"},
]

# ---------------- 视觉主题：仙侠水墨 ----------------
FONT_TITLE = ("楷体", 34, "bold")
FONT_HEAD = ("楷体", 19, "bold")
FONT_SUB = ("Microsoft YaHei UI", 9)
FONT_NORMAL = ("Microsoft YaHei UI", 10)
FONT_SMALL = ("Microsoft YaHei UI", 9)

class C:
    """主题色命名空间（昼夜切换）"""
    THEME_NAME = 'night'


THEME_NIGHT = dict(
    INK="#0C1412", PANEL="#101C18", PANEL_HI="#16261F",
    LINE="#243830", LINE_SOFT="#1A2A24",
    GOLD="#C9A961", GOLD_HI="#EBD9A6", GOLD_DIM="#7A6A42",
    JADE="#4FAF8B", JADE_HI="#7BE3B8",
    TEXT="#E8E3D6", TEXT2="#8A9A93", TEXT3="#5E6F68",
    RED="#B4635A", BTN="#15231E", BTN_HI="#1E3229",
    TB_BG="#0A110F", TB_CLOSE_HF="#4A1E1A", TB_CLOSE_ED="#B5534A",
    TB_CLOSE_TF="#F3BDB4",
    ENTRY_BG="#0B1613", ENTRY_FG="#EBD9A6", ENTRY_INS="#EBD9A6",
)
THEME_DAY = dict(
    INK="#ECE6D6", PANEL="#F4EFE1", PANEL_HI="#FAF6EA",
    LINE="#C6BC9E", LINE_SOFT="#DCD4BE",
    GOLD="#8A6D2F", GOLD_HI="#4A3A12", GOLD_DIM="#B0A274",
    JADE="#2E7D5F", JADE_HI="#1F5C46",
    TEXT="#2A2620", TEXT2="#6B6355", TEXT3="#847A66",
    RED="#A03D33", BTN="#F0EADA", BTN_HI="#E5DCC6",
    TB_BG="#E7E0CD", TB_CLOSE_HF="#E0C4BC", TB_CLOSE_ED="#A05248",
    TB_CLOSE_TF="#7A2A22",
    ENTRY_BG="#FBF7EC", ENTRY_FG="#2A2620", ENTRY_INS="#2A2620",
)


def apply_theme(name):
    t = THEME_DAY if name == 'day' else THEME_NIGHT
    for k, v in t.items():
        setattr(C, k, v)
    C.THEME_NAME = name


THEME_FILE = os.path.join(APP_DIR, 'theme.txt')


def load_theme_pref():
    try:
        v = open(THEME_FILE, encoding='utf-8').read().strip()
        return v if v in ('day', 'night') else 'night'
    except Exception:
        return 'night'


def save_theme_pref(name):
    try:
        open(THEME_FILE, 'w', encoding='utf-8').write(name)
    except Exception:
        pass

UI_DIR = os.path.join(APP_DIR, 'ui')
MAIN_W, MAIN_H = 720, 864
CFG_W = 620
TITLE_H = 40          # 主窗口自绘标题栏高度
CFG_TITLE_H = 36      # 配置窗口自绘标题栏高度

_U32 = ctypes.WinDLL('user32', use_last_error=True)
try:
    _U32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
    _U32.SetParent.restype = wintypes.HWND
    _U32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    _U32.IsWindowVisible.argtypes = [wintypes.HWND]
    _U32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _U32.GetWindowTextLengthW.restype = ctypes.c_int
    _U32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _U32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _U32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _U32.GetWindowLongW.restype = ctypes.c_long
    _U32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
    _U32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_int, wintypes.UINT]
except Exception:
    pass
_GWL_STYLE = -16
_WS_CAPTION = 0x00C00000
_WS_THICKFRAME = 0x00040000
_SWP = 0x0020 | 0x0001 | 0x0002 | 0x0004   # FRAMECHANGED|NOSIZE|NOMOVE|NOZORDER


def _tb_icon():
    """标题栏小图标：从 app.ico 取一帧转 20x20 PNG，缓存复用"""
    out = os.path.join(UI_DIR, 'tb_icon.png')
    try:
        if os.path.exists(out) and os.path.getsize(out) > 200:
            return out
    except Exception:
        pass
    try:
        from PIL import Image
        ico = res_path('app.ico')
        if not os.path.exists(ico):
            return None
        os.makedirs(UI_DIR, exist_ok=True)
        im = Image.open(ico).convert('RGBA')
        try:
            im.size = (64, 64)
            im = Image.open(ico).convert('RGBA')
            im.load()
        except Exception:
            pass
        im = im.resize((22, 22), Image.LANCZOS)
        im.save(out, 'PNG')
        return out
    except Exception:
        return None


_BG_THEMES = {
    'night': dict(top=(10, 18, 16), bot=(24, 37, 31), glow=(46, 38, 20),
                  shade=(26, 22, 12), frame1=(46, 64, 55), frame2=(27, 41, 35),
                  corner1=(150, 124, 70), corner2=(86, 110, 96),
                  diamond=(118, 98, 55), dust_rng=(28, 68)),
    'day': dict(top=(243, 238, 226), bot=(224, 216, 196), glow=(226, 214, 178),
                shade=(196, 186, 158), frame1=(138, 109, 47), frame2=(196, 175, 135),
                corner1=(120, 100, 55), corner2=(90, 110, 95),
                diamond=(120, 100, 55), dust_rng=(150, 180)),
}


def _ui_bg(w, h, path, glow_scale=1.0):
    """生成仙侠水墨背景（昼夜双主题）：渐变 + 暖光 + 金线边框 + 云纹 + 星尘。
       生成一次后按主题缓存到磁盘。"""
    path = path[:-4] + '_' + C.THEME_NAME + '.png'
    try:
        if os.path.exists(path) and os.path.getsize(path) > 2000:
            return path
    except Exception:
        pass
    bt = _BG_THEMES.get(C.THEME_NAME, _BG_THEMES['night'])
    _BG_TOP, _BG_BOT = bt['top'], bt['bot']
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageChops
    except Exception:
        return None
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        im = Image.new('RGB', (w, h), _BG_TOP)
        d = ImageDraw.Draw(im)
        for y in range(h):
            t = (y / max(1, h - 1)) ** 0.85
            d.line([(0, y), (w, y)], fill=(
                int(_BG_TOP[0] + (_BG_BOT[0] - _BG_TOP[0]) * t),
                int(_BG_TOP[1] + (_BG_BOT[1] - _BG_TOP[1]) * t),
                int(_BG_TOP[2] + (_BG_BOT[2] - _BG_TOP[2]) * t)))

        glow = Image.new('RGB', (w, h), (0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.ellipse((-w * 0.25, -h * 0.42, w * 1.25, h * 0.30), fill=bt['glow'])
        glow = glow.filter(ImageFilter.GaussianBlur(max(30, w // 9)))
        if glow_scale != 1.0:
            glow = glow.point(lambda v: int(v * glow_scale))
        im = ImageChops.add(im, glow)

        shade = Image.new('RGB', (w, h), (0, 0, 0))
        sd = ImageDraw.Draw(shade)
        sd.ellipse((-w * 0.3, h * 0.86, w * 1.3, h * 1.7), fill=bt['shade'])
        shade = shade.filter(ImageFilter.GaussianBlur(max(24, w // 12)))
        im = ImageChops.subtract(im, shade)

        d = ImageDraw.Draw(im)
        m = 12
        d.rectangle((m, m, w - m - 1, h - m - 1), outline=bt['frame1'])
        d.rectangle((m + 4, m + 4, w - m - 5, h - m - 5), outline=bt['frame2'])
        L = 32
        for cx, cy, sx, sy in ((m + 10, m + 10, 1, 1), (w - m - 11, m + 10, -1, 1),
                               (m + 10, h - m - 11, 1, -1), (w - m - 11, h - m - 11, -1, -1)):
            d.line([(cx, cy), (cx + sx * L, cy)], fill=bt['corner1'], width=1)
            d.line([(cx, cy), (cx, cy + sy * L)], fill=bt['corner1'], width=1)
            d.line([(cx, cy), (cx + sx * 13, cy + sy * 13)], fill=bt['corner2'], width=1)
            dd = 4
            ox, oy = cx + sx * (L + 12), cy
            d.polygon([(ox, oy - dd), (ox + dd, oy), (ox, oy + dd), (ox - dd, oy)],
                      outline=bt['diamond'])
        import random as _rnd
        r = _rnd.Random(w * 31 + h)
        for _ in range(w * h // 2400):
            x = r.randrange(22, w - 22)
            yy = r.randrange(22, h - 22)
            v = r.randrange(*bt['dust_rng'])
            d.point((x, yy), fill=(v, v + 8, v + 4))
        im = im.filter(ImageFilter.GaussianBlur(0.4))
        im.save(path, 'PNG')
        return path
    except Exception:
        return None


def res_path(rel):
    base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


# ---------------- Cheat Engine 首次运行预置 ----------------
# CE 打开含 <LuaScript> 的表时会弹 TfrmLuaScriptQuestion 询问是否执行，
# 新机器上必然卡住整条链路。它的策略存在 HKCU\Software\Cheat Engine\LuaScriptAction：
#   0=总是执行  1=仅签名(否则询问)  2=总是询问  3=从不
# 启动前把它预置成 0，CE 就直接跑脚本、完全不弹窗。
def _ensure_ce_policy():
    try:
        import winreg
        key = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, r'Software\Cheat Engine',
                                 0, winreg.KEY_SET_VALUE)
        try:
            winreg.SetValueEx(key, 'LuaScriptAction', 0, winreg.REG_DWORD, 0)
            winreg.SetValueEx(key, 'First Time User', 0, winreg.REG_DWORD, 0)
        finally:
            winreg.CloseKey(key)
    except Exception:
        pass


# 进程级看门狗：只盯我们自己启动的那个 CE 进程
#   1) SetWinEventHook(EVENT_OBJECT_SHOW) —— 窗口刚 Show 出来、还没绘制就被按下，
#      肉眼不可见（轮询做不到，最快也有一个间隔的可见时间，就是"闪一下"的来源）
#   2) 50ms 兜底轮询，防止某些窗口不发 SHOW 事件
#   3) 「Execute this lua script?」自动点 Always + Yes，保证 Lua 一定跑起来
# 不依赖 DFM patch / 注册表设置，换任何一台机器都成立。
def _watch_ce(stop_flag, pid_getter):
    SW_HIDE = 0
    BM_CLICK = 0x00F5
    EVENT_OBJECT_SHOW = 0x8002
    WINEVENT_OUTOFCONTEXT = 0x0000
    QS_ALLINPUT = 0x04FF
    PM_REMOVE = 0x0001
    try:
        u32 = ctypes.WinDLL('user32', use_last_error=True)
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    except Exception:
        return
    EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    WinEventProc = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND,
                                      ctypes.c_long, ctypes.c_long,
                                      wintypes.DWORD, wintypes.DWORD)

    def wtext(h):
        n = u32.GetWindowTextLengthW(h)
        b = ctypes.create_unicode_buffer(n + 1)
        u32.GetWindowTextW(h, b, n + 1)
        return b.value

    def pid_of(h):
        p = wintypes.DWORD(0)
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        return p.value

    def click_child(parent, want):
        hit = []

        def cb(c, l):
            if wtext(c).strip() == want:
                hit.append(c)
                return False
            return True

        try:
            u32.EnumChildWindows(parent, EnumProc(cb), 0)
        except Exception:
            return False
        if hit:
            try:
                u32.SendMessageW(hit[0], BM_CLICK, 0, 0)
            except Exception:
                return False
            return True
        return False

    def on_show(hHook, event, hwnd, idObject, idChild, dwThread, dwTime):
        # 窗口对象刚变为可见：立刻抹掉，先于绘制
        try:
            if not hwnd or idObject != 0:
                return
            u32.ShowWindowW(hwnd, SW_HIDE)
        except Exception:
            pass

    proc_ref = WinEventProc(on_show)      # 必须留引用，否则被 GC 后回调失效
    try:
        k32.MsgWaitForMultipleObjects.argtypes = [wintypes.DWORD, ctypes.c_void_p,
                                                  wintypes.BOOL, wintypes.DWORD, wintypes.DWORD]
        k32.MsgWaitForMultipleObjects.restype = wintypes.DWORD
    except Exception:
        pass

    hook = 0
    hooked_pid = 0
    msg = wintypes.MSG()
    start = time.time()

    while time.time() - start < 900:
        if stop_flag():
            break
        pid = 0
        try:
            pid = pid_getter()
        except Exception:
            pid = 0

        # pid 一确定就挂上该进程的事件钩子（带进程过滤，几乎零开销）
        if pid and pid != hooked_pid:
            if hook:
                try:
                    u32.UnhookWinEvent(hook)
                except Exception:
                    pass
                hook = 0
            try:
                hook = u32.SetWinEventHook(EVENT_OBJECT_SHOW, EVENT_OBJECT_SHOW, 0,
                                           proc_ref, pid, 0, WINEVENT_OUTOFCONTEXT)
            except Exception:
                hook = 0
            hooked_pid = pid

        # 等钩子投递的消息（或 50ms 超时）
        try:
            k32.MsgWaitForMultipleObjects(0, None, False, 50, QS_ALLINPUT)
        except Exception:
            time.sleep(0.05)

        # 泵消息：钩子回调就在 DispatchMessage 期间执行
        for _ in range(64):
            try:
                if not u32.PeekMessageW(ctypes.byref(msg), 0, 0, 0, PM_REMOVE):
                    break
                u32.TranslateMessage(ctypes.byref(msg))
                u32.DispatchMessageW(ctypes.byref(msg))
            except Exception:
                break

        # 兜底轮询
        if pid:
            live = []

            def cb(h, l):
                try:
                    if pid_of(h) == pid and u32.IsWindowVisible(h):
                        live.append(h)
                except Exception:
                    pass
                return True

            try:
                u32.EnumWindows(EnumProc(cb), 0)
            except Exception:
                pass
            for h in live:
                try:
                    t = wtext(h).lower()
                except Exception:
                    t = ''
                if 'execute this lua script' in t:
                    click_child(h, 'Always')      # 记住：以后不再询问
                    time.sleep(0.2)
                    click_child(h, 'Yes')         # 确认执行
                    time.sleep(0.2)
                else:
                    u32.ShowWindowW(h, SW_HIDE)   # 其余窗口一律隐藏

    if hook:
        try:
            u32.UnhookWinEvent(hook)
        except Exception:
            pass


# ---------------- 隐藏桌面启动（彻底不闪） ----------------
# python 的 subprocess.STARTUPINFO 没有 lpDesktop 字段，必须自己建结构体走 CreateProcessW。
# CE 的所有窗口都创建在这块独立桌面上，当前桌面里根本不存在这些窗口 —— 物理上看不到。
CREATE_NO_WINDOW = 0x08000000
GENERIC_ALL = 0x10000000
STARTF_USESHOWWINDOW = 0x00000001


class _STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR), ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR), ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
        ("lpReserved2", ctypes.POINTER(ctypes.c_byte)),
        ("hStdInput", wintypes.HANDLE), ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class _PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
                ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD)]


class _HiddenProc:
    """CreateProcessW 启动的进程，接口对齐 subprocess.Popen 的用法"""

    def __init__(self, hproc, pid, hdesk):
        self._h = hproc
        self.pid = pid
        self._hdesk = hdesk
        self._k32 = ctypes.WinDLL('kernel32', use_last_error=True)

    def poll(self):
        try:
            return None if self._k32.WaitForSingleObject(self._h, 0) == 0x102 else 0
        except Exception:
            return 0

    def terminate(self):
        try:
            self._k32.TerminateProcess(self._h, 1)
        except Exception:
            pass

    def wait(self, timeout=None):
        try:
            ms = 0xFFFFFFFF if timeout is None else int(timeout * 1000)
            self._k32.WaitForSingleObject(self._h, ms)
        except Exception:
            pass
        return 0

    def cleanup(self):
        try:
            self._k32.CloseHandle(self._h)
        except Exception:
            pass
        try:
            if self._hdesk:
                ctypes.WinDLL('user32').CloseDesktop(self._hdesk)
        except Exception:
            pass


def spawn_ce_hidden(exe, ct, cwd):
    """把 CE 跑在一个独立桌面上；失败则抛异常，由调用方回退到普通启动"""
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    u32 = ctypes.WinDLL('user32', use_last_error=True)
    desk = 'BWFDesk%d' % (int(time.time() * 1000) % 1000000)
    hdesk = 0
    try:
        hdesk = u32.CreateDesktopW(desk, None, None, 0, GENERIC_ALL, None)
    except Exception:
        hdesk = 0
    si = _STARTUPINFOW()
    si.cb = ctypes.sizeof(_STARTUPINFOW)
    if hdesk:
        si.lpDesktop = desk
    si.dwFlags = STARTF_USESHOWWINDOW
    si.wShowWindow = 0
    pi = _PROCESS_INFORMATION()
    cmdline = ctypes.create_unicode_buffer('"%s" "%s"' % (exe, ct))
    ok = k32.CreateProcessW(None, cmdline, None, None, False, CREATE_NO_WINDOW,
                            None, cwd, ctypes.byref(si), ctypes.byref(pi))
    if not ok:
        if hdesk:
            try:
                u32.CloseDesktop(hdesk)
            except Exception:
                pass
        raise RuntimeError('CreateProcessW 失败，错误码 %d' % ctypes.get_last_error())
    return _HiddenProc(pi.hProcess, pi.dwProcessId, hdesk)


# ---------------- 进程查找（ctypes，快速） ----------------
TH32CS_SNAPPROCESS = 0x00000002


class PROCESSENTRY32(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", ctypes.c_char * 260),
    ]


def find_process(name):
    """找游戏进程。同名进程可能有多个（启动器 + 游戏本体），取内存最大的那个。"""
    try:
        k32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snap == -1:
            return 0
        pe = PROCESSENTRY32()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32)
        ok = k32.Process32First(snap, ctypes.byref(pe))
        target = name.lower()
        stem = target[:-4] if target.endswith('.exe') else target
        exact, fuzzy = [], []
        while ok:
            exe = pe.szExeFile.decode('gbk', errors='ignore').lower()
            if exe == target:
                exact.append(pe.th32ProcessID)
            elif exe.endswith('.exe') and stem in exe:
                # 兼容 Steam/UE 变体命名：WorldApart-Win64-Shipping.exe 等
                fuzzy.append(pe.th32ProcessID)
            ok = k32.Process32Next(snap, ctypes.byref(pe))
        k32.CloseHandle(snap)
        cands = exact or fuzzy
        if not cands:
            return 0
        if len(cands) == 1:
            return cands[0]

        class PMC(ctypes.Structure):
            _fields_ = [('cb', ctypes.c_ulong), ('PageFaultCount', ctypes.c_ulong),
                        ('PeakWorkingSetSize', ctypes.c_size_t),
                        ('WorkingSetSize', ctypes.c_size_t),
                        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                        ('QuotaPagedPoolUsage', ctypes.c_size_t),
                        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                        ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                        ('PagefileUsage', ctypes.c_size_t),
                        ('PeakPagefileUsage', ctypes.c_size_t)]

        # 优先选「加载了 GameAssembly.dll」的那个（IL2CPP 游戏本体），
        # 同名的启动器/子进程没有这个模块，附加过去什么都读不到
        try:
            from boost import module_base as _mb
        except Exception:
            _mb = None
        if _mb:
            for pid in cands:
                try:
                    if _mb(pid):
                        return pid
                except Exception:
                    continue
        best_pid, best_mem = 0, -1
        for pid in cands:
            h = 0
            try:
                h = k32.OpenProcess(0x1000, False, pid)   # QUERY_LIMITED_INFORMATION
                if not h:
                    continue
                pmc = PMC()
                pmc.cb = ctypes.sizeof(PMC)
                if psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb):
                    if pmc.WorkingSetSize > best_mem:
                        best_mem = pmc.WorkingSetSize
                        best_pid = pid
            except Exception:
                pass
            finally:
                if h:
                    try:
                        k32.CloseHandle(h)
                    except Exception:
                        pass
        log_boot('find_process: cands=%s -> pid=%d (%.1f MB)'
                 % (cands, best_pid, max(best_mem, 0) / 1048576.0))
        return best_pid or cands[0]
    except Exception:
        pass
    return 0


# --- 游戏代码自愈：清理上次异常退出残留的 AA hook ---
HOOK_SIGS = [
    '41 8B 4E 18 3B 4E 38',
    '44 39 70 14 0F 8C 97 00 00 00',
    '8B 9B 80 01 00 00 48 89 6C 24 70',
    '8B 41 1C 03 41 18 48 83 C4 20 5B C3',
    '41 8B 57 14 45 33 C0 E8',
    '8B 58 58 0F 57 DB 45 8B C6 4C 89 64 24 20',
    '8B 44 C1 2C 89 43 10 B0 01 48 83 C4 20',
]


def _pe_off2rva(pe, off):
    try:
        e = struct.unpack_from('<I', pe, 0x3C)[0]
        nsec = struct.unpack_from('<H', pe, e + 6)[0]
        optsz = struct.unpack_from('<H', pe, e + 20)[0]
        base = e + 24 + optsz
        for i in range(nsec):
            o = base + i * 40
            vsz, va, rawsz, rawptr = struct.unpack_from('<IIII', pe, o + 8)
            if rawptr <= off < rawptr + rawsz:
                return off - rawptr + va
    except Exception:
        pass
    return None


def heal_game_code(pid):
    """只在内存首字节是 E9 且磁盘对应位置是原特征码时恢复，避免误改"""
    try:
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        psapi = ctypes.WinDLL('psapi', use_last_error=True)
        h = k32.OpenProcess(0x0410 | 0x0020 | 0x0008, False, pid)
        if not h:
            return
        try:
            arr = (wintypes.HMODULE * 1024)()
            need = wintypes.DWORD()
            psapi.EnumProcessModulesEx(h, arr, ctypes.sizeof(arr), ctypes.byref(need), 0x03)
            base = path = 0
            for i in range(need.value // ctypes.sizeof(wintypes.HMODULE)):
                hm = wintypes.HMODULE(arr[i])
                nm = ctypes.create_unicode_buffer(260)
                psapi.GetModuleBaseNameW(h, hm, nm, 260)
                if nm.value.lower() == 'gameassembly.dll':
                    class MI(ctypes.Structure):
                        _fields_ = [('b', ctypes.c_void_p), ('s', wintypes.DWORD),
                                    ('e', ctypes.c_void_p)]
                    mi = MI()
                    psapi.GetModuleInformation(h, hm, ctypes.byref(mi), ctypes.sizeof(mi))
                    base = mi.b or 0
                    pth = ctypes.create_unicode_buffer(1024)
                    psapi.GetModuleFileNameExW(h, hm, pth, 1024)
                    path = pth.value
                    break
            if not base or not path or not os.path.exists(path):
                return
            pe = open(path, 'rb').read()
            fixed = 0
            for sig in HOOK_SIGS:
                needle = bytes(int(x, 16) for x in sig.split())
                off = pe.find(needle)
                if off < 0:
                    continue
                rva = _pe_off2rva(pe, off)
                if rva is None:
                    continue
                buf = ctypes.create_string_buffer(len(needle))
                got = ctypes.c_size_t()
                if not k32.ReadProcessMemory(h, ctypes.c_void_p(base + rva), buf,
                                             len(needle), ctypes.byref(got)):
                    continue
                cur = buf.raw[:got.value]
                if cur == needle:
                    continue
                if not cur:
                    continue
                di = -1
                for k in range(min(len(cur), len(needle))):
                    if cur[k] != needle[k]:
                        di = k
                        break
                if di < 0 or cur[di] != 0xE9:      # 第一个差异不是 jmp，不是我们留下的
                    continue
                old = wintypes.DWORD()
                if not k32.VirtualProtectEx(h, ctypes.c_void_p(base + rva), len(needle),
                                            0x40, ctypes.byref(old)):
                    continue
                n = ctypes.c_size_t()
                k32.WriteProcessMemory(h, ctypes.c_void_p(base + rva), needle,
                                       len(needle), ctypes.byref(n))
                k32.VirtualProtectEx(h, ctypes.c_void_p(base + rva), len(needle),
                                     old.value, ctypes.byref(old))
                fixed += 1
                log_boot('heal: restored hook @RVA 0x%X' % rva)
            if fixed:
                log_boot('heal: %d 处残留 hook 已还原' % fixed)
        finally:
            k32.CloseHandle(h)
    except Exception as e:
        log_boot('heal error: %r' % e)


# --- 游戏版本识别：按特征码命中情况自动加载对应版本的表 ---
TABLE_SIGS = [
    # 11-10 新版游戏（当前主表）
    ('n_daotudian', '15 8B 40 18 48 8D 4C 24 40'),
    ('n_lingshi',   '44 39 70 14 7D 7A'),
    ('n_qinmi',     '8B 9B 18 02 00 00 8B'),
    # 10-13 ~ 11-09 旧版游戏（切 10-23/10-17 表）
    ('shengwang',   '8B 44 C1 2C 89 43 10 B0 01 48 83 C4 20'),
    ('lianqi',      '8B 58 58 0F 57 DB 45 8B C6 4C 89 64 24 20'),
    ('o_daotudian', '41 8B 4E 18 3B 4E 38'),
]
TABLE_NAMES = {
    'v1110':  ('11-10 表', '全部 11 项'),
    'v1023':  ('10-23 表', '10 项（探索技能在旧版游戏无数据）'),
    'v1001':  ('10-01 表', '8 项'),
    'v0929':  ('09-29 表', '仅创建人物修改'),
    'none':   ('无匹配', '0 项'),
}


# --- 自动更新：GitHub 仓库的 version.json ---
UPDATE_JSON_URLS = [
    "https://raw.githubusercontent.com/haochihc/WorldApart-GUI-Trainer/main/version.json",
    "https://gh-proxy.com/https://raw.githubusercontent.com/haochihc/WorldApart-GUI-Trainer/main/version.json",
]
RELEASE_PAGE = "https://github.com/haochihc/WorldApart-GUI-Trainer/releases/latest"


def open_release_page():
    try:
        os.startfile(RELEASE_PAGE)
    except Exception:
        try:
            import webbrowser
            webbrowser.open(RELEASE_PAGE)
        except Exception:
            pass



def _scan_game_sigs(pid):
    """在游戏 GameAssembly.dll 里搜特征码，返回 (版本标识, 命中数)"""
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    h = k32.OpenProcess(0x0410, False, pid)
    if not h:
        return 'none', 0
    try:
        arr = (wintypes.HMODULE * 1024)()
        need = wintypes.DWORD()
        psapi.EnumProcessModulesEx(h, arr, ctypes.sizeof(arr), ctypes.byref(need), 0x03)
        base = size = 0
        for i in range(need.value // ctypes.sizeof(wintypes.HMODULE)):
            hm = wintypes.HMODULE(arr[i])
            nm = ctypes.create_unicode_buffer(260)
            psapi.GetModuleBaseNameW(h, hm, nm, 260)
            if nm.value.lower() == 'gameassembly.dll':
                class MI(ctypes.Structure):
                    _fields_ = [('b', ctypes.c_void_p), ('s', wintypes.DWORD),
                                ('e', ctypes.c_void_p)]
                mi = MI()
                psapi.GetModuleInformation(h, hm, ctypes.byref(mi), ctypes.sizeof(mi))
                base, size = mi.b or 0, mi.s
                break
        if not base:
            return 'none', 0
        sigs = [(n, bytes(int(x, 16) for x in p.split())) for n, p in TABLE_SIGS]
        hits = set()
        maxsz = max(len(nd) for _, nd in sigs)
        chunk = 8 << 20
        off = 0
        buf = ctypes.create_string_buffer(chunk + maxsz - 1)
        rd = ctypes.c_size_t()
        while off < size:
            n = min(chunk + maxsz - 1, size - off)
            if not k32.ReadProcessMemory(h, ctypes.c_void_p(base + off), buf, n,
                                         ctypes.byref(rd)):
                off += chunk
                continue
            data = buf.raw[:rd.value]
            for nm, nd in sigs:
                if nm not in hits and data.find(nd) >= 0:
                    hits.add(nm)
            if len(hits) == len(sigs):
                break
            off += chunk
        if 'n_daotudian' in hits or 'n_qinmi' in hits or 'n_lingshi' in hits:
            return 'v1110', len(hits)
        if 'shengwang' in hits:
            return 'v1023', len(hits)
        if 'lianqi' in hits:
            return 'v1001', len(hits)
        if 'o_daotudian' in hits:
            return 'v0929', len(hits)
        return 'none', len(hits)
    finally:
        k32.CloseHandle(h)


def _load_table_index():
    """读 runtime/tables.json（构建时由 gen_table_index.py 生成）"""
    try:
        p = os.path.join(RT_DIR, 'tables.json')
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def detect_mod_env(pid):
    """检测游戏进程是否加载了 Mod 加载器（MelonLoader / BepInEx / Il2CppInterop）。
       返回命中的模块名列表；空列表 = 干净环境。"""
    hits = []
    try:
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        snap = k32.CreateToolhelp32Snapshot(0x8 | 0x10, pid)
        if snap == -1:
            return hits

        class ME32(ctypes.Structure):
            _fields_ = [('dwSize', wintypes.DWORD), ('th32ModuleID', wintypes.DWORD),
                        ('th32ProcessID', wintypes.DWORD), ('GlblcntUsage', wintypes.DWORD),
                        ('ProccntUsage', wintypes.DWORD), ('modBaseAddr', ctypes.c_void_p),
                        ('modBaseSize', wintypes.DWORD), ('hModule', wintypes.HMODULE),
                        ('szModule', ctypes.c_char * 256), ('szExePath', ctypes.c_char * 260)]

        me = ME32()
        me.dwSize = ctypes.sizeof(ME32)
        ok = k32.Module32First(snap, ctypes.byref(me))
        # 注意：winhttp.dll 是 Windows 系统组件，任何联网程序都会加载，
        # 拿它当 Mod 特征会全体误报（V2.4.2 的坑）。只认真正的 Mod 加载器。
        keys = ('melonloader', 'bepinex', 'il2cppinterop', 'monomod', 'harmony',
                'doorstop')
        while ok:
            name = me.szModule.decode('gbk', errors='ignore').lower()
            for k in keys:
                if k in name:
                    hits.append(me.szModule.decode('gbk', errors='ignore'))
                    break
            ok = k32.Module32Next(snap, ctypes.byref(me))
        k32.CloseHandle(snap)
    except Exception:
        pass
    return hits


def _scan_any_sigs(pid, sig_list):
    """在游戏 GameAssembly.dll 里搜一组特征码，返回命中的特征字符串集合"""
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    h = k32.OpenProcess(0x0410, False, pid)
    if not h:
        return None          # 进程打不开：调用方不应据此判定版本
    try:
        arr = (wintypes.HMODULE * 1024)()
        need = wintypes.DWORD()
        psapi.EnumProcessModulesEx(h, arr, ctypes.sizeof(arr), ctypes.byref(need), 0x03)
        base = size = 0
        for i in range(need.value // ctypes.sizeof(wintypes.HMODULE)):
            hm = wintypes.HMODULE(arr[i])
            nm = ctypes.create_unicode_buffer(260)
            psapi.GetModuleBaseNameW(h, hm, nm, 260)
            if nm.value.lower() == 'gameassembly.dll':
                class MI7(ctypes.Structure):
                    _fields_ = [('b', ctypes.c_void_p), ('s', wintypes.DWORD),
                                ('e', ctypes.c_void_p)]
                mi = MI7()
                psapi.GetModuleInformation(h, hm, ctypes.byref(mi), ctypes.sizeof(mi))
                base, size = mi.b or 0, mi.s
                break
        if not base or not sig_list:
            return set()
        sigs = [(x, bytes(int(y, 16) for y in x.split())) for x in sig_list]
        hits = set()
        maxsz = max(len(nd) for _, nd in sigs)
        chunk = 8 << 20
        off = 0
        buf = ctypes.create_string_buffer(chunk + maxsz - 1)
        rd = ctypes.c_size_t()
        while off < size and len(hits) < len(sigs):
            n = min(chunk + maxsz - 1, size - off)
            if not k32.ReadProcessMemory(h, ctypes.c_void_p(base + off), buf, n,
                                         ctypes.byref(rd)):
                off += chunk
                continue
            data = buf.raw[:rd.value]
            for nm, nd in sigs:
                if nm not in hits and data.find(nd) >= 0:
                    hits.add(nm)
            off += chunk
        return hits
    finally:
        k32.CloseHandle(h)


def single_instance():
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateMutexW(None, True, "Global\\BWFModLauncherPy1")
        return k32.GetLastError() != 183  # ERROR_ALREADY_EXISTS
    except Exception:
        return True


def activate_existing():
    """已有实例在跑时，把它拉到前台，而不是让用户以为"双击没反应" """
    try:
        u32 = ctypes.windll.user32
        hwnd = u32.FindWindowW(None, APP_NAME)
        if not hwnd:
            return False
        if u32.IsIconic(hwnd):
            u32.ShowWindow(hwnd, 9)          # SW_RESTORE
        u32.BringWindowToTop(hwnd)
        u32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def _ver_tuple(v):
    try:
        return tuple(int(x) for x in str(v).strip().lstrip('vV').split('.'))
    except Exception:
        return (0,)


def _ver_gt(a, b):
    """a 是否比 b 新（按数字段比较，长度不同时补 0）"""
    ta, tb = _ver_tuple(a), _ver_tuple(b)
    n = max(len(ta), len(tb))
    ta = ta + (0,) * (n - len(ta))
    tb = tb + (0,) * (n - len(tb))
    return ta > tb


def log_boot(msg):
    """启动日志：窗口没出现时用来定位卡在哪一步"""
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(os.path.join(APP_DIR, 'startup.log'), 'a', encoding='utf-8') as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
    except Exception:
        pass


# ================= Tk 应用 =================

def _kill_stale_host():
    """清理上次异常退出残留的 mzhost.exe。

    它是 Cheat Engine 的宿主进程，会独占 runtime 目录下的 lua53-64.dll，
    导致下次启动解压时抛 [Errno 13] Permission denied。
    只在 runtime 目录已存在时才动手，正常情况不会误伤别的进程。
    """
    rt = os.path.join(APP_DIR, 'runtime')
    if not os.path.isdir(rt):
        return
    try:
        out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq mzhost.exe'],
                             capture_output=True, text=True,
                             encoding='gbk', errors='ignore',
                             creationflags=0x08000000).stdout or ''
        if 'mzhost.exe' not in out:
            return
        subprocess.run(['taskkill', '/F', '/IM', 'mzhost.exe'],
                       capture_output=True, creationflags=0x08000000)
        time.sleep(0.4)
    except Exception:
        pass


class App:
    def __init__(self):
        _kill_stale_host()            # 清掉上次残留的 CE 宿主，否则 runtime 文件被锁
        self.root = tk.Tk()
        self.root.withdraw()          # 先藏起来，画完再显示 → 启动也零白框
        self.root.title(APP_NAME)
        C.THEME_NAME = load_theme_pref()
        apply_theme(C.THEME_NAME)
        try:
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            px = max(0, (sw - MAIN_W) // 2)
            py = max(0, (sh - MAIN_H) // 2 - 24)
        except Exception:
            px, py = 200, 80
        self.root.geometry(f"{MAIN_W}x{MAIN_H}+{px}+{py}")
        self.root.resizable(False, False)
        self.root.configure(bg=C.INK)
        try:
            ico = res_path("app.ico")
            if os.path.exists(ico):
                self.root.iconbitmap(ico)
        except Exception:
            pass

        # 去掉系统白色标题栏（自绘）
        self._drag = None
        self._tb_imgs = []
        self.hwnd = self._apply_borderless(self.root, MAIN_W, MAIN_H)

        # 状态
        self.cmd_seq = 0
        self.cmd_lines = []
        self.status_main = "正在启动修改组件…"
        # 子面板/异步结果的初始状态（缺了会 AttributeError，被 except 静默吞掉）
        self.adv_win = None
        self.adv_rows = []
        self.adv_inputs = {}
        self.adv_status = None
        self.adv_proc = None
        self.adv_hwnd = 0
        self.adv_embedded = False
        self.adv_bridge_obj = None
        self._adv_building = False
        self.item_page = 0
        self.item_cat = '全部'
        self.item_kw = ''
        self._item_cat = None
        self._entity_data = None
        self._ent_vars = {}
        self._ent_page = 0
        self.zj_group = '状态'
        self.zj_state = {}
        self.zj_inputs = {}
        self.zj_connected = False
        self.zj_conn_msg = '未连接'
        self.zj_failed = set()
        self.zj_npc_eid = ''
        self.zj_npc_list = None
        self.zj_npc_kw = ''
        self.zj_art_uid = None
        self.zj_art_list = None
        self.zj_art_detail = None
        self.zj_page = 0
        self._zj_connecting = False
        self._zj_last_try = 0.0
        self._bridge_last_try = 0.0
        self._bridge_last_check = 0.0
        self.items_win = None
        self.items_all = []
        self.items_bag = {}
        self.items_cur = None
        self.items_view = []
        self.items_status = None
        self.update_available = False
        self.update_info = {}
        self.status_detail = ""
        self.attached_pid = 0
        self.host_ready = False
        self.sent_pid = False
        self.pid_retry_at = 0.0
        self.last_status = ""
        self.last_proc_check = 0.0
        self.last_ping = 0.0
        self.pending_gets = {}
        self.bg_events = []
        self.host_proc = None
        self.exiting = False
        self.task_q = queue.Queue()      # 后台结果 -> UI
        self.cmd_q = queue.Queue()       # UI -> 后台写命令
        self.check_running = False       # 游戏检测线程是否在跑
        self.booting = False
        self.boot_done = False
        self.diag_running = False
        self.table_full_hit = False     # 表指纹是否 100% 命中（用于自检结论）
        self.fake_att = False
        self.feat_fail = set()
        self.pending_on = {}
        self.pending_sets = {}
        self.frozen = set()
        # 属性强化：只改 getter 返回值，不写游戏内存（1511-1514 已取消）
        self.boost_live = {}
        self.boost_live_vals = {}
        self.verify_vals = {}
        self.write_total = 0
        self.write_ok = 0
        self.write_t0 = 0.0

        # 配置窗口状态
        self.cfg_win = None
        self.notice_win = None
        self.cfg_feature = None
        self.cfg_rows = []  # [(label, entry_var, frame)]

        self.build_main_ui()
        threading.Thread(target=self.cmd_worker, daemon=True).start()
        self.root.protocol("WM_DELETE_WINDOW", self.on_exit)
        if not os.environ.get('BWF_NOBOOT'):
            self.root.after(120, self.boot)
            self.root.after(500, self.tick)
            self.root.after(8000, lambda: threading.Thread(
                target=self._check_update_bg, daemon=True).start())
        self._ctl_start()
        self._hotkey_start()
        # 全部画完后一次性显示（第一帧就是完整界面）
        try:
            self.root.update_idletasks()
            self.root.deiconify()
            self.root.update_idletasks()
        except Exception:
            pass

    # ---------- 全局快捷键（Ctrl+1 物品 99 / Ctrl+2 友好度 499） ----------
    HOTKEYS = {
        1: ('Ctrl+1', 1430, 1431, '99', '物品数量'),
        2: ('Ctrl+2', 39, 40, '499', 'NPC 友好度'),
    }

    def _hotkey_start(self):
        self.hotkey_q = queue.Queue()
        self.hotkey_stop = False
        self.hotkey_tid = 0
        threading.Thread(target=self._hotkey_loop, daemon=True).start()
        self.root.after(150, self._hotkey_poll)

    def _hotkey_loop(self):
        u32 = ctypes.WinDLL('user32', use_last_error=True)
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        self.hotkey_tid = k32.GetCurrentThreadId()
        reg = {}
        for hid in self.HOTKEYS:
            try:
                reg[hid] = bool(u32.RegisterHotKey(None, hid, 0x0002, 0x30 + hid))
            except Exception:
                reg[hid] = False
        log_boot('hotkeys register: %s' % reg)
        if not any(reg.values()):
            return
        msg = wintypes.MSG()
        while not self.hotkey_stop:
            try:
                r = u32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            except Exception:
                break
            if r == 0 or r == -1:
                break
            if msg.message == 0x0312:          # WM_HOTKEY
                try:
                    self.hotkey_q.put(int(msg.wParam))
                except Exception:
                    pass
        for hid in reg:
            try:
                u32.UnregisterHotKey(None, hid)
            except Exception:
                pass

    def _hotkey_poll(self):
        try:
            while True:
                try:
                    k = self.hotkey_q.get_nowait()
                except queue.Empty:
                    break
                self._hotkey_fire(k)
        except Exception:
            pass
        try:
            self.root.after(120, self._hotkey_poll)
        except Exception:
            pass

    def _hotkey_fire(self, k):
        """Ctrl+1 物品全改 99 ／ Ctrl+2 属性四项全拉满 9999

        两条都走自研通道，不依赖 CE 表（npc_rela 那条在游戏更新后失效了）：
          Ctrl+1 → BagTool.set_all_counts(99)          纯内存写 BagItem.Count
          Ctrl+2 → boost 注入器 set_values([9999]*4)   入口 hook AttributeSet
        """
        if not self.attached_pid:
            self.set_status(detail='还没连上游戏，先开游戏进存档再按')
            return
        pid = self.attached_pid

        if k == 1:
            self.set_status(detail='Ctrl+1：正在把所有物品改成 99…')
            def w1():
                try:
                    from bag import BagTool
                    n = BagTool(pid).set_all_counts(99)
                    self.task_q.put(('adv_done', ('物品数量', n, '')))
                except Exception as e:
                    self.task_q.put(('adv_done', ('物品数量', 0, str(e))))
            threading.Thread(target=w1, daemon=True).start()
            return

        if k == 2:
            self.set_status(detail='Ctrl+2：正在把血量/攻击/防御/血量上限设成 9999…')
            def w2():
                try:
                    b = self._boost_injector()
                    b.install()
                    b.set_values([9999, 9999, 9999, 9999])
                    self.task_q.put(('adv_done', ('属性全部 9999', 4, '')))
                except Exception as e:
                    self.task_q.put(('adv_done', ('属性强化', 0, str(e))))
            threading.Thread(target=w2, daemon=True).start()
            return

    def _hotkey_close(self):
        try:
            self.hotkey_stop = True
            if getattr(self, 'hotkey_tid', 0):
                ctypes.WinDLL('user32').PostThreadMessageW(self.hotkey_tid, 0x0012, 0, 0)
        except Exception:
            pass

    # ---------- 测试通道（仅 BWF_CTL=1 时启用，正常使用不生效） ----------
    def _ctl_start(self):
        if not os.environ.get('BWF_CTL'):
            return
        self._ctl_last = None
        self._ctl_poll()

    def _ctl_poll(self):
        try:
            p = os.path.join(TMP, 'bwf_ctl.txt')
            if os.path.exists(p):
                with open(p, encoding='utf-8') as f:
                    txt = f.read()
                if txt != getattr(self, '_ctl_last', None):
                    self._ctl_last = txt
                    self._ctl_exec(txt)
        except Exception:
            pass
        try:
            self.root.after(120, self._ctl_poll)
        except Exception:
            pass

    def _sim_click(self, x, y, cv=None):
        c = cv if cv is not None else self.cv
        c.event_generate('<Motion>', x=x, y=y, warp=False)
        c.event_generate('<Button-1>', x=x, y=y, warp=False)
        self.root.update()

    def _ctl_exec(self, txt):
        out = []
        for line in txt.splitlines():
            a = line.split()
            if not a or a[0].startswith('#'):
                continue
            try:
                c = a[0]
                if c == 'click' and len(a) >= 3:
                    self._sim_click(int(a[1]), int(a[2]))
                    out.append('ok click')
                elif c == 'clickcfg' and len(a) >= 3:
                    cv = None
                    for w in self.cfg_win.winfo_children():
                        if isinstance(w, tk.Canvas):
                            cv = w
                    self._sim_click(int(a[1]), int(a[2]), cv)
                    out.append('ok clickcfg')
                elif c == 'state':
                    out.append('state ' + ''.join(
                        '1' if v.get() else '0' for v in self.feat_vars))
                elif c == 'cfgstate':
                    out.append('cfg ' + ('open' if (self.cfg_win and
                                                    self.cfg_win.winfo_exists() and
                                                    self.cfg_win.winfo_ismapped())
                                         else 'closed'))
                elif c == 'status':
                    s = ''
                    try:
                        with open(STATUS_FILE, encoding='utf-8', errors='replace') as f:
                            s = f.read().strip()
                    except Exception:
                        s = 'none'
                    out.append('status ' + s)
                elif c == 'geom':
                    out.append('geom %dx%d' % (self.root.winfo_width(),
                                               self.root.winfo_height()))
                elif c == 'setval' and len(a) >= 3:
                    ri = int(a[1])
                    if 0 <= ri < len(self.cfg_rows):
                        self.cfg_rows[ri][1].set(a[2])
                        out.append('set row%d = %s' % (ri, a[2]))
                    else:
                        out.append('err no row %d' % ri)
                elif c == 'readvals':
                    vals = []
                    for rid, var in self.cfg_rows:
                        vals.append('%s=%s' % (rid, var.get()))
                    out.append('vals ' + ' '.join(vals))
                elif c == 'disclaimer':
                    self.root.after(20, self.on_disclaimer)
                    out.append('ok disclaimer')
                elif c == 'hotkey' and len(a) >= 2:
                    self.hotkey_q.put(int(a[1]))
                    out.append('ok hotkey ' + a[1])
                elif c == 'send' and len(a) >= 2:
                    # 透传任意命令（测试用）：send FRZ|26|1|9999
                    raw = line.split(None, 1)[1]
                    self.send_cmd(raw)
                    out.append('ok send ' + raw[:60])
                elif c == 'load' and len(a) >= 2:
                    self.send_cmd('LOAD|%s' % a[1])
                    out.append('ok load ' + a[1])
                elif c == 'who':
                    self.send_cmd('WHO')
                    out.append('ok who')
                elif c == 'diag':
                    self.root.after(20, self.on_diag)
                    out.append('ok diag')
                elif c == 'fakeattach':
                    self.fake_att = True
                    self.attached_pid = int(a[1]) if len(a) > 1 else 9999
                    self.last_proc_check = time.time() + 3600
                    out.append('att=%d' % self.attached_pid)
                else:
                    out.append('err ' + line)
            except Exception as ex:
                out.append('exc %s: %r' % (line, ex))
        try:
            with open(os.path.join(TMP, 'bwf_ctl_out.txt'), 'w', encoding='utf-8') as f:
                f.write('\n'.join(out) + '\n')
        except Exception:
            pass

    # ---------- 通用绘制部件 ----------
    def _diamond(self, cv, x, y, r, fill='', outline=None):
        cv.create_polygon(x, y - r, x + r, y, x, y + r, x - r, y,
                          fill=fill, outline=outline)

    # ---------- 命中测试（canvas 级，不做逐 item tag_bind） ----------
    def _init_canvas(self, cv):
        cv._bwf_hits = []
        cv._bwf_hover = None
        cv.bind('<Button-1>', lambda e, c=cv: self._cv_click(c, e), add='+')
        cv.bind('<Motion>', lambda e, c=cv: self._cv_motion(c, e), add='+')
        cv.bind('<B1-Motion>', lambda e, c=cv: self._cv_drag(c, e), add='+')
        cv.bind('<ButtonRelease-1>', lambda e, c=cv: self._cv_release(c, e), add='+')
        cv.bind('<Leave>', lambda e, c=cv: self._cv_leave(c), add='+')
        return cv

    def _hit_add(self, cv, x0, y0, x1, y1, kind, payload, **extra):
        if not hasattr(cv, '_bwf_hits'):
            self._init_canvas(cv)
        d = {'x0': x0, 'y0': y0, 'x1': x1, 'y1': y1, 'kind': kind, 'payload': payload}
        d.update(extra)
        cv._bwf_hits.append(d)
        return d

    def _hit_at(self, cv, x, y):
        for h in reversed(getattr(cv, '_bwf_hits', [])):
            if h.get('disabled'):
                continue
            if h['x0'] <= x <= h['x1'] and h['y0'] <= y <= h['y1']:
                return h
        return None

    def _cv_click(self, cv, e):
        h = self._hit_at(cv, e.x, e.y)
        self._drag = None
        if os.environ.get('BWF_DBG'):
            log_boot('CLICK (%d,%d) hit=%s' % (e.x, e.y, h and h['kind']))
        if h is None:
            return
        try:
            if h['kind'] == 'row':
                self.on_feature_toggle(h['payload'])
            elif h['kind'] == 'drag':
                self._begin_drag(h.get('hwnd'), e)
            else:
                cmd = h.get('cmd')
                if cmd:
                    cmd()
        except Exception:
            import traceback
            log_boot('CLICK ERR ' + traceback.format_exc())

    def _begin_drag(self, hwnd, e):
        try:
            r = wintypes.RECT()
            _U32.GetWindowRect(hwnd, ctypes.byref(r))
            self._drag = (hwnd, e.x_root - r.left, e.y_root - r.top)
        except Exception:
            self._drag = None

    def _cv_drag(self, cv, e):
        d = getattr(self, '_drag', None)
        if not d:
            return
        hwnd, ox, oy = d
        try:
            _U32.SetWindowPos(hwnd, 0, e.x_root - ox, e.y_root - oy, 0, 0,
                              0x0001 | 0x0004 | 0x0010)   # NOSIZE|NOZORDER|NOACTIVATE
        except Exception:
            pass

    def _cv_release(self, cv, e):
        self._drag = None

    def _cv_motion(self, cv, e):
        h = self._hit_at(cv, e.x, e.y)
        try:
            cv.config(cursor='hand2' if h is not None else 'arrow')
        except Exception:
            pass
        if h is getattr(cv, '_bwf_hover', None):
            return
        old = getattr(cv, '_bwf_hover', None)
        cv._bwf_hover = h
        if old is not None:
            self._paint_hit(cv, old, False)
        if h is not None:
            self._paint_hit(cv, h, True)

    def _cv_leave(self, cv):
        old = getattr(cv, '_bwf_hover', None)
        cv._bwf_hover = None
        try:
            cv.config(cursor='arrow')
        except Exception:
            pass
        if old is not None:
            self._paint_hit(cv, old, False)

    def _paint_hit(self, cv, h, active):
        try:
            if h['kind'] == 'row':
                idx = h['payload']
                on = self.feat_vars[idx].get()
                if active:
                    cv.itemconfig(h['bg'], fill='#20362B' if on else C.PANEL_HI)
                    cv.itemconfig(h['num'], fill=C.GOLD)
                else:
                    cv.itemconfig(h['bg'], fill=C.PANEL_HI if on else C.PANEL)
                    cv.itemconfig(h['num'], fill=C.TEXT3)
            else:
                cv.itemconfig(h['rect'],
                              fill=h.get('hover_fill', C.BTN_HI) if active else h['fill'],
                              outline=h.get('hover_edge', C.GOLD) if active else h['edge'])
                if h.get('text'):
                    cv.itemconfig(h['text'],
                                  fill=h.get('hover_tfill', C.GOLD_HI) if active else h['tfill'])
        except Exception:
            pass

    def _rect_button(self, cv, x, y, w, h, text, cmd, key, accent=False, small=False,
                     parent_bind=None, extra_tags=()):
        """直角描边按钮，带 hover"""
        tag = f'btn_{key}'
        _tgs = (tag,) + tuple(extra_tags)
        edge = C.GOLD if accent else '#8A7448'
        fill = C.BTN
        tfill = C.GOLD_HI if accent else C.GOLD
        r = cv.create_rectangle(x, y, x + w, y + h, fill=fill, outline=edge, tags=_tgs)
        t = cv.create_text(x + w / 2, y + h / 2 + 1, text=text,
                           font=FONT_SMALL if small or not accent else FONT_NORMAL,
                           fill=tfill, tags=_tgs)
        self._hit_add(cv, x, y, x + w, y + h, 'btn', None,
                      cmd=cmd, rect=r, text=t, edge=edge, fill=fill, tfill=tfill, tag=tag)
        return tag

    # ---------- 无边框窗口 + 自绘标题栏 ----------
    def _hwnd_of(self, win):
        try:
            win.update_idletasks()
            h = _U32.GetParent(win.winfo_id())
            return h or win.winfo_id()
        except Exception:
            return 0

    def _strip_caption(self, win):
        """去掉系统白色标题栏，保留最小化/关闭能力"""
        try:
            hwnd = self._hwnd_of(win)
            if not hwnd:
                return 0
            st = _U32.GetWindowLongW(hwnd, _GWL_STYLE)
            st &= ~(_WS_CAPTION | _WS_THICKFRAME)
            _U32.SetWindowLongW(hwnd, _GWL_STYLE, st)
            _U32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, _SWP)
            win.update_idletasks()
            return hwnd
        except Exception:
            return 0

    def _apply_borderless(self, win, w, h):
        """去系统标题栏 + 校准客户区尺寸（去边框后 Tk 的边框计算会偏差）"""
        hwnd = self._strip_caption(win)

        def fit():
            try:
                self._strip_caption(win)
                tw, th = w, h
                for _ in range(4):
                    win.geometry(f"{tw}x{th}")
                    win.update_idletasks()
                    rc = wintypes.RECT()
                    _U32.GetClientRect(hwnd, ctypes.byref(rc))
                    cw = rc.right - rc.left
                    ch = rc.bottom - rc.top
                    dw, dh = cw - w, ch - h
                    if dw == 0 and dh == 0:
                        break
                    tw -= dw
                    th -= dh
            except Exception:
                pass

        fit()
        # 延迟兜底：只有尺寸确实不对才动，避免"本来对了又被改一次"造成可见跳动
        def check():
            try:
                rc = wintypes.RECT()
                _U32.GetClientRect(hwnd, ctypes.byref(rc))
                if (rc.right - rc.left, rc.bottom - rc.top) != (w, h):
                    fit()
            except Exception:
                pass
        try:
            win.after(120, check)
        except Exception:
            pass
        return hwnd

    def _draw_toolbar(self, cv, win, w, title, hwnd, th=None, on_close=None):
        """自绘标题栏：图标 + 标题 + 最小化 / 关闭，可拖动"""
        th = th or TITLE_H
        cv.create_rectangle(0, 0, w, th, fill=C.TB_BG, outline='')
        cv.create_line(0, th, w, th, fill=C.GOLD_DIM)
        cv.create_line(0, th - 1, w, th - 1, fill=C.LINE_SOFT)

        ip = _tb_icon()
        tx = 14
        if ip:
            try:
                img = tk.PhotoImage(file=ip)
                cv.create_image(tx, th // 2, image=img, anchor='w')
                img._keep = True
                if not hasattr(self, '_tb_imgs'):
                    self._tb_imgs = []
                self._tb_imgs.append(img)
                tx += 30
            except Exception:
                pass
        cv.create_text(tx, th // 2 + 1, text=title, font=("楷体", 13, "bold"),
                       fill=C.GOLD, anchor='w')

        # 右侧：关闭 / 最小化
        bw, bh = 34, th - 10
        by = (th - bh) // 2
        bx_close = w - 12 - bw
        bx_min = bx_close - bw - 4

        rc = cv.create_rectangle(bx_close, by, bx_close + bw, by + bh,
                                 fill=C.TB_BG, outline=C.TB_BG)
        tc = cv.create_text(bx_close + bw / 2, by + bh / 2 + 1, text="✕",
                            font=("Segoe UI", 11), fill=C.TEXT2)
        self._hit_add(cv, bx_close, by, bx_close + bw, by + bh, 'btn', None,
                      cmd=on_close or self.on_exit, rect=rc, text=tc, fill=C.TB_BG,
                      edge=C.TB_BG, tfill=C.TEXT2, hover_fill=C.TB_CLOSE_HF,
                      hover_edge=C.TB_CLOSE_ED, hover_tfill=C.TB_CLOSE_TF)

        rm = cv.create_rectangle(bx_min, by, bx_min + bw, by + bh,
                                 fill=C.TB_BG, outline=C.TB_BG)
        tm = cv.create_text(bx_min + bw / 2, by + bh / 2 + 1, text="—",
                            font=("Segoe UI", 11), fill=C.TEXT2)
        self._hit_add(cv, bx_min, by, bx_min + bw, by + bh, 'btn', None,
                      cmd=lambda w_=win: w_.iconify(), rect=rm, text=tm,
                      fill=C.TB_BG, edge=C.TB_BG, tfill=C.TEXT2,
                      hover_fill=C.BTN_HI, hover_edge=C.GOLD, hover_tfill=C.GOLD_HI)

        # 昼夜切换按钮
        bw2 = 40
        bx_th = bx_min - bw2 - 4
        tt = "昼" if C.THEME_NAME == 'night' else "夜"
        rt = cv.create_rectangle(bx_th, by, bx_th + bw2, by + bh,
                                 fill=C.TB_BG, outline=C.TB_BG)
        tt2 = cv.create_text(bx_th + bw2 / 2, by + bh / 2 + 1, text=tt,
                             font=("楷体", 11, "bold"), fill=C.GOLD)
        self._hit_add(cv, bx_th, by, bx_th + bw2, by + bh, 'btn', None,
                      cmd=self.toggle_theme, rect=rt, text=tt2,
                      fill=C.TB_BG, edge=C.TB_BG, tfill=C.GOLD,
                      hover_fill=C.BTN_HI, hover_edge=C.GOLD, hover_tfill=C.GOLD_HI)

        # 拖动区（标题栏其余部分）
        self._hit_add(cv, 0, 0, bx_th - 2, th, 'drag', None, hwnd=hwnd)

    def toggle_theme(self):
        detail = ''
        try:
            detail = self.cv.itemcget(self.tx_detail, 'text')
        except Exception:
            pass
        main_txt = getattr(self, 'status_main', '')
        cfg_idx = getattr(self, 'cfg_feature', None)
        cfg_open = (getattr(self, 'cfg_win', None) is not None
                    and self.cfg_win.winfo_exists())
        C.THEME_NAME = 'day' if C.THEME_NAME == 'night' else 'night'
        save_theme_pref(C.THEME_NAME)
        apply_theme(C.THEME_NAME)
        self.hide_config()
        self.hide_notice()
        self.draw_main()
        self.set_status(main_txt, detail)
        # 配置窗口开着的话，用新主题重开一次（旧窗口是旧配色）
        if cfg_open and cfg_idx is not None:
            self.root.after(80, lambda: self.open_config(cfg_idx))

    # ---------- 主界面 ----------
    def build_main_ui(self):
        W, H = MAIN_W, MAIN_H
        self.cv = tk.Canvas(self.root, width=W, height=H, highlightthickness=0,
                            bd=0, bg=C.INK)
        self.cv.pack(fill='both', expand=True)
        self._init_canvas(self.cv)
        self.draw_main()

    def draw_main(self):
        """绘制整个主界面（昼夜切换时全量重绘）"""
        W, H = MAIN_W, MAIN_H
        cv = self.cv
        cv.delete('all')
        cv._bwf_hits = []
        cv.config(bg=C.INK)
        self.root.config(bg=C.INK)
        self.feat_vars = []
        self.feat_items = []
        self._tb_imgs = []

        bgp = _ui_bg(W, H, os.path.join(UI_DIR, f'bg_main_{W}x{H}.png'))
        if bgp and os.path.exists(bgp):
            try:
                self._bg_img = tk.PhotoImage(file=bgp)
                self.cv.create_image(0, 0, image=self._bg_img, anchor='nw')
            except Exception:
                pass

        # ---- 标题栏（自绘）----
        self._draw_toolbar(self.cv, self.root, W, APP_NAME, self.hwnd)

        # ---- 标题区（居中）----
        cx = W / 2
        self.cv.create_text(cx, 80, text="不问凡尘", font=FONT_TITLE,
                            fill=C.GOLD_HI, anchor='center')
        self.cv.create_line(cx - 208, 103, cx - 148, 103, fill=C.GOLD_DIM)
        self.cv.create_line(cx + 148, 103, cx + 208, 103, fill=C.GOLD_DIM)
        self._diamond(self.cv, cx - 218, 103, 3, outline=C.GOLD_DIM)
        self._diamond(self.cv, cx + 218, 103, 3, outline=C.GOLD_DIM)
        self.cv.create_text(cx, 121, text=f"修  改  器    ·    {VERSION}",
                            font=("楷体", 13), fill=C.GOLD, anchor='center')

        # ---- 状态卡 ----
        sx, sy, sw_, sh = 40, 146, W - 80, 70
        self.cv.create_rectangle(sx, sy, sx + sw_, sy + sh, fill=C.PANEL, outline=C.LINE)
        self.cv.create_line(sx, sy, sx, sy + sh, fill=C.GOLD_DIM, width=2)
        self.dot = self.cv.create_oval(sx + 22, sy + 30, sx + 31, sy + 39,
                                       fill=C.RED, outline='')
        self.tx_status = self.cv.create_text(sx + 44, sy + 24, text=self.status_main,
                                             font=FONT_NORMAL, fill=C.TEXT, anchor='w')
        self.tx_detail = self.cv.create_text(sx + 44, sy + 47, text="",
                                             font=FONT_SMALL, fill=C.TEXT2, anchor='w')
        self._hit_add(cv, sx, sy, sx + sw_, sy + sh, 'btn', None,
                      cmd=self._on_status_click)
        self._rect_button(self.cv, sx + sw_ - 218, sy + 20, 88, 30, "说 明",
                          self.on_diag, 'diag', small=True)
        self._rect_button(self.cv, sx + sw_ - 122, sy + 20, 102, 30, "重新检测",
                          self.on_recheck, 'recheck', small=True)

        # ---- 功能列表标题 ----
        self.cv.create_text(40, 238, text="功 能 铭 刻", font=("楷体", 14, "bold"),
                            fill=C.GOLD, anchor='w')
        self.cv.create_text(W - 40, 239, text="勾选即启用 · 进游戏触发一次后可在配置中改写数值",
                            font=FONT_SMALL, fill=C.TEXT3, anchor='e')
        self.cv.create_line(40, 252, W - 40, 252, fill=C.LINE_SOFT)

        # ---- 分组切换（放标题下方，不挤列表） ----
        self.cur_group = 'old'
        self.tab_items = {}
        for k, (g, label) in enumerate([('old', '老版功能'), ('new', '新版功能'),
                                        ('items', '物品添加'), ('entity', '人物属性'),
                                        ('zj', '进阶功能')]):
            x0 = 40 + k * 96
            on = (g == 'old')
            tid = self.cv.create_rectangle(x0, 260, x0 + 88, 288,
                                           fill=(C.PANEL_HI if on else C.PANEL),
                                           outline=(C.GOLD if on else C.LINE_SOFT))
            ttx = self.cv.create_text(x0 + 44, 274, text=label,
                                      font=FONT_SMALL,
                                      fill=(C.GOLD_HI if on else C.TEXT3))
            self.tab_items[g] = (tid, ttx)
            self._hit_add(self.cv, x0, 260, x0 + 88, 288, 'tab', g,
                          cmd=(lambda gg=g: self._switch_group(gg)))

        # ---- 功能行 ----
        self.feat_vars = [tk.BooleanVar(value=False) for _ in FEATURES]
        self.feat_items = [None] * len(FEATURES)
        self.adv_inputs = {}
        self._row_entries = []
        self._layout_rows()
        self._apply_tabs()

        # ---- 底部 ----
        # 贴窗口底部：内容少时也不留大片空白
        by = max(getattr(self, '_list_bottom', 700) + 14, 736)
        self.cv.create_line(40, by, W - 40, by, fill=C.LINE_SOFT)
        self.cv.create_text(W / 2, by + 18,
                            text="先开游戏再开修改器 · 勾选后进游戏触发一次 · "
                                 "Ctrl+1 物品→99 ／ Ctrl+2 战斗中属性全满9999",
                            font=FONT_SMALL, fill=C.TEXT3)
        self._rect_button(self.cv, 40, by + 44, 112, 32, "免责声明",
                          self.on_disclaimer, 'disc', small=True)
        self._rect_button(self.cv, 160, by + 44, 112, 32, "更多资源",
                          self.on_resources, 'res', small=True)
        self._rect_button(self.cv, 280, by + 44, 112, 32, "检查更新",
                          self.on_check_update, 'upd', small=True)
        self._rect_button(self.cv, W - 176, by + 44, 136, 32, "退 出 修 改 器",
                          self.on_exit, 'exit', accent=True)

    def _build_feature_row(self, i, f, y, h):
        cv = self.cv
        x0, x1 = 40, MAIN_W - 40
        tag = f'row{i}'
        FTAGS = (tag, 'featrow')
        bg_id = cv.create_rectangle(x0, y, x1, y + h, fill=C.PANEL, outline='', tags=FTAGS)
        rowhit = self._hit_add(cv, x0, y, x1, y + h, 'row', i)
        bar = cv.create_rectangle(x0, y + 9, x0 + 3, y + h - 9,
                                  fill=C.GOLD_DIM, outline='', tags=FTAGS)
        bs = 18
        bx = x0 + 20
        byy = y + (h - bs) // 2
        box = cv.create_rectangle(bx, byy, bx + bs, byy + bs, fill='',
                                  outline=C.GOLD_DIM, width=1, tags=FTAGS)
        tick = cv.create_line(bx + 4, byy + 9, bx + 8, byy + 13, bx + 14, byy + 5,
                              fill=C.INK, width=2, state='hidden', tags=FTAGS)
        name = cv.create_text(bx + bs + 18, y + h / 2 + 1, text=f["name"],
                              font=FONT_NORMAL, fill=C.TEXT, anchor='w', tags=FTAGS)
        num = cv.create_text(x1 - 104, y + h / 2 + 1, text="%02d" % (i + 1),
                             font=("Consolas", 9), fill=C.TEXT3, anchor='e', tags=FTAGS)
        rowhit['bg'] = bg_id
        rowhit['num'] = num
        # advf：内联数值输入 + 执行按钮
        if f.get("kind") == "advf":
            mode = f.get("adv_mode", "toggle")
            impl = f.get("adv_impl", "todo")
            usable = (impl != "todo")
            if mode in ("value", "applyv", "togglev"):
                var = tk.StringVar(value=str(f.get("adv_default", 0)))
                cv.create_text(x1 - 214, y + h / 2 + 1,
                               text="%s" % f.get("adv_unit", ""),
                               font=FONT_SMALL, fill=C.TEXT3, anchor='e',
                               tags=FTAGS)
                ent = tk.Entry(self.root, textvariable=var, font=FONT_SMALL,
                               bg=(C.ENTRY_BG if usable else C.PANEL),
                               fg=(C.ENTRY_FG if usable else C.TEXT3),
                               insertbackground=C.GOLD_HI, relief='flat', bd=0,
                               justify='center', state=('normal' if usable else 'disabled'))
                cv.create_window(x1 - 208, y + h / 2 - 1, window=ent,
                                 width=86, height=24, tags=FTAGS)
                self.adv_inputs[i] = (var, f)
            btn = "开 关" if mode == "toggle" else ("设 置" if mode in ("value", "applyv") else "执 行")
            self._rect_button(cv, x1 - 96, y + (h - 26) // 2, 80, 26, btn,
                              (lambda idx=i: self.on_adv_exec(idx)), f'adv{i}',
                              small=True, accent=usable, extra_tags=('featrow',))
        # 配置按钮最后登记 -> 命中测试倒序查找时优先于整行
        elif f["values"] or f.get("kind") in ("bag", "cult", "items", "adv"):
            self._rect_button(cv, x1 - 90, y + (h - 28) // 2, 74, 28, "配 置",
                              (lambda idx=i: self.open_config(idx)), f'cfg{i}', small=True,
                              extra_tags=('featrow',))
        return {'bg': bg_id, 'bar': bar, 'box': box, 'tick': tick, 'name': name, 'num': num}

    def _layout_rows(self):
        """按 cur_group 只画可见的行（不画的存 None），避免靠 hidden 造成按钮悬空"""
        cv = self.cv
        for w in getattr(self, '_row_entries', ()):
            try:
                w.destroy()
            except Exception:
                pass
        self._row_entries = []
        cv.delete('featrow')
        self.adv_inputs = {}
        # 清掉行/行内按钮的命中项，保留标题栏、tab、底部按钮
        cv._bwf_hits = [h for h in cv._bwf_hits
                        if h.get('kind') != 'row'
                        and not str(h.get('tag', '')).startswith(('btn_cfg', 'btn_adv'))]
        self.feat_items = [None] * len(FEATURES)
        if self.cur_group in ('items', 'entity', 'zj'):
            self._list_bottom = 640
            if self.cur_group == 'items':
                self._draw_items_page()
            elif self.cur_group == 'entity':
                self._draw_entity_page()
            else:
                self._draw_zj_page()
            return
        y = 298
        ROW_H, GAP = 34, 2
        for i, f in enumerate(FEATURES):
            if self.cur_group != 'all' and f.get('group') != self.cur_group:
                continue
            self.feat_items[i] = self._build_feature_row(i, f, y, ROW_H)
            if self.feat_vars[i].get():
                self._paint_feature(i, True)
            y += ROW_H + GAP
        self._list_bottom = y

    # ---------- 进阶功能页（来自另一套实现，进程内直调） ----------
    ZJ_GROUPS = [
        ('状态', [
            ('basic.infinite_health', '无限生命'),
            ('basic.infinite_stamina', '无限精力'),
            ('basic.freeze_world_time', '锁定世界时间'),
            ('basic.interaction_uses', 'NPC 互动次数不减'),
            ('basic.infinite_exploration_exp', '无限探索属性经验'),
            ('basic.harvest_multiplier', '采集倍率'),
            ('basic.harvest_no_cooldown', '采集冷却始终为零'),
            ('basic.harvest_reset', '清除当前场景采集冷却'),
            ('basic.experience_multiplier', '经验倍率（修为）'),
        ]),
        ('结算', [
            ('basic.learn_inventory', '自动学习背包可学功法'),
            ('basic.complete_dual', '自动双修成功结算'),
            ('basic.complete_pill', '自动炼丹成功结算'),
            ('basic.complete_artifact', '炼器得分变动后设为 999'),
        ]),
        ('数值', [
            ('basic.alchemy_exp', '炼器经验'),
            ('basic.alchemy_talent_points', '炼器天赋点'),
            ('basic.pill_exp', '炼丹经验'),
            ('basic.lifespan', '寿元'),
            ('character.alignment', '善恶值'),
            ('character.attribute', '角色属性（逐项设置）'),
            ('character.reputation', '宗门 / 城镇声望'),
        ]),
        ('法宝', [
            ('artifact.attribute', '法宝实例属性'),
            ('artifact.affix', '法宝词条'),
            ('artifact.quality', '法宝品质'),
        ]),
        ('NPC', [
            ('npc.attribute', 'NPC 属性'),
            ('npc.intimacy', 'NPC 好感度'),
            ('npc.max_intimacy', 'NPC 好感度上限'),
            ('npc.add_skill', '添加 NPC 功法'),
            ('npc.remove_skill', '移除 NPC 功法'),
        ]),
    ]
    ZJ_PAGE = 9                      # 组内分页，状态组 13 项分 2 页

    # 轮询类开关：configure 只登记状态，真正生效靠心跳在游戏里触发
    ZJ_POLLING = {
        'basic.complete_dual', 'basic.complete_pill', 'basic.complete_artifact',
        'basic.learn_inventory',
        'basic.infinite_exploration_exp', 'basic.infinite_health',
        'basic.infinite_stamina', 'basic.infinite_mana', 'basic.interaction_uses',
        'basic.harvest_no_cooldown', 'basic.freeze_world_time',
    }

    # 复合参数项：点【配 置】弹表单
    ZJ_COMPLEX = {
        'character.attribute', 'character.reputation',
        'artifact.attribute', 'artifact.affix', 'artifact.quality',
        'npc.attribute', 'npc.intimacy', 'npc.max_intimacy',
        'npc.add_skill', 'npc.remove_skill',
    }

    def _zj_spec(self, fid):
        for _g, rows in self.ZJ_GROUPS:
            for f, nm in rows:
                if f == fid:
                    return nm
        return fid

    def _zj_kind(self, fid):
        """bool / number / int / none / complex"""
        if fid in self.ZJ_COMPLEX:
            return 'complex'
        try:
            cache = getattr(self, '_zj_feat_cache', None)
            if cache is None:
                import zj_engine
                cache = {f: ps for f, nm, ps, ok in zj_engine.features()}
                self._zj_feat_cache = cache
            for f, ps in cache.items():
                if f != fid:
                    continue
                if not ps:
                    return 'none'
                if 'enabled' in ps:
                    return 'bool'
                t = (ps.get('value') or {}).get('type')
                return t if t in ('number', 'int') else 'none'
        except Exception:
            pass
        return 'none'

    def _draw_zj_page(self):
        cv = self.cv
        try:
            import zj_engine  # noqa: F401
        except Exception as e:
            cv.create_text(360, 420, text='进阶模块加载失败：%s' % e,
                           font=FONT_NORMAL, fill=C.RED, tags=('featrow',))
            self._list_bottom = 640
            return

        # 连接状态已经并到顶部状态卡，这里直接从分组条开始
        x = 40
        for g, _rows in self.ZJ_GROUPS:
            w = 12 + len(g) * 13
            sel = (g == self.zj_group)
            cv.create_rectangle(x, 300, x + w, 326,
                                fill=(C.PANEL_HI if sel else C.PANEL),
                                outline=(C.GOLD if sel else C.LINE_SOFT),
                                tags=('featrow',))
            cv.create_text(x + w / 2, 313, text=g, font=FONT_SMALL,
                           fill=(C.GOLD_HI if sel else C.TEXT3), tags=('featrow',))
            self._hit_add(cv, x, 300, x + w, 326, 'btn', None, tag='zjgrp',
                          cmd=(lambda gg=g: self._zj_set_group(gg)))
            x += w + 6

        # 行
        rows = []
        for g, rr in self.ZJ_GROUPS:
            if g == self.zj_group:
                rows = rr
                break
        self.zj_inputs = {}
        y = 334
        if self.zj_group == 'NPC':
            y = self._draw_npc_selector(cv)
        elif self.zj_group == '法宝':
            y = self._draw_art_selector(cv)
        # 状态组合并后有 13 项，一屏放不下，按页切
        total_pages = max(1, (len(rows) + self.ZJ_PAGE - 1) // self.ZJ_PAGE)
        self.zj_page = min(getattr(self, 'zj_page', 0), total_pages - 1)
        page_rows = rows[self.zj_page * self.ZJ_PAGE:(self.zj_page + 1) * self.ZJ_PAGE]
        for fid, name in page_rows:
            bad = fid in getattr(self, 'zj_failed', ())
            cv.create_rectangle(40, y, 680, y + 30, fill=C.PANEL, outline='', tags=('featrow',))
            cv.create_text(52, y + 15, text=name + ('（当前版本不适用）' if bad else ''),
                           font=FONT_SMALL, fill=(C.TEXT3 if bad else C.TEXT),
                           anchor='w', tags=('featrow',))
            kind = self._zj_kind(fid)
            if bad:
                cv.create_text(598, y + 15, text='不可用', font=FONT_SMALL,
                               fill=C.TEXT3, anchor='w', tags=('featrow',))
                y += 34
                continue
            if kind == 'bool':
                st = bool(self.zj_state.get(fid))
                if st:
                    txt = '待触发' if fid in self.ZJ_POLLING else '已开启'
                else:
                    txt = '已关闭'
                self._rect_button(cv, 588, y + 2, 84, 26, txt,
                                  (lambda f=fid: self._zj_toggle(f)), 'zjb%d' % abs(hash(fid)),
                                  small=True, accent=st, extra_tags=('featrow',))
            elif kind in ('number', 'int'):
                var = tk.StringVar(value=str(self.zj_state.get(fid + ':v', '')))
                ent = tk.Entry(self.root, textvariable=var, font=FONT_SMALL,
                               bg=C.ENTRY_BG, fg=C.ENTRY_FG, insertbackground=C.GOLD_HI,
                               relief='flat', bd=0, justify='center')
                cv.create_rectangle(500, y + 3, 584, y + 27, fill=C.PANEL,
                                    outline=C.GOLD, tags=('featrow',))
                cv.create_window(542, y + 15, window=ent, width=76, height=22,
                                 tags=('featrow',))
                self._row_entries.append(ent)
                self.zj_inputs[fid] = var
                self._rect_button(cv, 596, y + 2, 76, 26, '设 置',
                                  (lambda f=fid: self._zj_set(f)), 'zjs%d' % abs(hash(fid)),
                                  small=True, accent=True, extra_tags=('featrow',))
            elif kind == 'complex':
                self._rect_button(cv, 596, y + 2, 76, 26, '配 置',
                                  (lambda f=fid: self._zj_complex(f)), 'zjc%d' % abs(hash(fid)),
                                  small=True, extra_tags=('featrow',))
            else:
                self._rect_button(cv, 596, y + 2, 76, 26, '执 行',
                                  (lambda f=fid: self._zj_run(f)), 'zjr%d' % abs(hash(fid)),
                                  small=True, accent=True, extra_tags=('featrow',))
            y += 34
        if total_pages > 1:
            cv.create_text(360, y + 6, text='第 %d/%d 页 · 共 %d 项'
                           % (self.zj_page + 1, total_pages, len(rows)),
                           font=FONT_SMALL, fill=C.TEXT3, tags=('featrow',))
            self._rect_button(cv, 40, y + 18, 64, 26, '上一页',
                              lambda: self._zj_flip(-1), 'zprev', small=True,
                              extra_tags=('featrow',))
            self._rect_button(cv, 112, y + 18, 64, 26, '下一页',
                              lambda: self._zj_flip(1), 'znext', small=True,
                              extra_tags=('featrow',))
            y += 50
        self._list_bottom = min(y + 2, 700)

    def _draw_npc_selector(self, cv):
        """NPC 组顶部：先选目标 NPC，下面 5 项都作用于它"""
        import tkinter.ttk as ttk
        cv.create_text(40, 349, text='目标 NPC', font=FONT_SMALL, fill=C.GOLD_HI,
                       anchor='w', tags=('featrow',))
        lst = self.zj_npc_list
        if not lst:
            self._rect_button(cv, 104, 337, 96, 26, '读取 NPC',
                              self._zj_load_npcs, 'npcload', small=True,
                              accent=True, extra_tags=('featrow',))
            cv.create_text(212, 349, text='点左边读一次（约 3 秒，读完会缓存）',
                           font=FONT_SMALL, fill=C.TEXT3, anchor='w',
                           tags=('featrow',))
            return 372

        kw = self.zj_npc_kw or ''
        shown = [x for x in lst
                 if not kw or kw.lower() in (x.get('name') or '').lower()]
        self._rect_button(cv, 104, 337, 56, 26, '刷新',
                          self._zj_load_npcs, 'npcload', small=True,
                          extra_tags=('featrow',))
        # 搜索框
        cv.create_rectangle(168, 337, 316, 363, fill=C.PANEL, outline=C.GOLD,
                            tags=('featrow',))
        kwvar = tk.StringVar(value=kw)
        kwent = tk.Entry(self.root, textvariable=kwvar, font=FONT_SMALL,
                         bg=C.ENTRY_BG, fg=C.ENTRY_FG, insertbackground=C.GOLD_HI,
                         relief='flat', bd=0)
        cv.create_window(242, 350, window=kwent, width=140, height=22,
                         tags=('featrow',))
        self._row_entries.append(kwent)
        # 回车才过滤：实时过滤会重画整页，输入框焦点会丢
        kwent.bind('<Return>', lambda e, v=kwvar: self._zj_npc_search(v.get()))
        # 下拉
        labels = ['%s · %s' % (x.get('name') or '?',
                               x.get('realm_detail') or x.get('realm') or '')
                  for x in shown]
        cb = ttk.Combobox(self.root, values=labels, state='readonly',
                          font=FONT_SMALL, height=20)
        idx = 0
        for i, x in enumerate(shown):
            if x.get('eid') == self.zj_npc_eid:
                idx = i
                break
        if labels:
            cb.current(idx)
            self.zj_npc_eid = shown[idx].get('eid') or ''
        cb.bind('<<ComboboxSelected>>',
                lambda e, ss=shown, w=cb: self._zj_npc_pick(ss, w.current()))
        cv.create_window(470, 350, window=cb, width=290, height=26,
                         tags=('featrow',))
        cv.create_text(624, 380, text='%d / %d' % (len(shown), len(lst)),
                       font=FONT_SMALL, fill=C.TEXT3, anchor='w', tags=('featrow',))
        return 372

    def _draw_art_selector(self, cv):
        """法宝组顶部：先选一件法宝，下面 3 项都作用于它"""
        import tkinter.ttk as ttk
        cv.create_text(40, 349, text='目标法宝', font=FONT_SMALL, fill=C.GOLD_HI,
                       anchor='w', tags=('featrow',))
        lst = self.zj_art_list
        if not lst:
            self._rect_button(cv, 104, 337, 96, 26, '读取法宝',
                              self._zj_load_arts, 'artload', small=True,
                              accent=True, extra_tags=('featrow',))
            cv.create_text(212, 349, text='点左边读一次背包里的法宝',
                           font=FONT_SMALL, fill=C.TEXT3, anchor='w',
                           tags=('featrow',))
            return 372

        self._rect_button(cv, 104, 337, 56, 26, '刷新',
                          self._zj_load_arts, 'artload', small=True,
                          extra_tags=('featrow',))
        labels = ['%s%s  [uid %s]' % ('★' if x.get('is_equipped') else '',
                                      x.get('name') or '?', x.get('uid'))
                  for x in lst]
        cb = ttk.Combobox(self.root, values=labels, state='readonly',
                          font=FONT_SMALL, height=20)
        idx = 0
        for i, x in enumerate(lst):
            if x.get('uid') == self.zj_art_uid:
                idx = i
                break
        if labels:
            cb.current(idx)
            self.zj_art_uid = lst[idx].get('uid')
        cb.bind('<<ComboboxSelected>>',
                lambda e, ss=lst, w=cb: self._zj_art_pick(ss, w.current()))
        cv.create_window(400, 350, window=cb, width=250, height=26,
                         tags=('featrow',))
        d = self.zj_art_detail or {}
        info = ''
        if d:
            if d.get('custom'):
                info = '祭炼 %s · 属性 %d 条 · 词条 %d 条（可改）' % (
                    d.get('tier', '?'), len(d.get('attributes') or []),
                    len(d.get('affixes') or []))
            else:
                info = '预设法宝 · 属性只读（没祭炼过，改不了）'
        cv.create_text(534, 350, text=info or '未读取详情',
                       font=FONT_SMALL, fill=C.TEXT3, anchor='w', tags=('featrow',))
        return 372

    def _zj_load_arts(self):
        if not getattr(self, 'zj_connected', False):
            self.set_status(detail='先等游戏连上')
            return
        self.set_status(detail='正在读取法宝列表…')
        self.zj_art_list = None

        def work():
            try:
                import zj_engine as Z
                inv, err = Z.inventory()
            except Exception as e:
                inv, err = None, str(e)
            if err:
                self.task_q.put(('zj_arts', ([], err)))
                return
            arts = [x for x in (inv or [])
                    if 'Artifact' in str(x.get('runtime_class', ''))]
            self.task_q.put(('zj_arts', (arts, '')))
        threading.Thread(target=work, daemon=True).start()

    def _zj_art_pick(self, shown, idx):
        if not (0 <= idx < len(shown)):
            return
        self.zj_art_uid = shown[idx].get('uid')
        self.zj_art_detail = None
        self._layout_rows()
        self.set_status(detail='正在读取法宝详情…')
        uid = self.zj_art_uid

        def work():
            try:
                import zj_engine as Z
                d, err = Z.artifact_details(uid)
            except Exception as e:
                d, err = None, str(e)
            self.task_q.put(('zj_artdetail', (d, err or '')))
        threading.Thread(target=work, daemon=True).start()

    def _zj_load_npcs(self):
        if not getattr(self, 'zj_connected', False):
            self.set_status(detail='先点【连接游戏】')
            return
        self.set_status(detail='正在读取 NPC 列表…')
        self.zj_npc_list = None

        def work():
            try:
                import zj_engine as Z
                lst, err = Z.npcs()
            except Exception as e:
                lst, err = None, str(e)
            self.task_q.put(('zj_npcs', (lst or [], err or '')))
        threading.Thread(target=work, daemon=True).start()

    def _zj_npc_search(self, kw):
        self.zj_npc_kw = (kw or '').strip()
        self._layout_rows()

    def _zj_npc_pick(self, shown, idx):
        if 0 <= idx < len(shown):
            self.zj_npc_eid = shown[idx].get('eid') or ''
            nm = shown[idx].get('name') or ''
            self.set_status(detail='目标 NPC：%s' % nm)

    def _zj_set_group(self, g):
        self.zj_group = g
        self.zj_page = 0
        self._layout_rows()

    def _zj_flip(self, d):
        self.zj_page = max(0, getattr(self, 'zj_page', 0) + d)
        self._layout_rows()

    def _zj_connect(self, auto=False):
        if getattr(self, '_zj_connecting', False):
            return
        self._zj_connecting = True
        self.zj_conn_msg = '正在连接…'
        self._layout_rows()
        if auto:
            self.set_status(detail='进阶功能：正在连接游戏…')

        def work():
            try:
                import zj_engine as Z
                ok, msg = Z.connect(lambda m: None)
            except Exception as e:
                ok, msg = False, str(e)
            self.task_q.put(('zj_conn', (ok, msg)))
        threading.Thread(target=work, daemon=True).start()

    def _zj_toggle(self, fid):
        nxt = not bool(self.zj_state.get(fid))
        self._zj_send(fid, '开' if nxt else '关', enabled=nxt)

    def _zj_set(self, fid):
        var = self.zj_inputs.get(fid)
        if var is None:
            self.set_status(detail='输入框还没准备好')
            return
        txt = var.get().strip()
        if not txt:
            self.set_status(detail='先填数值')
            return
        kind = self._zj_kind(fid)
        try:
            v = int(txt) if kind == 'int' else float(txt)
        except ValueError:
            self.set_status(detail='数值格式不对')
            return
        self.zj_state[fid + ':v'] = txt
        self._zj_send(fid, '设置 %s' % txt, value=v)

    def _zj_run(self, fid):
        self._zj_send(fid, '执行')

    def _zj_send(self, fid, label, **params):
        name = self._zj_spec(fid)
        self.set_status(detail='%s：%s 中…' % (name, label))
        self._layout_rows()

        def work():
            try:
                import zj_engine as Z
                ok, r = Z.command(fid, **params)
            except Exception as e:
                ok, r = False, str(e)
            self.task_q.put(('zj_done', (fid, name, label, ok, r)))
        threading.Thread(target=work, daemon=True).start()

    ZJ_FORM = {
        'character.attribute': [('attr', '属性', 'attr'), ('value', '数值', 'value')],
        # 后端的 kind 是中文「宗门/城镇」，且要和 target_id 配套，所以合成一项选
        'character.reputation': [('rep', '目标', 'rep2'), ('value', '数值', 'value')],
        # 法宝目标由页面顶部选，属性/槽位只能从该法宝已有条目里挑
        'artifact.attribute': [('attr', '属性', 'artattr'), ('value', '数值', 'value')],
        'artifact.affix': [('slot', '词条槽', 'artslot'), ('affix', '词条', 'affix')],
        'artifact.quality': [('quality', '品质', 'quality')],
        'npc.attribute': [('attr', '属性', 'attr'), ('value', '数值', 'value')],
        'npc.intimacy': [('value', '好感度', 'value')],
        'npc.max_intimacy': [('value', '好感度上限', 'value')],
        'npc.add_skill': [('skill', '功法', 'skill'), ('kind', '类别', 'skillkind')],
        'npc.remove_skill': [('skill', '功法', 'skill'), ('kind', '类别', 'skillkind')],
    }

    def _zj_choices(self, src):
        """返回 [(显示文本, 值)]"""
        try:
            import zj_engine as Z
            if src == 'artattr':
                d = getattr(self, 'zj_art_detail', None) or {}
                return [('%s（当前 %s）' % (x.get('name', '?'), x.get('value')),
                         x.get('attribute_id'))
                        for x in (d.get('attributes') or [])]
            if src == 'artslot':
                d = getattr(self, 'zj_art_detail', None) or {}
                rows = d.get('affixes') or []
                return [('槽 %s · %s' % (x.get('slot'),
                                        (x.get('description') or '')[:18]), x.get('slot'))
                        for x in rows]
            if src == 'attr':
                return [(x['name'], x['id']) for x in Z.attribute_catalog()]
            if src == 'affix':
                return [(x['name'], x['id']) for x in Z.artifact_passives()]
            if src == 'skill':
                return [(x['name'], x['id']) for x in Z.npc_skills()]
            if src == 'repkind':
                return [('宗门', 'sect'), ('城镇', 'town')]
            if src == 'reptarget':
                return [(x.get('name') or str(x.get('id')), x.get('id'))
                        for x in Z.reputation_targets()]
            if src == 'rep2':
                out = []
                for x in Z.reputation_targets():
                    lo, hi = x.get('minimum'), x.get('maximum')
                    out.append(('%s · %s（%s ~ %s）' % (x['kind'], x['name'], lo, hi),
                                (x['kind'], x['target_id'])))
                return out
            if src == 'skillkind':
                return [('心法', '心法'), ('功法', '功法')]
            if src == 'quality':
                return [(str(i), i) for i in range(6)]
            if src == 'slot':
                return [(str(i), i) for i in range(4)]
        except Exception:
            pass
        return []

    def _show_zj_form(self, fid, name, mode, opts, err):
        if err:
            self.set_status(detail='%s：%s' % (name, err))
            return
        if mode in ('uids', 'npcs') and not opts:
            self.set_status(detail='%s：没读到可选项（先进存档并点【重新连接】）' % name)
            return
        import tkinter.ttk as ttk
        spec = self.ZJ_FORM.get(fid) or []
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.title(name)
        win.configure(bg=C.PANEL)
        win.resizable(False, False)
        win.transient(self.root)

        pad = 16
        cv = tk.Canvas(win, width=460, height=10, bg=C.PANEL, highlightthickness=0)
        cv.pack()

        # 标题区
        cv.create_text(pad, 22, text=name, font=FONT_NORMAL, fill=C.GOLD_HI, anchor='w')
        cv.create_line(pad, 38, 460 - pad, 38, fill=C.LINE_SOFT)

        entries = {}
        combos = {}
        y = 56
        for key, label, src in spec:
            cv.create_text(pad, y + 10, text=label, font=FONT_SMALL,
                           fill=C.TEXT2, anchor='w')
            if src in ('value',):
                var = tk.StringVar(value=str(self.zj_state.get(fid + ':' + key, '')))
                w = tk.Entry(win, textvariable=var, font=FONT_SMALL, bg=C.ENTRY_BG,
                             fg=C.ENTRY_FG, insertbackground=C.GOLD_HI,
                             relief='flat', bd=0, justify='center')
                cv.create_window(240, y + 10, window=w, width=200, height=24)
                entries[key] = var
            else:
                if src == 'uid':
                    pairs = [(t, v) for t, v in opts]
                elif src == 'npc':
                    pairs = [(t, v) for t, v in opts]
                else:
                    pairs = self._zj_choices(src)
                if not pairs:
                    pairs = [('（无可用项）', '')]
                vals = [t for t, _ in pairs]
                # NPC 有一千多个，下拉框给高一点，方便翻找
                cb = ttk.Combobox(win, values=vals, state='readonly',
                                  font=FONT_SMALL, width=30, height=22)
                if vals:
                    cb.current(0)
                cv.create_window(240, y + 10, window=cb, width=200, height=26)
                combos[key] = (cb, pairs)
            y += 34

        # 底部按钮
        bar_y = y + 8
        cv.config(height=bar_y + 52)

        def do_ok():
            params = {}
            try:
                for key, label, src in spec:
                    if key in entries:
                        txt = entries[key].get().strip()
                        if not txt:
                            raise ValueError('「%s」不能为空' % label)
                        if src == 'value':
                            params['value'] = float(txt) if '.' in txt else int(txt)
                        else:
                            params[key] = int(txt)
                    else:
                        cb, pairs = combos[key]
                        idx = cb.current()
                        if idx < 0:
                            raise ValueError('请选择「%s」' % label)
                        v = pairs[idx][1]
                        if src in ('attr', 'artattr'):
                            params['attribute_id'] = v
                        elif src == 'affix':
                            params['affix_id'] = v
                        elif src == 'skill':
                            params['skill_id'] = v
                        elif src == 'uid':
                            params['uid'] = v
                        elif src == 'npc':
                            params['npc_eid'] = v
                        elif src == 'quality':
                            params['quality_id'] = v
                        elif src in ('slot', 'artslot'):
                            params['slot'] = v
                        elif src == 'repkind':
                            params['kind'] = v
                        elif src == 'reptarget':
                            params['target_id'] = v
                        elif src == 'rep2':
                            params['kind'], params['target_id'] = v
                        elif src == 'skillkind':
                            params['kind'] = v
            except ValueError as e:
                self.set_status(detail=str(e))
                return
            if fid.startswith('artifact.'):
                if not getattr(self, 'zj_art_uid', None):
                    self.set_status(detail='先在页面上方选一件法宝')
                    return
                params['uid'] = self.zj_art_uid
            # NPC 类的目标取页面顶部选好的那个
            if fid.startswith('npc.'):
                eid = getattr(self, 'zj_npc_eid', '')
                if not eid:
                    self.set_status(detail='先在页面上方选一个 NPC')
                    return
                params['npc_eid'] = eid
            # 记住数值
            for k, var in entries.items():
                self.zj_state[fid + ':' + k] = var.get().strip()
            win.destroy()
            self._zj_send(fid, '提交', **params)

        def close():
            win.destroy()

        # 用 canvas 画按钮
        def btn(x, w, text, cmd, accent=False):
            r = cv.create_rectangle(x, bar_y, x + w, bar_y + 32,
                                    fill=(C.BTN_HI if accent else C.BTN),
                                    outline=(C.GOLD if accent else C.LINE))
            t = cv.create_text(x + w / 2, bar_y + 16, text=text, font=FONT_SMALL,
                               fill=(C.GOLD_HI if accent else C.TEXT2))
            for it in (r, t):
                cv.tag_bind(it, '<Button-1>', lambda e, c=cmd: c())
                cv.tag_bind(it, '<Enter>', lambda e, rr=r, aa=accent:
                            cv.itemconfig(rr, outline=C.GOLD_HI))
                cv.tag_bind(it, '<Leave>', lambda e, rr=r, aa=accent:
                            cv.itemconfig(rr, outline=(C.GOLD if aa else C.LINE)))

        btn(240, 96, '取 消', close)
        btn(344, 100, '执 行', do_ok, accent=True)

        win.update_idletasks()
        w, h = 460, bar_y + 52
        rx = self.root.winfo_rootx() + (MAIN_W - w) // 2
        ry = self.root.winfo_rooty() + 120
        win.geometry('%dx%d+%d+%d' % (w, h, rx, ry))
        win.deiconify()
        win.grab_set()

    def _zj_confirm(self, fid, name, mode, opts, err):
        self._show_zj_form(fid, name, mode, opts, err)

    def _zj_complex(self, fid):
        """复合参数项：读列表 → 选目标 → 填值"""
        name = self._zj_spec(fid)
        self.set_status(detail='%s：正在读取可选项…' % name)

        def work():
            try:
                import zj_engine as Z
                if fid in ('artifact.attribute', 'artifact.affix', 'artifact.quality'):
                    # 法宝在页面顶部选好了，这里只弹该法宝已有的属性/词条
                    if not getattr(self, 'zj_art_uid', None):
                        self.task_q.put(('zj_form', (fid, name, 'art', [],
                                                     '先在页面上方选一件法宝')))
                        return
                    d0 = self.zj_art_detail or {}
                    if fid in ('artifact.attribute', 'artifact.affix') and d0 and not d0.get('custom'):
                        self.task_q.put(('zj_form', (fid, name, 'art', [],
                                                     '这是预设法宝（没祭炼过），属性和词条只读；'
                                                     '只有自己祭炼出来的法宝才可改')))
                        return
                    if fid != 'artifact.quality' and not (self.zj_art_detail or {}).get('attributes'):
                        # 详情还没读或没有可改属性，先拉一次
                        d, err = Z.artifact_details(self.zj_art_uid)
                        if err:
                            self.task_q.put(('zj_form', (fid, name, 'art', [], err)))
                            return
                        self.zj_art_detail = d
                    self.task_q.put(('zj_form', (fid, name, 'art', [], '')))
                elif fid.startswith('npc.'):
                    lst, err = Z.npcs()
                    if err:
                        self.task_q.put(('zj_form', (fid, name, 'npcs', [], err)))
                        return
                    opts = []
                    for x in (lst or []):
                        eid = x.get('eid') or x.get('entity_id') or x.get('id')
                        nm = x.get('name') or x.get('display_name') or str(eid)
                        extra = x.get('realm_detail') or x.get('realm') or ''
                        opts.append(('%s · %s' % (nm, extra) if extra else nm, eid))
                    self.task_q.put(('zj_form', (fid, name, 'npcs', opts, '')))
                else:
                    self.task_q.put(('zj_form', (fid, name, 'attrs', [], '')))
            except Exception as e:
                self.task_q.put(('zj_form', (fid, name, 'attrs', [], str(e))))
        threading.Thread(target=work, daemon=True).start()

    # ---------- 物品添加页 ----------
    ITEM_PAGE_SIZE = 11

    def _load_item_catalog(self):
        if getattr(self, '_item_cat', None):
            return self._item_cat
        try:
            path = self._items_json_path()
            with open(path, encoding='utf-8') as fp:
                self._item_cat = json.load(fp).get('items') or []
        except Exception:
            self._item_cat = []
        return self._item_cat

    def _draw_items_page(self):
        cv = self.cv
        items = self._load_item_catalog()
        if not hasattr(self, 'item_cnt'):
            self.item_page = 0
            self.item_cat = '全部'
            self.item_kw = ''
            self.item_cnt = tk.StringVar(value='1')
        cats = ['全部'] + sorted({it.get('c', '') for it in items if it.get('c')})
        # 分类条
        x = 40
        y = 302
        for c in cats[:9]:
            w = 8 + len(c) * 13
            on = (c == self.item_cat)
            cv.create_rectangle(x, y, x + w, y + 26,
                                fill=(C.PANEL_HI if on else C.PANEL),
                                outline=(C.GOLD if on else C.LINE_SOFT), tags=('featrow',))
            cv.create_text(x + w / 2, y + 13, text=c, font=FONT_SMALL,
                           fill=(C.GOLD_HI if on else C.TEXT3), tags=('featrow',))
            self._hit_add(cv, x, y, x + w, y + 26, 'btn', None, tag='itemcat',
                          cmd=(lambda cc=c: self._item_set_cat(cc)))
            x += w + 6
        # 数量输入（带边框 + 高亮标签）
        cv.create_rectangle(40, 336, 196, 362, fill=C.PANEL, outline=C.GOLD,
                            width=1, tags=('featrow',))
        cv.create_text(48, 349, text='数量', font=FONT_SMALL, fill=C.GOLD_HI,
                       anchor='w', tags=('featrow',))
        ent = tk.Entry(self.root, textvariable=self.item_cnt, font=FONT_NORMAL,
                       bg=C.ENTRY_BG, fg=C.ENTRY_FG, insertbackground=C.GOLD_HI,
                       relief='flat', bd=0, justify='center')
        cv.create_window(164, 349, window=ent, width=60, height=24, tags=('featrow',))
        self._row_entries.append(ent)
        # 搜索框（带边框 + 放大镜符号）
        cv.create_rectangle(206, 336, 470, 362, fill=C.PANEL, outline=C.GOLD,
                            width=1, tags=('featrow',))
        cv.create_text(216, 349, text='搜索', font=FONT_SMALL, fill=C.GOLD_HI,
                       anchor='w', tags=('featrow',))
        kwvar = tk.StringVar(value=self.item_kw)
        kwent = tk.Entry(self.root, textvariable=kwvar, font=FONT_NORMAL,
                         bg=C.ENTRY_BG, fg=C.ENTRY_FG, insertbackground=C.GOLD_HI,
                         relief='flat', bd=0)
        cv.create_window(378, 349, window=kwent, width=170, height=24, tags=('featrow',))
        self._row_entries.append(kwent)
        kwvar.trace_add('write', lambda *a: self._item_search(kwvar.get()))
        # 列表
        lst = [it for it in items if (self.item_cat == '全部' or it.get('c') == self.item_cat)]
        if self.item_kw:
            k = self.item_kw.lower()
            lst = [it for it in lst if k in it.get('n', '').lower() or k in it.get('id', '')]
        total = len(lst)
        pages = max(1, (total + self.ITEM_PAGE_SIZE - 1) // self.ITEM_PAGE_SIZE)
        self.item_page = min(self.item_page, pages - 1)
        base = self.item_page * self.ITEM_PAGE_SIZE
        cv.create_text(680, 349, text='%d 条 · 第 %d/%d 页' % (total, self.item_page + 1, pages),
                       font=FONT_SMALL, fill=C.TEXT2, anchor='e', tags=('featrow',))
        y = 376
        for it in lst[base:base + self.ITEM_PAGE_SIZE]:
            cv.create_rectangle(40, y, 680, y + 26, fill=C.PANEL, outline='', tags=('featrow',))
            cv.create_text(52, y + 13, text=it.get('n', ''), font=FONT_SMALL,
                           fill=C.TEXT, anchor='w', tags=('featrow',))
            cv.create_text(400, y + 13, text='[%s]' % it.get('id', ''), font=('Consolas', 9),
                           fill=C.TEXT3, anchor='w', tags=('featrow',))
            self._rect_button(cv, 600, y + 1, 68, 24, '添 加',
                              (lambda i=it: self._item_add(i)), 'itadd%d' % id(it),
                              small=True, accent=True, extra_tags=('featrow',))
            y += 30
        # 翻页（放在列表下方，不压住最后一行）
        if pages > 1:
            self._rect_button(cv, 40, 714, 64, 26, '上一页',
                              lambda: self._item_page(-1), 'prev', small=True,
                              extra_tags=('featrow',))
            self._rect_button(cv, 112, 714, 64, 26, '下一页',
                              lambda: self._item_page(1), 'next', small=True,
                              extra_tags=('featrow',))
            self._list_bottom = 740

    def _item_set_cat(self, c):
        self.item_cat = c
        self.item_page = 0
        self._layout_rows()

    def _item_page(self, d):
        self.item_page = max(0, self.item_page + d)
        self._layout_rows()

    def _item_search(self, v):
        self.item_kw = v
        self.item_page = 0
        self._layout_rows()

    def _item_add(self, it):
        pid = self._live_pid()
        if not pid:
            self.set_status(detail='还没连上游戏')
            return
        try:
            n = int(self.item_cnt.get().strip() or '1')
        except ValueError:
            n = 1
        iid = it.get('id', '')
        self.set_status(detail='正在添加 %s x%d…' % (it.get('n', ''), n))

        def work():
            try:
                b = self._adv_bridge()
                r = b.add_item(int(iid), n)
                self.task_q.put(('adv_result', ('添加 %s' % it.get('n', ''), r, 0)))
            except Exception as e:
                self.task_q.put(('adv_result', ('添加 %s' % it.get('n', ''),
                                                {'ok': False, 'message': str(e)}, 0)))
        threading.Thread(target=work, daemon=True).start()

    # ---------- 人物属性页 ----------
    def _draw_entity_page(self):
        cv = self.cv
        ent = getattr(self, '_entity_data', None)
        if ent is None:
            cv.create_text(360, 400, text='正在读取人物属性…', font=FONT_NORMAL,
                           fill=C.TEXT3, tags=('featrow',))
            self._rect_button(cv, 320, 430, 96, 28, '刷 新',
                              self._entity_reload, 'entrel', small=True,
                              extra_tags=('featrow',))
            return
        fields = ent.get('fields') or []
        cv.create_text(40, 306, text=ent.get('name', '人物属性'), font=FONT_NORMAL,
                       fill=C.GOLD_HI, anchor='w', tags=('featrow',))
        cv.create_text(40, 330, text=ent.get('subtitle', ''), font=FONT_SMALL,
                       fill=C.TEXT3, anchor='w', tags=('featrow',))
        self._rect_button(cv, 560, 300, 56, 26, '刷 新',
                          self._entity_reload, 'entrel', small=True,
                          extra_tags=('featrow',))
        self._rect_button(cv, 624, 300, 56, 26, '保 存',
                          self._entity_save, 'entsave', small=True, accent=True,
                          extra_tags=('featrow',))
        self._ent_vars = {}
        y = 358
        col = 0
        MAXROWS = 11
        PERPAGE = MAXROWS * 2
        pages2 = max(1, (len(fields) + PERPAGE - 1) // PERPAGE)
        self._ent_page = min(getattr(self, '_ent_page', 0), pages2 - 1)
        base2 = self._ent_page * PERPAGE
        shown = fields[base2:base2 + PERPAGE]
        for f in shown:
            x = 40 if col == 0 else 360
            cv.create_text(x, y + 12, text=f.get('label', ''), font=FONT_SMALL,
                           fill=C.TEXT2, anchor='w', tags=('featrow',))
            var = tk.StringVar(value=str(f.get('value', '')))
            w = tk.Entry(self.root, textvariable=var, font=FONT_SMALL,
                         bg=C.ENTRY_BG, fg=C.ENTRY_FG, insertbackground=C.GOLD_HI,
                         relief='flat', bd=0, justify='center')
            cv.create_window(x + 250, y + 12, window=w, width=100, height=22,
                             tags=('featrow',))
            self._row_entries.append(w)
            self._ent_vars[f.get('key', '')] = (var, f.get('value'))
            col += 1
            if col >= 2:
                col = 0
                y += 30
        if col:
            y += 30
        if pages2 > 1:
            cv.create_text(360, y + 4, text='第 %d/%d 页 · 共 %d 项'
                           % (self._ent_page + 1, pages2, len(fields)),
                           font=FONT_SMALL, fill=C.TEXT3, tags=('featrow',))
            self._rect_button(cv, 40, y + 18, 64, 26, '上一页',
                              lambda: self._ent_flip(-1), 'eprev', small=True,
                              extra_tags=('featrow',))
            self._rect_button(cv, 112, y + 18, 64, 26, '下一页',
                              lambda: self._ent_flip(1), 'enext', small=True,
                              extra_tags=('featrow',))
            y += 52
        self._list_bottom = min(y, 740)

    def _ent_flip(self, d):
        self._ent_page = max(0, getattr(self, '_ent_page', 0) + d)
        self._layout_rows()

    def _entity_reload(self):
        pid = self._live_pid()
        if not pid:
            self.set_status(detail='还没连上游戏')
            return
        self.set_status(detail='正在读取人物属性…')
        self._entity_data = None
        self._layout_rows()

        def work():
            try:
                b = self._adv_bridge()
                r = b.request('list_entities')
                ents = (r or {}).get('entities') or []
                if ents:
                    self.task_q.put(('entity_data', ents[0]))
                else:
                    self.task_q.put(('entity_data', {'error': '没有读到实体'}))
            except Exception as e:
                self.task_q.put(('entity_data', {'error': str(e)}))
        threading.Thread(target=work, daemon=True).start()

    def _entity_save(self):
        pid = self._live_pid()
        if not pid or not getattr(self, '_ent_vars', None):
            return
        changes = {}
        for k, (var, old) in self._ent_vars.items():
            cur = var.get().strip()
            if cur and cur != str(old):
                changes[k] = cur
        if not changes:
            self.set_status(detail='没有需要保存的修改')
            return
        self.set_status(detail='正在保存 %d 项…' % len(changes))

        def work():
            try:
                b = self._adv_bridge()
                r = b.request('update_entity', entityId='player_core', fields=changes)
                self.task_q.put(('adv_result', ('保存属性', r, 0)))
            except Exception as e:
                self.task_q.put(('adv_result', ('保存属性',
                                                {'ok': False, 'message': str(e)}, 0)))
        threading.Thread(target=work, daemon=True).start()

    def _apply_tabs(self):
        for gg, (tid, ttx) in self.tab_items.items():
            on = (gg == self.cur_group)
            self.cv.itemconfig(tid, fill=(C.PANEL_HI if on else C.PANEL),
                               outline=(C.GOLD if on else C.LINE_SOFT))
            self.cv.itemconfig(ttx, fill=(C.GOLD_HI if on else C.TEXT3))
        # 底部三个按钮两页都显示（之前在新版页被藏起来，用户找不到）
        for tg in ('btn_disc', 'btn_res', 'btn_upd'):
            try:
                self.cv.itemconfigure(tg, state='normal')
            except Exception:
                pass

    def _switch_group(self, g):
        if g == self.cur_group:
            return
        self.cur_group = g
        self._layout_rows()
        self._apply_tabs()
        if g == 'new':
            self._ensure_bridge_async()

    def _ensure_bridge_async(self):
        """自动就绪扩展模块（幂等，tick 里会周期性调用）"""
        pid = self._live_pid()
        if not pid:
            return
        try:
            if self._pipe_exists(pid):
                return
        except Exception:
            pass
        if getattr(self, '_adv_building', False):
            return
        self._adv_building = True
        self.launch_adv()

    def _paint_feature(self, idx, on):
        it = self.feat_items[idx]
        if not it:
            return
        try:
            fail = idx in getattr(self, 'feat_fail', ())
            if on:
                self.cv.itemconfig(it['bg'], fill=C.PANEL_HI)
                self.cv.itemconfig(it['bar'], fill=C.RED if fail else C.JADE)
                self.cv.itemconfig(it['box'], fill=C.JADE, outline=C.JADE)
                self.cv.itemconfig(it['tick'], state='normal')
                self.cv.itemconfig(it['name'], fill=C.RED if fail else C.GOLD_HI)
            else:
                self.cv.itemconfig(it['bg'], fill=C.PANEL)
                self.cv.itemconfig(it['bar'], fill=C.GOLD_DIM)
                self.cv.itemconfig(it['box'], fill='', outline=C.GOLD_DIM)
                self.cv.itemconfig(it['tick'], state='hidden')
                self.cv.itemconfig(it['name'], fill=C.TEXT)
        except Exception:
            pass

    # ---------- 状态刷新（仅主线程） ----------
    def _attach_detail(self, text):
        """附加流程自己的提示。表识别有 4~6 秒的重试，可能比进阶连接还慢，
        别把已经读到的角色名盖回「正在读取…」。"""
        if '已连接角色' in (self.status_detail or ''):
            return
        self.set_status(detail=text)

    def set_status(self, main=None, detail=None):
        if main is not None:
            self.status_main = main
        if detail is not None:
            self.status_detail = detail
        try:
            self.cv.itemconfig(self.tx_status, text=self.status_main)
            # 第二行带上进阶引擎的状态，省得页里再画一条
            d = self.status_detail or ''
            if getattr(self, 'zj_connected', False):
                extra = '进阶已连接'
            elif getattr(self, '_zj_connecting', False):
                extra = '进阶连接中…'
            else:
                extra = ''
            if extra and '已连接角色' not in d:
                d = (d + '   ｜   ' + extra) if d else extra
            self.cv.itemconfig(self.tx_detail, text=d)
            ready = bool(self.attached_pid)
            self.cv.itemconfig(self.dot, fill=C.JADE if ready else C.RED)
        except Exception:
            pass

    # ---------- 启动（后台线程，UI 线程只等结果） ----------
    def boot(self):
        if self.booting:
            return
        self.booting = True
        self.set_status("正在初始化运行环境…", "首次运行需要解压组件，请稍候")
        threading.Thread(target=self._boot_worker, daemon=True).start()

    def _wait_pong(self, timeout):
        """启动后主动 PING，确认 Lua 真跑起来了。
           隐藏桌面上够不到「Execute this lua script?」确认框，所以必须靠这个
           判断要不要回退到普通桌面。"""
        t0 = time.time()
        seq = 900000
        ok = False
        while time.time() - t0 < timeout:
            if self.exiting:
                break
            try:
                with open(CMD_FILE, 'w', encoding='utf-8') as f:
                    f.write('PING|0|0|%d' % seq)
                seq += 1
            except Exception:
                pass
            time.sleep(1.0)
            try:
                with open(STATUS_FILE, 'r', encoding='utf-8', errors='replace') as f:
                    if 'PONG' in f.read():
                        ok = True
                        break
            except Exception:
                pass
        # 抬高序号基线：Lua 的 lastSeq 已经跳到 seq，
        # 不抬高的话主线程从 1 开始发的命令会全被当成旧命令丢弃
        self.cmd_seq = max(self.cmd_seq, seq)
        return ok

    def _boot_worker(self):
        try:
            log_boot('boot: start')
            # 清掉上一次残留的命令/状态文件：Lua 侧 lastSeq 若还停在大值，
            # 新实例从 1 开始发命令会被整批丢弃（表现为"点了没反应"）
            for _f in (CMD_FILE, STATUS_FILE):
                try:
                    os.remove(_f)
                except Exception:
                    pass
            stale = True
            try:
                with open(STAMP, 'r', encoding='utf-8') as f:
                    stale = f.read().strip() != RT_VER
            except Exception:
                stale = True
            if stale or not os.path.exists(os.path.join(RT_DIR, 'mzhost.exe')):
                log_boot('boot: extracting runtime (ver %s) -> %s' % (RT_VER, RT_DIR))
                self.extract_runtime()
            else:
                log_boot('boot: runtime up to date')
            _ensure_ce_policy()
            log_boot('boot: ce policy set')
            ct = os.path.join(RT_DIR, 'BWF_不问凡尘_V1.CT')
            if not os.path.exists(ct):
                cand = [f for f in os.listdir(RT_DIR) if f.upper().endswith('.CT')]
                if not cand:
                    self.task_q.put(("error", "缺少表文件，请重新解压程序"))
                    return
                ct = os.path.join(RT_DIR, cand[0])
            host = os.path.join(RT_DIR, 'mzhost.exe')
            if not os.path.exists(host):
                self.task_q.put(("error", "组件解压不完整，请删除 "
                                         + APP_DIR + " 后重试"))
                return
            log_boot('boot: launching ' + host)
            self.host_proc = None
            threading.Thread(
                target=_watch_ce,
                args=(lambda: self.exiting,
                      lambda: self.host_proc.pid if self.host_proc else 0),
                daemon=True).start()

            # 首选：独立隐藏桌面，窗口根本不会进入用户屏幕
            try:
                self.host_proc = spawn_ce_hidden(host, ct, RT_DIR)
                log_boot('boot: hidden desktop pid %d' % self.host_proc.pid)
                if not self._wait_pong(7):
                    log_boot('boot: hidden desktop 无 PONG，回退普通桌面')
                    try:
                        self.host_proc.terminate()
                        self.host_proc.wait(timeout=2)
                        self.host_proc.cleanup()
                    except Exception:
                        pass
                    self.host_proc = None
                    time.sleep(1.0)
            except Exception as e:
                log_boot('boot: hidden desktop 失败 ' + repr(e))
                self.host_proc = None

            if self.host_proc is None:
                # 回退方案：普通桌面 + 看门狗（会有极短闪现，但功能可用）
                for _f in (CMD_FILE, STATUS_FILE):
                    try:
                        os.remove(_f)
                    except Exception:
                        pass
                self.host_proc = subprocess.Popen(
                    [host, ct], cwd=RT_DIR, close_fds=True,
                    creationflags=0x08000000)
                log_boot('boot: normal desktop pid %d' % self.host_proc.pid)
            self.task_q.put(("booted", ""))
        except Exception as e:
            log_boot('boot: EXCEPTION ' + repr(e))
            self.task_q.put(("error", str(e)))

    def extract_runtime(self):
        zpath = res_path("res.zip")
        if not os.path.exists(zpath):
            raise RuntimeError("内置资源缺失")
        os.makedirs(RT_DIR, exist_ok=True)
        with zipfile.ZipFile(zpath) as z:
            for info in z.infolist():
                target = os.path.join(RT_DIR, info.filename.replace('/', os.sep))
                if not os.path.abspath(target).startswith(os.path.abspath(RT_DIR)):
                    continue
                if info.is_dir():
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                try:
                    with z.open(info) as src, open(target, 'wb') as dst:
                        dst.write(src.read())
                except PermissionError:
                    # 文件被占用（一般是残留的 mzhost.exe）→ 删掉重写
                    try:
                        os.remove(target)
                    except Exception:
                        pass
                    try:
                        with z.open(info) as src, open(target, 'wb') as dst:
                            dst.write(src.read())
                    except Exception as e2:
                        log_boot('extract skip %s: %r' % (info.filename, e2))
        with open(STAMP, 'w', encoding='utf-8') as f:
            f.write(RT_VER)

    # ---------- 定时器（唯一的状态大脑） ----------
    def tick(self):
        if self.exiting:
            return
        try:
            # 0) 自动就绪扩展模块：连上游戏后自己建，不用手动点
            now = time.time()
            if (self.attached_pid and not self._adv_building
                    and now - self._bridge_last_check > 2.0):
                self._bridge_last_check = now
                try:
                    has = self._pipe_exists(self.attached_pid)
                except Exception:
                    has = False
                if (not has) and (now - self._bridge_last_try > 30.0):
                    self._bridge_last_try = now
                    self._ensure_bridge_async()

            # 0.5) 进阶功能自动连接：附加到游戏后自己连，不用手动点
            if (self.attached_pid and not self.zj_connected
                    and not getattr(self, '_zj_connecting', False)
                    and now - getattr(self, '_zj_last_try', 0.0) > 30.0):
                self._zj_last_try = now
                self._zj_connect(auto=True)

            # 1) 后台结果（线程安全队列）
            while True:
                try:
                    kind, payload = self.task_q.get_nowait()
                except queue.Empty:
                    break
                if kind == "booted":
                    self.set_status("正在启动修改组件…", "")
                elif kind == "error":
                    # 不退出：把错误留在界面上，用户能截图反馈
                    self.set_status("启动失败", str(payload))
                    log_boot('boot error: ' + str(payload))
                    messagebox.showerror(APP_NAME,
                                         f"启动失败：{payload}\n\n"
                                         f"程序会保持打开，可以截图反馈。\n"
                                         f"日志：{os.path.join(APP_DIR, 'startup.log')}")
                elif kind == "adv_result":
                    title, r, dt = payload
                    if isinstance(r, dict) and r.get("ok"):
                        msg = r.get("message") or "已执行"
                        self.set_status(detail="✅ %s（%s）" % (title, msg))
                    else:
                        why = (r or {}).get("message") or "未知原因"
                        self.set_status(detail="%s 失败：%s" % (title, why))
                elif kind == "zj_conn":
                    ok, msg = payload
                    self._zj_connecting = False
                    self.zj_failed = set()
                    self.zj_connected = bool(ok)
                    self.zj_conn_msg = msg
                    name = ''
                    if ok:
                        try:
                            import zj_engine as Z
                            name = (Z.game_info() or {}).get('player_name') or ''
                        except Exception:
                            name = ''
                    if ok and name:
                        self.set_status(detail='已连接角色：%s' % name)
                    else:
                        self.set_status(detail=('连接失败：' + msg) if not ok
                                        else '已连接游戏，未读到角色名')
                    self._layout_rows()
                elif kind == "zj_done":
                    fid, name, label, ok, r = payload
                    if ok:
                        if label in ('开', '关') and fid in self.ZJ_POLLING and label == '开':
                            # 这类只登记了状态，真正结算要等游戏里的面板/条件
                            self.set_status(detail='✅ %s 已开启，等游戏内触发' % name)
                        elif label in ('开', '关'):
                            self.set_status(detail='✅ %s 已%s' % (name, label))
                        else:
                            msg = (r or {}).get('message') or (r or {}).get('note') or '已生效'
                            if isinstance(r, dict):
                                msg = (r.get('message') or r.get('after') or r.get('value')
                                       or r.get('count') or '已生效')
                            self.set_status(detail='✅ %s（%s）' % (name, msg))
                        if self._zj_kind(fid) == 'bool' and label in ('开', '关'):
                            self.zj_state[fid] = (label == '开')
                    else:
                        self.set_status(detail='%s 失败：%s' % (name, str(r)[:120]))
                        txt = str(r)
                        # 这两类错误不是操作问题，是当前游戏版本不支持，标灰免重复点
                        if '尚未适配' in txt or '结构与预期不符' in txt or '未注册' in txt:
                            self.zj_failed.add(fid)
                        if self._zj_kind(fid) == 'bool':
                            self.zj_state[fid] = not self.zj_state.get(fid)
                    self._layout_rows()
                elif kind == "zj_arts":
                    lst, err = payload
                    if err:
                        self.set_status(detail='法宝列表读取失败：%s' % err[:80])
                        self.zj_art_list = None
                    else:
                        self.zj_art_list = lst
                        self.zj_art_detail = None
                        self.set_status(detail='已读到 %d 件法宝，选一件再改' % len(lst))
                    self._layout_rows()
                elif kind == "zj_artdetail":
                    d, err = payload
                    if err:
                        self.set_status(detail='法宝详情读取失败：%s' % err[:80])
                        self.zj_art_detail = None
                    else:
                        self.zj_art_detail = d
                        self.set_status(detail='%s：%d 条属性 · %d 条词条'
                                        % (d.get('name', '法宝'),
                                           len(d.get('attributes') or []),
                                           len(d.get('affixes') or [])))
                    self._layout_rows()
                elif kind == "zj_npcs":
                    lst, err = payload
                    if err:
                        self.set_status(detail='NPC 列表读取失败：%s' % err[:80])
                        self.zj_npc_list = None
                    else:
                        self.zj_npc_list = lst
                        self.zj_npc_kw = ''
                        self.set_status(detail='已读取 %d 个 NPC，选一个再改' % len(lst))
                    self._layout_rows()
                elif kind == "zj_form":
                    fid, name, mode, opts, err = payload
                    self._zj_confirm(fid, name, mode, opts, err)
                elif kind == "entity_data":
                    if payload.get('error'):
                        self.set_status(detail='读取属性失败：%s' % payload['error'])
                        self._entity_data = {'name': '读取失败', 'subtitle': payload['error'],
                                             'fields': []}
                    else:
                        self._entity_data = payload
                        self.set_status(detail='✅ 已读取 %d 项属性'
                                        % len(payload.get('fields') or []))
                    self._layout_rows()
                elif kind == "adv_launch":
                    ok, err = payload
                    if ok:
                        self.set_status(detail='✅ 扩展模块已就绪，上面 11 项可以直接用')
                    else:
                        self.set_status(detail='扩展模块加载失败：请确认游戏已进入存档')
                elif kind == "adv_done":
                    t, n, err = payload
                    if err:
                        self.set_status(detail="%s 失败：%s" % (t, err))
                    elif n:
                        self.set_status(detail="✅ %s 已写入 %d 处" % (t, n))
                    else:
                        self.set_status(detail="%s：没找到目标数据" % t)
                elif kind == "items_bag":
                    if isinstance(payload, Exception):
                        self._items_msg("读背包失败：%r" % payload, C.RED)
                    else:
                        self.items_bag = payload
                        self._items_msg("背包已读取：%d 件，可搜索后设置数量"
                                        % len(payload), C.JADE)
                        self._refresh_items()
                elif kind == "items_set":
                    nm, iid, val, ok = payload
                    if isinstance(ok, Exception):
                        self._items_msg("写入失败：%r" % ok, C.RED)
                    elif ok:
                        self._items_msg("✅ %s 已设为 %d（重启背包界面看效果）" % (nm, val),
                                        C.JADE)
                        self.items_bag[str(iid)] = val
                        self._refresh_items()
                    else:
                        self._items_msg("%s 不在背包里，改不了" % nm, C.RED)
                elif kind == "update_checked":
                    info = payload
                    if not info:
                        self.set_status(detail="检查失败（网络不通），已打开下载页")
                        self._open_url(UPDATE_DOWNLOAD_URL)
                    else:
                        rv = str(info.get('version', '')).strip()
                        if not rv or not _ver_gt(rv, VERSION):
                            self.set_status(detail="已是最新版本 V%s" % VERSION)
                            messagebox.showinfo(APP_NAME,
                                                "当前已是最新版本 V%s" % VERSION)
                        else:
                            self.update_available = True
                            self.update_info = info
                            note = str(info.get('note', ''))[:90]
                            self.set_status('发现新版本 V%s（当前 V%s）' % (rv, VERSION),
                                            note or '点击状态卡或再次点【检查更新】下载')
                            if messagebox.askyesno(
                                    APP_NAME,
                                    "发现新版本 V%s（当前 V%s）\n\n%s\n\n现在去下载吗？"
                                    % (rv, VERSION, note)):
                                self._open_url(info.get('download')
                                               or info.get('download_mirror')
                                               or UPDATE_DOWNLOAD_URL)
                elif kind == "cult":
                    total, ok, err = payload
                    if err:
                        self._boost_msg("写入失败：" + err, C.RED)
                        log_boot('cult fail: ' + err)
                    elif total == 0:
                        self._boost_msg("没找到修为数据：当前修为填对了吗？（照属性面板抄）", C.RED)
                    else:
                        self._boost_msg("找到 %d 处，写入 %d 处　→ 关掉属性面板再打开看修为"
                                        % (total, ok), C.JADE)
                elif kind == "bag":
                    n, s2, err = payload
                    if err:
                        self._boost_msg("扫描失败：" + err, C.RED)
                        log_boot('bag fail: ' + err)
                    else:
                        self._boost_msg("已改 %d 件，跳过 %d 件（数量已够或唯一物品）"
                                        % (n, s2), C.JADE)
                elif kind == "game":
                    if getattr(self, 'fake_att', False):
                        continue
                    if payload:
                        if self.attached_pid == 0 and not self.sent_pid:
                            self.sent_pid = True
                            self.pid_retry_at = time.time() + 4
                            self.send_cmd(f"PID|{payload}")
                            self.set_status("正在附加游戏…", "")
                    else:
                        if self.attached_pid == 0:
                            self.set_status("未检测到游戏 WorldApart.exe，请先打开游戏",
                                            "游戏启动后点击【重新检测游戏】")
                        else:
                            self.attached_pid = 0
                            self.sent_pid = False
                            self.set_status("游戏已关闭，等待重新启动…", "")

            # 1.3) 写入超时
            now00 = time.time()
            if self.pending_sets and self.write_t0 and now00 - self.write_t0 > 4.0:
                self.pending_sets.clear()
                self.set_status(detail="写入无响应：点【自检】看看功能有没有激活")
            if self.verify_vals and self.write_t0 and now00 - self.write_t0 > 7.0:
                self.verify_vals.clear()
                self.set_status(detail="已写入，但回读无响应（数值可能已生效，回游戏确认）")

            # 1.4) 激活超时：3.5 秒没等到 OK 就是注入失败（多为游戏版本不匹配）
            now00 = time.time()
            for fid, (idx, t0) in list(self.pending_on.items()):
                if now00 - t0 > 3.5:
                    self.pending_on.pop(fid, None)
                    self.feat_fail.add(idx)
                    self._paint_feature(idx, True)
                    self.set_status(detail='功能注入失败（该行已标红）：游戏版本可能已更新，点【自检】确认')

            # 1.5) 读取超时：Lua 没回执就别一直挂着"读取中"
            now0 = time.time()
            for rid, t0 in list(self.pending_gets.items()):
                if now0 - (t0 or 0) > 3.5:
                    self.pending_gets.pop(rid, None)
                    self.fill_config_value(rid, '??')
                    self.set_status(detail='读取超时：功能可能没触发，或游戏版本不匹配（点【自检】）')

            # 2) 状态快照
            st = self.read_status()
            if st and st != self.last_status:
                self.last_status = st
                self.handle_status(st)

            # 3) 未就绪时定期 PING 探测组件
            now = time.time()
            if not self.host_ready and now - self.last_ping > 2:
                self.last_ping = now
                self.send_cmd("PING")

            # 4) 自动检测游戏：交给后台线程（进程枚举可能被安全软件拖慢）
            if self.attached_pid == 0 and not self.sent_pid:
                if now - self.last_proc_check > 3 and not self.check_running:
                    self.last_proc_check = now
                    self.check_running = True
                    threading.Thread(target=self._bg_check_game, daemon=True).start()

            # 5) PID 重试
            if self.sent_pid and self.attached_pid == 0 and self.pid_retry_at and now > self.pid_retry_at:
                self.sent_pid = False
                self.pid_retry_at = 0

            # 6) 游戏关闭检测（后台）
            if self.attached_pid != 0 and now - self.last_proc_check > 2 and not self.check_running:
                self.last_proc_check = now
                self.check_running = True
                threading.Thread(target=self._bg_check_game, daemon=True).start()
        except Exception:
            pass
        finally:
            self.root.after(500, self.tick)

    def _bg_check_game(self):
        try:
            pid = find_process("WorldApart.exe")
        except Exception:
            pid = 0
        self.check_running = False
        self.task_q.put(("game", pid))

    def handle_status(self, st):
        if not st.startswith("S|"):
            return
        segs = st.split("|")
        att = 0
        if len(segs) >= 2 and segs[1].startswith("att="):
            try:
                att = int(segs[1][4:])
            except ValueError:
                att = 0
        if att:
            self.host_ready = True
            if att != self.attached_pid:
                self.attached_pid = att
                threading.Thread(target=heal_game_code, args=(att,), daemon=True).start()
                threading.Thread(target=self._detect_table_bg, args=(att,), daemon=True).start()
                self.set_status(f"已附加游戏 WorldApart.exe (PID {att})",
                                "现在可以勾选功能；开启后进游戏触发一次数据读取")
        rest = segs[2:] if len(segs) > 2 else []
        if not rest:
            return
        ev = rest[0]
        if ev == "PONG":
            self.host_ready = True
            if self.attached_pid == 0:
                self.set_status("运行组件已就绪，等待游戏…", "")
        elif ev == "ATTACHED":
            self.host_ready = True
        elif ev == "OK":
            self.host_ready = True
            if len(rest) >= 3 and rest[2] == "ON":
                try:
                    fid = int(rest[1])
                except ValueError:
                    fid = 0
                item = self.pending_on.pop(fid, None)
                if item:
                    self.feat_fail.discard(item[0])
                    self._paint_feature(item[0], True)
            elif len(rest) >= 3:
                try:
                    sid = int(rest[1])
                except ValueError:
                    sid = 0
                if sid in self.pending_sets:
                    self.verify_vals[sid] = self.pending_sets.pop(sid)
                    self.write_ok += 1
                    if not self.pending_sets:
                        self.set_status(detail="已写入 %d 项，正在回读确认…" % self.write_ok)
                        for r in list(self.verify_vals):
                            self.pending_gets[r] = time.time()
                            self.send_cmd("GET|%d" % r)
        elif ev == "VAL" and len(rest) >= 3:
            try:
                rid = int(rest[1])
            except ValueError:
                return
            if self.pending_gets.pop(rid, None) is not None:
                if rid in getattr(self, 'boost_live', {}):
                    self.boost_live_vals[rid] = rest[2]
                    if len(self.boost_live_vals) >= len(self.boost_live):
                        self._boost_show_live()
                else:
                    self.fill_config_value(rid, rest[2])
                if rid in self.verify_vals:
                    exp = self.verify_vals.pop(rid)
                    got = rest[2]
                    same = (got == exp)
                    if not same:
                        try:
                            same = int(float(got)) == int(float(exp))
                        except Exception:
                            same = False
                    if same:
                        self.write_ok_confirm = getattr(self, 'write_ok_confirm', 0) + 1
                    else:
                        self.write_fail_confirm = getattr(self, 'write_fail_confirm', 0) + 1
                    if not self.verify_vals:
                        okn = getattr(self, 'write_ok_confirm', 0)
                        badn = getattr(self, 'write_fail_confirm', 0)
                        self.write_ok_confirm = 0
                        self.write_fail_confirm = 0
                        if badn == 0:
                            self.set_status(detail="写入成功：%d 项已生效（已回读确认）" % okn)
                        else:
                            self.set_status(detail="写入完成：%d 项成功，%d 项没生效（数值可能被游戏覆盖）"
                                            % (okn, badn))
        elif ev == "FROZEN" and len(rest) >= 3:
            log_boot('freeze %s -> %s' % (rest[1], rest[2]))
        elif ev == "ERR":
            msg = "|".join(rest[1:])
            low = msg.lower()
            if ('aobscan' in low or 'not found' in low or 'memrec' in low
                    or 'not all results' in low):
                self.set_status(detail='功能注入失败（游戏版本可能已更新）→ 点【自检】导出报告')
                log_boot('INJECT FAIL: ' + msg)
            else:
                self.set_status(detail="操作返回: " + msg)
        elif ev == "LUAERR":
            self.set_status(detail="脚本提示: " + "|".join(rest[1:]))

    # ---------- 文件通信 ----------
    def read_status(self):
        try:
            with open(STATUS_FILE, 'r', encoding='utf-8', errors='replace') as f:
                return f.read().strip()
        except Exception:
            return ""

    def send_cmd(self, cmd):
        # UI 线程只入队，文件 IO 由后台线程完成（避免杀软扫描导致界面卡死）
        self.cmd_seq += 1
        self.cmd_lines.append(f"{cmd}|{self.cmd_seq}")
        if len(self.cmd_lines) > 40:
            self.cmd_lines = self.cmd_lines[-40:]
        snapshot = "\r\n".join(self.cmd_lines)
        self.cmd_q.put(snapshot)

    def cmd_worker(self):
        last = None
        while True:
            try:
                data = self.cmd_q.get()
            except Exception:
                time.sleep(0.2)
                continue
            if data is None:
                break
            if data == last:
                continue
            last = data
            tmp = CMD_FILE + ".tmp"
            for _ in range(3):
                try:
                    with open(tmp, 'w', encoding='utf-8') as f:
                        f.write(data)
                    os.replace(tmp, CMD_FILE)
                    break
                except Exception:
                    time.sleep(0.1)

    # ---------- 交互 ----------
    def on_feature_toggle(self, idx):
        f = FEATURES[idx]
        on = not self.feat_vars[idx].get()
        self.feat_vars[idx].set(on)
        self._paint_feature(idx, on)
        log_boot('toggle %d (%s) -> %s' % (idx, f['name'], on))
        if f.get("kind") == "advf":
            self.on_adv_exec(idx)
            return
        if f.get("kind") in ("boost", "bag", "cult", "items", "adv"):
            # 独立通道，不走 CE
            if on and f.get("kind") in ("items", "adv"):
                # 这两项「勾选=直接打开面板」，省得用户找配置按钮
                self.root.after(60, lambda i=idx: self.open_config(i))
                self.set_status(detail="%s：已打开面板" % f['name'])
                return
            if on:
                self.set_status(detail="已就绪：点右边【配 置】填数值 → 应用并生效")
            else:
                self.boost_uninstall()
                self.set_status(detail="已关闭（游戏代码已还原）")
            return
        if on:
            self.feat_fail.discard(idx)
            self.pending_on[f['id']] = (idx, time.time())
            self.send_cmd(f"ON|{f['id']}")
            self.set_status(detail=f"已启用 · {f['name']}（进游戏触发一次）")
        else:
            self.send_cmd(f"OFF|{f['id']}")
            self.set_status(detail=f"已关闭 · {f['name']}")

    def on_recheck(self):
        if self.check_running:
            return
        self.attached_pid = 0
        self.sent_pid = False
        self.pid_retry_at = 0
        self.last_proc_check = 0
        self.set_status("正在检测游戏…", "")
        self.check_running = True
        threading.Thread(target=self._bg_check_game, daemon=True).start()
        # 换存档/游戏重启后进阶引擎也要重连，一并做掉
        try:
            import zj_engine as Z
            Z.disconnect()
        except Exception:
            pass
        self.zj_connected = False
        self._zj_connecting = False
        self._zj_last_try = 0.0

    def _check_update_bg(self):
        try:
            import urllib.request
            info = None
            last_err = None
            for u in UPDATE_JSON_URLS:
                try:
                    req = urllib.request.Request(u, headers={'User-Agent': 'BWF-Trainer'})
                    with urllib.request.urlopen(req, timeout=10) as r:
                        info = json.loads(r.read().decode('utf-8'))
                    break
                except Exception as e:
                    last_err = e
                    continue
            if info is None:
                raise last_err or RuntimeError('all update urls failed')
            rv = str(info.get('version', '')).strip()
            if not rv or not _ver_gt(rv, VERSION):
                log_boot('update: up to date (remote=%s local=%s)' % (rv, VERSION))
                return
            note = str(info.get('note', ''))[:50]
            self.update_available = True
            self.update_info = info
            self.set_status('发现新版本 V%s（当前 V%s）' % (rv, VERSION),
                            '%s —— 点击状态卡直接下载新版' % note)
            log_boot('update: new version %s' % rv)
        except Exception as e:
            log_boot('update check failed: %r' % e)

    def _on_status_click(self):
        if getattr(self, 'update_available', False):
            info = getattr(self, 'update_info', {}) or {}
            url = (info.get('download_mirror') or info.get('download')
                   or RELEASE_PAGE or UPDATE_DOWNLOAD_URL)
            try:
                os.startfile(url)
            except Exception:
                import webbrowser
                webbrowser.open(url)

    def _detect_table_bg(self, pid):
        try:
            time.sleep(2.0)          # 等 heal 与 openProcess 稳定
            mods = detect_mod_env(pid)
            if mods:
                log_boot('mod env detected: %s' % ', '.join(mods[:4]))
                self.set_status(detail='检测到 Mod 加载器（%s）→ 功能读不到请先关 Mod'
                                % mods[0].split('.')[0])
            idx = _load_table_index()
            if not idx:
                # 老包没有 tables.json：退回硬编码特征
                mode, hits = _scan_game_sigs(pid)
                log_boot('table detect(fallback): %s hits=%d' % (mode, hits))
                if mode == 'v1110':
                    self.set_status('已附加游戏 WorldApart.exe (PID %d)' % pid,
                                    '已识别新版游戏，加载完整功能表')
                    return
                tbl = {'v1023': 'BWF_tbl_1017.CT',
                       'v1001': 'BWF_tbl_1001.CT',
                       'v0929': 'BWF_tbl_0929.CT'}.get(mode)
                if not tbl:
                    self.set_status('游戏版本过新或过旧', '当前表无法适配，等作者更新')
                    return
                self.send_cmd('LOAD|%s' % tbl)
                self.set_status('已附加游戏 WorldApart.exe (PID %d)' % pid,
                                '已按游戏版本加载 %s' % tbl)
                return

            # 表指纹识别：每个表自己的 aobscan 特征码全命中 = 该表适配
            all_sigs = []
            for info in idx.values():
                for x in (info.get('sigs') or []):
                    if x not in all_sigs:
                        all_sigs.append(x)
            # 重试 3 次取最高分（规避加载中/战斗中的瞬时状态）
            best_hits = {}
            for attempt in range(3):
                hs = _scan_any_sigs(pid, all_sigs)
                if hs is not None:
                    for x in hs:
                        best_hits[x] = True
                if attempt < 2:
                    time.sleep(2.0)
            hit_set = set(best_hits.keys()) if best_hits else None
            if hit_set is None:
                log_boot('table index: 进程打不开（PID %d），跳过版本识别' % pid)
                return
            scored = []
            for fname, info in idx.items():
                sigs = info.get('sigs') or []
                if not sigs:
                    continue
                hit = sum(1 for x in sigs if x in hit_set)
                rate = hit / len(sigs)
                scored.append((rate >= 1.0, rate, len(sigs), hit, fname))
            if not scored:
                return
            # 全命中优先，其次特征多的（超集关系下更精确），再看命中率
            scored.sort(key=lambda t: (t[0], t[1], t[2]), reverse=True)
            full, rate, total, hit, best = scored[0]
            log_boot('table index: best=%s %d/%d (%.0f%%)'
                     % (best, hit, total, rate * 100))
            for fr, rt, tt, hh, ff in scored:
                log_boot('  idx %-30s %d/%d%s' % (ff, hh, tt, ' [全命中]' if fr else ''))
            if rate < 0.2:
                log_boot('table index: 最高仅 %.0f%%，改用主表兜底' % (rate * 100))
                self.set_status('版本识别不确定',
                                '表匹配度过低（最高 %.0f%%），已加载主表，功能可能不全' % (rate * 100))
                return
            main_ct = next(iter(idx))
            self.table_full_hit = bool(full)
            tag = '' if full else '，部分功能可能不可用'
            if best == main_ct:
                self.set_status('已附加游戏 WorldApart.exe (PID %d)' % pid)
                self._attach_detail('正在读取角色信息…')
                log_boot('table: main table hit %d/%d%s' % (hit, total, tag))
                return
            self.send_cmd('LOAD|%s' % best)
            self.set_status('已附加游戏 WorldApart.exe (PID %d)' % pid)
            self._attach_detail('正在读取角色信息…')
            log_boot('table: loaded %s (%d/%d%s)' % (best, hit, total, tag))
        except Exception as e:
            log_boot('table detect error: %r' % e)

    # ---------- 自检：定位“读不到数”的原因 ----------
    def on_diag(self):
        """老版功能的触发条件（一句话一条）+ 不生效的常见原因"""
        lines = ['【老版功能 · 触发条件】', '']
        n = 0
        for f in FEATURES:
            if f.get('group') != 'old' or f.get('kind') == 'advf':
                continue
            n += 1
            raw = (f.get('hint') or '无需前置，直接读取').strip()
            # 只取触发条件：切掉分号/逗号后面的功能解释，再按长度兜底
            for sep in ('；', '，', '（'):
                if sep in raw:
                    head = raw.split(sep)[0].strip()
                    if len(head) >= 8:
                        raw = head
                        break
            if len(raw) > 26:
                raw = raw[:26] + '…'
            hint = raw
            lines.append('%02d  %s —— %s' % (n, f.get('name', ''), hint))
        lines += [
            '', '【不生效原因】', '',
            '· 没勾选启用，或扩展模块还没就绪（看状态栏有没有变绿）',
            '· 没进存档，或没打开对应界面（读出来是问号）',
            '· 战斗类要进战斗才有效果；改完面板要重开才刷新',
            '· 数值超范围或填了非数字，该项会被跳过',
            '· 部分功能随游戏更新失效，等待更新即可',
            '· 装了多个 MOD 互相冲突，先停用其它 MOD 再试',
            '· 进阶功能会随着修改器自动连接，状态栏出现「已连接 xxx」才生效',
            '· 进阶功能里的战斗类（无限生命/精力）别和「属性强化」同时开，会互相覆盖',
            '· 进阶页的「结算/自动」类开关开启后按钮变「待触发」，',
            '   要进游戏做对应动作（双修/炼丹/炼器敲分/背包放功法）才真正结算',
        ]
        self.show_notice("功能说明", '\n'.join(lines))

    def _diag_dump(self):
        self.send_cmd('DUMP|0')
        self.root.after(1800, self._diag_report)

    def _diag_report(self):
        self.diag_running = False
        rows = []
        try:
            with open(os.path.join(TMP, 'bwf_dump.txt'), encoding='utf-8',
                      errors='replace') as f:
                for ln in f:
                    p = ln.rstrip('\r\n').split('\t')
                    if len(p) >= 4:
                        rows.append(p)
        except Exception:
            pass

        def ok_val(v):
            return not (v.startswith('?') or v == 'READERR' or v == '')

        measured = [r for r in rows if r[3] != '']
        total = len(measured)
        good = sum(1 for r in measured if ok_val(r[3]))
        bad = total - good
        fname = {}
        for f in FEATURES:
            fname[str(f['id'])] = f['name']

        out = []
        out.append('不问凡尘修改器 自检报告')
        out.append('时间：' + time.strftime('%Y-%m-%d %H:%M:%S'))
        out.append('附加状态：' + (('已附加 PID %d' % self.attached_pid)
                                  if self.attached_pid else '未附加游戏'))
        out.append('地址表条目：%d（有数值的 %d 项）' % (len(rows), total))
        out.append('能读到值：%d，读不到：%d' % (good, bad))
        out.append('原始地址表：' + os.path.join(TMP, 'bwf_dump.txt'))
        out.append('')

        if self.attached_pid == 0:
            verdict = '没连上游戏。先开游戏，等状态变绿再点自检。'
            self.diag_hint = 'no_game'
        elif total == 0:
            verdict = 'CE 起来了，但地址表是空的（CT 没加载成功）。'
        elif good == 0:
            if getattr(self, 'table_full_hit', False):
                verdict = ('读不到数据，但特征码全部命中 → 表是对的，是游戏里还没触发。\n'
                           '① 必须已经进了存档（在主菜单/加载界面读不到任何东西）；\n'
                           '② 对应功能要触发一次：开背包点选物品 / 打完一场怪 / 打开人物属性、'
                           '炼丹、炼器、声望、探索面板；\n'
                           '③ 触发后再点【自检】或直接点【读取】。')
            else:
                verdict = ('所有功能都读不到数据 → 游戏版本和这份表不匹配（等作者更新），'
                           '或者功能还没在游戏里触发过。')
        elif bad > 0:
            verdict = '部分功能可用，%d 项读不到（多半是没在游戏里触发）。' % bad
        else:
            verdict = '全部正常，可以正常改。'
        out.append('结论：' + verdict)
        out.append('')

        out.append('--- 各功能状态 ---')
        for f in FEATURES:
            ids = [str(v[0]) for v in f['values']]
            vals = []
            for r in rows:
                if r[0] in ids:
                    vals.append(r[3])
            if not vals:
                st = '无数据'
            elif any(ok_val(v) for v in vals):
                st = '正常'
            else:
                st = '读不到'
            out.append('  %-14s %s (%s)' % (f['name'], st, ', '.join(vals[:3])))

        out.append('')
        out.append('--- 地址表全部条目 ---')
        for r in rows:
            out.append('  ID=%-5s Active=%-5s 值=%-14s %s' % (r[0], r[2], r[3], r[1][:40]))

        txt = '\n'.join(out)
        try:
            dp = os.path.join(APP_DIR, 'diag.txt')
            with open(dp, 'w', encoding='utf-8') as f:
                f.write(txt)
        except Exception:
            dp = '(写日志失败)'

        self.set_status('自检完成', verdict)
        self.show_notice('自检结果', verdict + '\n\n完整报告：\n' + dp)

    def on_disclaimer(self):
        self.show_notice("免责声明", DISCLAIMER)

    def hide_notice(self):
        if getattr(self, 'notice_win', None) is not None:
            try:
                self.notice_win.destroy()
            except Exception:
                pass
            self.notice_win = None

    @staticmethod
    def _wrap_para(text, font, max_w):
        """按像素宽度折行；收尾标点不落到行首（避头点）"""
        import tkinter.font as tkfont
        f = tkfont.Font(font=font)
        no_head = '，。、；：）】」』！？%”’'
        out = []
        for para in text.split('\n'):
            if not para.strip():
                out.append('')
                continue
            cur = ''
            for ch in para:
                if not cur or f.measure(cur + ch) <= max_w or ch in no_head:
                    cur += ch
                else:
                    out.append(cur)
                    cur = ch
            if cur:
                out.append(cur)
        return '\n'.join(out)

    def show_notice(self, title, text):
        """自绘暗色提示窗（与主界面同风格，无系统白框）"""
        self.hide_notice()
        W = 520
        TH = CFG_TITLE_H
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.title(title)
        win.configure(bg=C.INK)
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.hide_notice)
        try:
            ico = res_path("app.ico")
            if os.path.exists(ico):
                win.iconbitmap(ico)
        except Exception:
            pass
        self.notice_win = win

        cv = tk.Canvas(win, width=W, height=600, highlightthickness=0, bd=0, bg=C.INK)
        cv.pack(fill='both', expand=True)
        self._init_canvas(cv)
        pad = 38
        body = self._wrap_para(text.replace('\r\n', '\n').replace('\r', '\n'),
                               FONT_NORMAL, W - pad * 2)
        item = cv.create_text(pad, 26, text=body, font=FONT_NORMAL, fill=C.TEXT,
                              anchor='nw')
        bb = cv.bbox(item) or (0, 0, W, 200)
        body_bottom = bb[3] + 22
        H = TH + body_bottom + 34 + 28
        # 内容过长时限制高度并允许滚轮，否则会超出屏幕被裁掉
        MAXH = 820
        scrollable = H > MAXH
        if scrollable:
            H = MAXH
        cv.config(height=H)
        if scrollable:
            cv.config(scrollregion=(0, 0, W, TH + body_bottom + 60))
            def _wheel(e):
                cv.yview_scroll(-1 * (e.delta // 120), 'units')
                return 'break'
            cv.bind('<MouseWheel>', _wheel)
            win.bind('<MouseWheel>', _wheel)
            cv.create_text(W - 16, H - 14, text='滚轮可翻看', font=FONT_SMALL,
                           fill=C.TEXT3, anchor='se')

        bgp = _ui_bg(W, H, os.path.join(UI_DIR, f'bg_notice_{W}x{H}.png'), 0.42)
        if bgp and os.path.exists(bgp):
            try:
                img = tk.PhotoImage(file=bgp)
                bid = cv.create_image(0, 0, image=img, anchor='nw')
                cv._bgref = img
                cv.tag_lower(bid)
            except Exception:
                pass

        cv.move(item, 0, TH)
        self._rect_button(cv, W // 2 - 58, TH + body_bottom + 8, 116, 34, "确 定",
                          self.hide_notice, 'notice_ok')

        win.update_idletasks()
        chwnd = self._apply_borderless(win, W, H)
        self._draw_toolbar(cv, win, W, title, chwnd, th=TH, on_close=self.hide_notice)

        # 居中于主窗口
        try:
            self.root.update_idletasks()
            mx = self.root.winfo_rootx()
            my = self.root.winfo_rooty()
            mw = self.root.winfo_width()
            mh = self.root.winfo_height()
            x = mx + (mw - W) // 2
            yy = my + (mh - H) // 2
            win.geometry(f"{W}x{H}+{x}+{yy}")
        except Exception:
            pass

        win.deiconify()
        try:
            win.update_idletasks()
            win.update_idletasks()
        except Exception:
            pass
        win.lift()
        win.focus_force()

    def _open_url(self, url):
        try:
            os.startfile(url)
        except Exception:
            try:
                import webbrowser
                webbrowser.open(url)
            except Exception:
                pass

    def on_check_update(self):
        self.set_status(detail="正在检查更新…（约 3 秒）")

        def work():
            info = None
            try:
                import urllib.request
                for u in UPDATE_JSON_URLS:
                    try:
                        req = urllib.request.Request(
                            u, headers={'User-Agent': 'BWF-Trainer'})
                        with urllib.request.urlopen(req, timeout=8) as r:
                            info = json.loads(r.read().decode('utf-8'))
                        break
                    except Exception:
                        continue
            except Exception:
                info = None
            self.task_q.put(("update_checked", info))

        threading.Thread(target=work, daemon=True).start()

    def on_resources(self):
        try:
            os.startfile(RESOURCES_URL)
        except Exception:
            import webbrowser
            webbrowser.open(RESOURCES_URL)

    def on_exit(self):
        if self.exiting:
            return
        self.exiting = True
        # 先让界面消失，用户感知是「秒关」；清理放到后面做
        try:
            self.root.withdraw()
            self.root.update_idletasks()
        except Exception:
            pass
        self._hotkey_close()
        try:
            self.boost_uninstall()          # 进程内还原属性 hook，很快
        except Exception:
            pass
        # 通知 CE 关掉所有功能（还原作者表里的 hook）。
        # 只等 0.8 秒：OFFALL 的 DISABLE 段是本地字节写回，通常几十毫秒就完；
        # 等太久用户会觉得卡。
        try:
            if self.host_proc and self.host_proc.poll() is None:
                self.send_cmd('OFFALL')
                self.send_cmd('UNHOOKBOOST')
                t0 = time.time()
                while time.time() - t0 < 0.8:
                    time.sleep(0.12)
                    if 'OFFALL' in self.read_status():
                        break
        except Exception:
            pass
        # 收尾：能优雅退就等 0.6 秒，否则直接 taskkill
        try:
            if self.host_proc and self.host_proc.poll() is None:
                self.host_proc.terminate()
                try:
                    self.host_proc.wait(timeout=0.6)
                except Exception:
                    subprocess.run(['taskkill', '/F', '/PID', str(self.host_proc.pid)],
                                   capture_output=True, creationflags=0x08000000)
        except Exception:
            pass
        try:
            if self.host_proc and hasattr(self.host_proc, 'cleanup'):
                self.host_proc.cleanup()
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass


    # ---------- 物品目录 ----------
    def _items_json_path(self):
        """物品目录文件：优先 exe 同目录，其次 PyInstaller 解包目录"""
        for base in (os.path.dirname(os.path.abspath(sys.argv[0])),
                     getattr(sys, '_MEIPASS', ''),
                     os.path.dirname(os.path.abspath(__file__))):
            if base:
                q = os.path.join(base, 'items_lite.json')
                if os.path.isfile(q):
                    return q
        return ''

    def open_items_panel(self, idx):
        if self.items_win and self.items_win.winfo_exists():
            self.items_win.lift()
            return
        path = self._items_json_path()
        if not path:
            messagebox.showerror(APP_NAME, '找不到 items_lite.json（物品目录文件缺失）')
            return
        try:
            with open(path, encoding='utf-8') as fp:
                data = json.load(fp)
        except Exception as e:
            messagebox.showerror(APP_NAME, '读取物品目录失败：%r' % e)
            return
        allitems = data.get('items') or []
        self.items_all = allitems
        self.items_bag = {}          # itemId(str) -> count

        W, H = 760, 660
        win = tk.Toplevel(self.root)
        self.items_win = win
        win.title('%s · 物品目录' % APP_NAME)
        win.configure(bg=C.TB_BG)
        win.resizable(False, False)
        win.transient(self.root)
        win.overrideredirect(True)
        win.attributes('-topmost', True)
        x = self.root.winfo_x() + (MAIN_W - W) // 2
        y = self.root.winfo_y() + (MAIN_H - H) // 2
        win.geometry('%dx%d+%d+%d' % (W, H, x, y))

        cv = tk.Canvas(win, width=W, height=H, bg=C.TB_BG, highlightthickness=0,
                       bd=0, cursor='arrow')
        cv.pack()
        self._draw_frame(cv, 0, 0, W, H)
        cv.create_text(30, 34, text="物 品 目 录", font=FONT_HEAD,
                       fill=C.GOLD_HI, anchor='w')
        cv.create_text(30, 62, text="共 %d 条 · 先点【读背包】扫一次，再搜索物品名设置数量"
                       % len(allitems), font=FONT_SMALL, fill=C.JADE, anchor='w')
        # 关闭按钮
        self._rect_button(cv, W - 62, 20, 42, 30, "✕", win.destroy, 'itmclose', small=True)

        # 搜索框
        cv.create_text(30, 100, text="搜索", font=FONT_SMALL, fill=C.TEXT3, anchor='w')
        self.items_kw = tk.StringVar()
        e1 = tk.Entry(win, textvariable=self.items_kw, font=FONT_NORMAL,
                      bg=C.INPUT_BG, fg=C.TEXT, insertbackground=C.GOLD_HI,
                      relief='flat', bd=0)
        e1.place(x=70, y=88, width=260, height=26)
        cv.create_rectangle(68, 86, 332, 116, outline=C.INPUT_LINE, width=1)
        self.items_kw.trace_add('write', lambda *a: self._refresh_items())

        # 分类下拉
        cats = ['全部'] + sorted({it.get('c', '') for it in allitems if it.get('c')})
        self.items_cat = tk.StringVar(value='全部')
        om = tk.OptionMenu(win, self.items_cat, *cats, command=lambda *_: self._refresh_items())
        om.configure(font=FONT_SMALL, bg=C.PANEL, fg=C.TEXT, activebackground=C.PANEL2,
                     relief='flat', bd=0, highlightthickness=0)
        om.place(x=344, y=88, width=150, height=26)

        # 读背包按钮
        self._rect_button(cv, 504, 86, 110, 30, "读 背 包", self.on_items_reload,
                          'itmreload', small=True)
        self.items_cnt_txt = cv.create_text(624, 101, text="背包：未读取",
                                            font=FONT_SMALL, fill=C.TEXT3, anchor='w')

        # 列表
        cv.create_rectangle(30, 126, W - 30, H - 130, outline=C.INPUT_LINE, width=1)
        sb = tk.Scrollbar(win, orient='vertical')
        sb.place(x=W - 46, y=130, height=H - 264)
        self.items_list = tk.Listbox(win, font=FONT_SMALL, bg=C.PANEL, fg=C.TEXT,
                                     selectbackground=C.GOLD_HI, selectforeground=C.TB_BG,
                                     relief='flat', bd=0, highlightthickness=0,
                                     activestyle='none', yscrollcommand=sb.set)
        self.items_list.place(x=32, y=128, width=W - 84, height=H - 268)
        sb.config(command=self.items_list.yview)
        self.items_list.bind('<<ListboxSelect>>', self._on_item_pick)

        # 底部操作条
        by = H - 112
        cv.create_text(30, by + 18, text="目标数量", font=FONT_SMALL,
                       fill=C.TEXT3, anchor='w')
        self.items_val = tk.StringVar(value='99')
        e2 = tk.Entry(win, textvariable=self.items_val, font=FONT_NORMAL,
                      bg=C.INPUT_BG, fg=C.TEXT, insertbackground=C.GOLD_HI,
                      relief='flat', bd=0)
        e2.place(x=100, y=by + 6, width=110, height=26)
        cv.create_rectangle(98, by + 4, 212, by + 34, outline=C.INPUT_LINE, width=1)
        self._rect_button(cv, 226, by + 4, 150, 32, "设 置 数 量",
                          self.on_item_apply, 'itmapply', accent=True)
        self.items_status = cv.create_text(392, by + 20, text="",
                                           font=FONT_SMALL, fill=C.JADE, anchor='w')
        # 拖拽
        for w in (cv, win):
            w.bind('<Button-1>', lambda e: self._dlg_drag_start(e, win))

        self._refresh_items()
        e1.focus_set()

    def _refresh_items(self):
        lb = getattr(self, 'items_list', None)
        if not lb or not lb.winfo_exists():
            return
        kw = (self.items_kw.get() or '').strip().lower()
        cat = self.items_cat.get() or '全部'
        self.items_view = []
        lb.delete(0, 'end')
        for it in self.items_all:
            if cat != '全部' and it.get('c') != cat:
                continue
            nm = it.get('n', '')
            iid = it.get('id', '')
            if kw and kw not in nm.lower() and kw not in iid:
                continue
            self.items_view.append(it)
            have = self.items_bag.get(iid, 0)
            tag = ('  背包: %d' % have) if have else ''
            lb.insert('end', '%s   [%s]  %s%s' % (nm, iid, it.get('c', ''), tag))
            if len(self.items_view) >= 800:
                break

    def _on_item_pick(self, _evt=None):
        lb = self.items_list
        sel = lb.curselection()
        if sel and sel[0] < len(self.items_view):
            it = self.items_view[sel[0]]
            self.items_cur = it
            have = self.items_bag.get(it['id'], 0)
            if have:
                self.items_val.set(str(have))

    def on_items_reload(self):
        pid = self._live_pid()
        if not pid:
            self._items_msg("还没连上游戏", C.RED)
            return
        self._items_msg("正在扫描背包（约 20~40 秒）…", C.GOLD)

        def work():
            try:
                from bag import BagTool
                t = BagTool(pid)
                rows = t.list_items()
                d = {str(r[2]): r[3] for r in rows}
                self.task_q.put(("items_bag", d))
            except Exception as e:
                self.task_q.put(("items_bag", e))

        threading.Thread(target=work, daemon=True).start()

    def _items_msg(self, text, color=None):
        if color is None:
            color = C.JADE
        try:
            if self.items_status is not None and self.items_win and self.items_win.winfo_exists():
                canvas = self.items_win.winfo_children()[0]
                canvas.itemconfig(self.items_status, text=text, fill=color)
        except Exception:
            pass

    def on_item_apply(self):
        it = getattr(self, 'items_cur', None)
        if not it:
            self._items_msg("先在上面列表里选一个物品", C.RED)
            return
        try:
            val = int(float(self.items_val.get().strip() or '0'))
        except ValueError:
            self._items_msg("数量要填数字", C.RED)
            return
        if not (0 <= val <= 99999999):
            self._items_msg("数量取 0 ~ 9999万", C.RED)
            return
        pid = self._live_pid()
        if not pid:
            self._items_msg("还没连上游戏", C.RED)
            return
        try:
            itemid = int(it['id'])
        except ValueError:
            self._items_msg("物品 id 异常", C.RED)
            return
        self._items_msg("正在写入…", C.GOLD)

        def work():
            try:
                from bag import BagTool
                t = BagTool(pid)
                ok = t.set_one(itemid, val)
                self.task_q.put(("items_set", (it.get('n', ''), itemid, val, ok)))
            except Exception as e:
                self.task_q.put(("items_set", (it.get('n', ''), itemid, val, e)))

        threading.Thread(target=work, daemon=True).start()


    # ---------- 进阶功能（11 项） ----------
    ADV_FEATURES = [
        # (id, 标题, 模式, 默认值, 最小, 最大, 步长, 单位, 实现方式)
        ('wa.invincible',        '战斗无敌',             'toggle', 0,   0, 0,        0,   '',   'attr'),
        ('wa.one_hit',           '一击秒杀',             'toggle', 0,   0, 0,        0,   '',   'attr'),
        ('wa.inf_mana',          '无限灵力',             'toggle', 0,   0, 0,        0,   '',   'hook'),
        ('wa.battle_speed',      '游戏速度倍率',         'value',  2.0, 0.5, 10.0,   0.5, 'x',  'todo'),
        ('wa.restore_all',       '一键恢复全部状态',     'apply',  0,   0, 0,        0,   '',   'todo'),
        ('wa.steal_100',         '偷盗 100% 成功',       'toggle', 0,   0, 0,        0,   '',   'todo'),
        ('wa.complete_quest',    '直接完成当前追踪任务', 'apply',  0,   0, 0,        0,   '',   'todo'),
        ('wa.add_exp',           '增加修为',             'applyv', 10000, 1, 99999999, 1000, '点', 'exp'),
        ('wa.add_spirit_stone',  '设置灵石数量',         'applyv', 100000, 0, 999999999, 10000, '颗', 'stone'),
        ('wa.add_dao_points',    '设置道途点',           'applyv', 50,  0, 9999,    5,   '点', 'todo'),
        ('wa.add_spirit_points', '设置灵根点',           'applyv', 50,  0, 9999,    5,   '点', 'todo'),
    ]

    # ---------- 扩展模块宿主 ----------

    def _ensure_adv_exe(self):
        """释放内置的扩展模块到 RT_DIR（一次性）

        用的是「无内置」版主程序（末尾是标准 deps.json），它按约定读外部
        modules/<gameId>/ 的结构必须保持完整。
        """
        base = os.path.join(RT_DIR, 'ext')
        exe = os.path.join(base, 'host.exe')
        stamp = os.path.join(base, 'adv_ver.txt')
        ADV_VER = 'ext-v2'          # 换版本号会强制重新释放，避免旧文件蒙混过关
        try:
            if (os.path.isfile(stamp)
                    and open(stamp, encoding='utf-8').read().strip() == ADV_VER
                    and os.path.isfile(exe)
                    and os.path.getsize(exe) > 100 * 1024 * 1024):
                return exe
        except Exception:
            pass
        mod_dir = os.path.join(base, 'modules', 'world-apart')
        need = [
            ('adv/adv.exe', exe, 100 * 1024 * 1024),
            ('adv/modules/world-apart/module.zjdmod',
             os.path.join(mod_dir, 'module.zjdmod'), 50 * 1024),
            ('adv/modules/world-apart/bridge/WABridge.dll',
             os.path.join(mod_dir, 'bridge', 'WABridge.dll'), 500 * 1024),
        ]
        ok = True
        for rel, dst, minsize in need:
            try:
                if os.path.isfile(dst) and os.path.getsize(dst) >= minsize:
                    continue
            except Exception:
                pass
            src = res_path(rel)
            if not os.path.isfile(src):
                log_boot('ext asset missing: %s' % rel)
                ok = False
                continue
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if os.path.isfile(dst):
                    os.remove(dst)
                shutil.copy2(src, dst)
                log_boot('adv extracted: %s (%d)' % (dst, os.path.getsize(dst)))
            except Exception as e:
                log_boot('ext extract fail %s: %r' % (rel, e))
                ok = False
        if ok and os.path.isfile(exe):
            try:
                open(stamp, 'w', encoding='utf-8').write(ADV_VER)
            except Exception:
                pass
            return exe
        return ''

    def _adv_bridge(self):
        """连扩展通道（模块加载过一次后它就一直在监听）"""
        pid = self._live_pid()
        if not pid:
            raise RuntimeError('还没连上游戏')
        b = getattr(self, 'adv_bridge_obj', None)
        if b is not None and b.game_pid == pid and getattr(b, 'f', None):
            return b
        from pipe_client import Bridge
        b = Bridge(pid)
        b.connect()
        self.adv_bridge_obj = b
        log_boot('ext channel connected pid=%d' % pid)
        return b

    def _find_adv_exe(self):
        # 内置优先
        q = self._ensure_adv_exe()
        if q:
            return q
        return ''

    def _spawn_on_hidden_desktop(self, exe_path):
        """把宿主进程启动到独立桌面，窗口永远不会出现在当前桌面上。

        单纯隐藏窗口挡不住启动画面（进程会先画一帧），
        唯一干净的办法是让整个进程跑在别的桌面里。
        """
        u32 = _U32
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        # 64 位下不设 argtypes 会截断句柄，必崩/无效
        try:
            u32.CreateDesktopW.restype = wintypes.HANDLE
            u32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR,
                                           ctypes.c_void_p, wintypes.DWORD,
                                           wintypes.DWORD, ctypes.c_void_p]
            u32.OpenDesktopW.restype = wintypes.HANDLE
            u32.OpenDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD,
                                         wintypes.BOOL, wintypes.DWORD]
            k32.CreateProcessW.restype = wintypes.BOOL
            k32.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR,
                                           ctypes.c_void_p, ctypes.c_void_p,
                                           wintypes.BOOL, wintypes.DWORD,
                                           ctypes.c_void_p, wintypes.LPCWSTR,
                                           ctypes.c_void_p, ctypes.c_void_p]
            k32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        except Exception:
            pass
        DESKTOP_ALL = 0x10000000
        desk_name = 'BWFBridgeDesk'
        try:
            hdesk = u32.CreateDesktopW(desk_name, None, None, 0, DESKTOP_ALL, None)
        except Exception:
            hdesk = 0
        if not hdesk:
            # 已存在就打开
            try:
                hdesk = u32.OpenDesktopW(desk_name, 0, False, DESKTOP_ALL)
            except Exception:
                hdesk = 0
        class STARTUPINFOW(ctypes.Structure):
            _fields_ = [('cb', wintypes.DWORD), ('lpReserved', wintypes.LPWSTR),
                        ('lpDesktop', wintypes.LPWSTR), ('lpTitle', wintypes.LPWSTR),
                        ('dwX', wintypes.DWORD), ('dwY', wintypes.DWORD),
                        ('dwXSize', wintypes.DWORD), ('dwYSize', wintypes.DWORD),
                        ('dwXCountChars', wintypes.DWORD), ('dwYCountChars', wintypes.DWORD),
                        ('dwFillAttribute', wintypes.DWORD), ('dwFlags', wintypes.DWORD),
                        ('wShowWindow', wintypes.WORD), ('cbReserved2', wintypes.WORD),
                        ('lpReserved2', ctypes.c_void_p), ('hStdInput', wintypes.HANDLE),
                        ('hStdOutput', wintypes.HANDLE), ('hStdError', wintypes.HANDLE)]
        class PROCESS_INFORMATION(ctypes.Structure):
            _fields_ = [('hProcess', wintypes.HANDLE), ('hThread', wintypes.HANDLE),
                        ('dwProcessId', wintypes.DWORD), ('dwThreadId', wintypes.DWORD)]
        si = STARTUPINFOW()
        si.cb = ctypes.sizeof(si)
        si.lpDesktop = desk_name
        si.dwFlags = 0x00000001              # STARTF_USESHOWWINDOW
        si.wShowWindow = 0                   # SW_HIDE
        pi = PROCESS_INFORMATION()
        cmd = ctypes.create_unicode_buffer('"%s"' % exe_path)
        CREATE_NO_WINDOW = 0x08000000
        cmd_p = ctypes.cast(cmd, wintypes.LPWSTR)
        ok = k32.CreateProcessW(None, cmd_p, None, None, False,
                                CREATE_NO_WINDOW, None,
                                os.path.dirname(exe_path), ctypes.byref(si),
                                ctypes.byref(pi))
        if not ok:
            log_boot('CreateProcess failed: %d' % ctypes.get_last_error())
            return None
        k32.CloseHandle(pi.hThread)
        log_boot('ext host started pid=%d' % pi.dwProcessId)
        return pi.hProcess, pi.dwProcessId

    def _pipe_exists(self, game_pid):
        """看扩展通道是否已经就绪。

        注意：os.path.exists 对命名管道不可靠（它不是文件），必须列枚举。
        """
        want = 'zhujidan_world-apart_v1_%d' % game_pid
        try:
            names = os.listdir('\\\\.\\pipe\\')
        except Exception:
            return False
        return any(n.lower() == want for n in names)

    def launch_adv(self):
        """后台起一次宿主进程，只为了让它在游戏里把扩展通道建起来，然后立刻杀掉。

        通道建立在游戏进程内部，宿主退出后它仍然存活（实测确认），
        所以用户全程看不到额外窗口，任务管理器最终也只剩我们一个进程。
        """
        game_pid = self._live_pid()
        if not game_pid:
            self.set_status(detail='先开游戏进存档')
            return
        if self._pipe_exists(game_pid):
            self.set_status(detail='✅ 扩展模块已就绪')
            return
        exe = self._find_adv_exe()
        if not exe:
            messagebox.showerror(APP_NAME, '扩展模块损坏，请重新安装')
            return
        self.set_status(detail='正在加载扩展模块（约 20~40 秒）…')
        spawned = self._spawn_on_hidden_desktop(exe)
        if not spawned:
            messagebox.showerror(APP_NAME, '启动失败：无法创建隐藏桌面')
            self._adv_building = False
            return
        hproc, adv_pid = spawned

        def worker():
            ok = False
            k32w = ctypes.WinDLL('kernel32', use_last_error=True)
            try:
                for _ in range(180):                    # 最多 63 秒
                    if self._pipe_exists(game_pid):
                        ok = True
                        break
                    time.sleep(0.35)
            finally:
                # 通道建好就结束宿主进程（它在隐藏桌面上，用户全程看不到）
                try:
                    k32w.TerminateProcess(hproc, 0)
                except Exception:
                    pass
                try:
                    k32w.CloseHandle(hproc)
                except Exception:
                    pass
            self._adv_building = False
            self.task_q.put(('adv_launch', (1 if ok else 0, '')))

        threading.Thread(target=worker, daemon=True).start()

    def _find_top_window(self, pid):
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(h, l):
            try:
                p = wintypes.DWORD()
                _U32.GetWindowThreadProcessId(h, ctypes.byref(p))
                if p.value == pid and _U32.IsWindowVisible(h):
                    if _U32.GetWindowTextLengthW(h) > 0:
                        found.append(h)
                        return False
            except Exception:
                pass
            return True

        try:
            _U32.EnumWindows(cb, 0)
        except Exception:
            pass
        return found[0] if found else 0

    def _embed_adv(self, hwnd):
        try:
            parent = self._hwnd_of(self.root)
            if not parent or not hwnd:
                return False
            style = _U32.GetWindowLongW(hwnd, -16)
            style = (style & ~0x00C00000) | 0x10000000
            _U32.SetWindowLongW(hwnd, -16, style)
            _U32.SetParent(hwnd, parent)
            _U32.SetWindowPos(hwnd, None, 0, 96, MAIN_W, MAIN_H - 96,
                              0x0004 | 0x0020)
            self.adv_hwnd = hwnd
            self.adv_embedded = True
            return True
        except Exception as e:
            log_boot('embed adv fail: %r' % e)
            return False

    def open_adv_panel(self, idx):
        if self.adv_win and self.adv_win.winfo_exists():
            self.adv_win.lift()
            return
        W, H = 700, 720
        win = tk.Toplevel(self.root)
        self.adv_win = win
        win.title('%s · 进阶功能' % APP_NAME)
        win.configure(bg=C.TB_BG)
        win.resizable(False, False)
        win.transient(self.root)
        win.overrideredirect(True)
        win.attributes('-topmost', True)
        x = self.root.winfo_x() + (MAIN_W - W) // 2
        y = self.root.winfo_y() + max(20, (MAIN_H - H) // 2)
        win.geometry('%dx%d+%d+%d' % (W, H, x, y))

        cv = tk.Canvas(win, width=W, height=H, bg=C.TB_BG, highlightthickness=0, bd=0)
        cv.pack()
        self._draw_frame(cv, 0, 0, W, H)
        cv.create_text(28, 32, text="进 阶 功 能", font=FONT_HEAD,
                       fill=C.GOLD_HI, anchor='w')
        cv.create_text(28, 60, text="11 项 · 绿色可用 / 灰色暂未实现",
                       font=FONT_SMALL, fill=C.TEXT3, anchor='w')
        self._rect_button(cv, W - 60, 18, 42, 30, "✕", win.destroy, 'advclose', small=True)

        self.adv_rows = []
        self.adv_inputs = {}
        self.adv_status = cv.create_text(W // 2, H - 24, text="",
                                         font=FONT_SMALL, fill=C.JADE, anchor='center')
        y = 90
        for i, (fid, title, mode, dv, lo, hi, step, unit, impl) in enumerate(self.ADV_FEATURES):
            row_h = 46
            ok = impl != 'todo'
            bgc = C.PANEL if ok else '#2A2620'
            cv.create_rectangle(28, y, W - 28, y + row_h - 6, fill=bgc, outline='')
            cv.create_rectangle(28, y + 8, 31, y + row_h - 14,
                                fill=(C.GOLD_DIM if ok else '#4A4438'), outline='')
            tcol = C.TEXT if ok else '#6E6455'
            cv.create_text(44, y + 20, text=title, font=FONT_NORMAL, fill=tcol, anchor='w')
            # 状态/控件
            if impl == 'todo':
                cv.create_text(W - 40, y + 20, text="暂未实现", font=FONT_SMALL,
                               fill='#6E6455', anchor='e')
            elif mode == 'toggle':
                cv.create_text(W - 40, y + 20, text="点右侧按钮开关", font=FONT_SMALL,
                               fill=C.TEXT3, anchor='e')
            else:
                var = tk.StringVar(value=str(dv))
                cv.create_text(W - 150, y + 20, text="数值", font=FONT_SMALL,
                               fill=C.TEXT3, anchor='e')
                ent = tk.Entry(win, textvariable=var, font=FONT_SMALL,
                               bg=C.INPUT_BG, fg=C.TEXT, insertbackground=C.GOLD_HI,
                               relief='flat', bd=0, justify='center')
                ent.place(x=W - 142, y=y + 8, width=80, height=24)
                cv.create_rectangle(W - 144, y + 6, W - 60, y + 34,
                                    outline=C.INPUT_LINE, width=1)
                self.adv_rows.append((fid, title, mode, var, lo, hi, unit))
            # 执行按钮
            btn_txt = "开 关" if mode == 'toggle' else ("设 置" if mode == 'applyv' else "执 行")
            if ok:
                self._rect_button(cv, W - 56, y + 8, 44, 28, btn_txt,
                                  (lambda f=fid, t=title, m=mode, im=impl, v=(None if mode=='toggle' else None): 
                                   self.on_adv_exec(f, t, m, im)),
                                  'adv%d' % i, small=True)
            y += row_h
        # 拖拽
        for w in (cv, win):
            w.bind('<Button-1>', lambda e: self._dlg_drag_start(e, win))

    def on_adv_exec(self, idx):
        """点我们的按钮 = 发一条命令到扩展通道。

        全部丢到后台线程：连管道是阻塞操作，之前放在 UI 线程里，
        一旦管道不存在（游戏没开/被关）就会卡在重试循环，界面直接假死。
        """
        f = FEATURES[idx]
        title = f.get("name", "")
        fid = f.get("adv_fid", "")
        mode = f.get("adv_mode", "toggle")
        pid = self._live_pid()
        if not pid:
            self.set_status(detail="还没连上游戏，先进存档")
            return
        val = None
        if idx in self.adv_inputs:
            try:
                val = float(self.adv_inputs[idx][0].get())
            except Exception:
                val = None
        if val is None:
            val = float(f.get("adv_default", 0) or 0)
        on = bool(self.feat_vars[idx].get())
        self.set_status(detail="%s：正在发送…" % title)

        def work():
            t0 = time.time()
            try:
                b = self._adv_bridge()
                if mode == "toggle":
                    r = b.set_toggle(fid, on)
                elif mode == "togglev":
                    r = b.set_toggle(fid, True, val)
                elif mode == "value":
                    r = b.apply(fid, val)
                else:
                    r = b.apply(fid, None)
                self.task_q.put(("adv_result", (title, r, time.time() - t0)))
            except Exception as e:
                self.task_q.put(("adv_result", (title, {"ok": False, "message": str(e)},
                                                time.time() - t0)))

        threading.Thread(target=work, daemon=True).start()

    def _adv_msg(self, text, color=None):
        if color is None:
            color = C.GOLD_HI
        try:
            if self.adv_win and self.adv_win.winfo_exists():
                c = self.adv_win.winfo_children()[0]
                c.itemconfig(self.adv_status, text=text, fill=color)
        except Exception:
            pass

    # ---------- 配置窗口 ----------
    def open_config(self, idx):
        f = FEATURES[idx]
        if not f["values"]:
            return
        if f.get("kind") == "boost":
            return self.open_boost_config(idx)
        if f.get("kind") == "adv":
            return self.open_adv_panel(idx)
        if f.get("kind") == "items":
            return self.open_items_panel(idx)
        if f.get("kind") in ("bag", "cult"):
            return self.open_bag_config(idx)
        # 点【配置】就是要用这个功能 → 自动勾选启用（V2.4.5）
        # 以前必须先在列表里勾选，很多人只开配置面板，结果脚本没 enable，一律读不到
        if not self.feat_vars[idx].get():
            self.on_feature_toggle(idx)
        # 每次重建，避免残留状态导致"关掉再开不出来"
        if self.cfg_win is not None:
            try:
                self.cfg_win.destroy()
            except Exception:
                pass
            self.cfg_win = None

        rows = f["values"]
        W = CFG_W
        # 行高自适应：小屏幕上压缩，避免窗口超出屏幕
        row_h = 48
        try:
            avail = self.root.winfo_screenheight() - 130
        except Exception:
            avail = 900
        while row_h > 32 and (CFG_TITLE_H + 112 + len(rows) * row_h + 70) > avail:
            row_h -= 4
        H = CFG_TITLE_H + 112 + len(rows) * row_h + 70

        win = tk.Toplevel(self.root)
        win.withdraw()          # 关键：先藏起来，全部画完再显示，避免白框闪一下
        win.title(f"配 置 · {f['name']}")
        win.configure(bg=C.INK)
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.hide_config)
        try:
            ico = res_path("app.ico")
            if os.path.exists(ico):
                win.iconbitmap(ico)
        except Exception:
            pass
        self.cfg_win = win
        self.cfg_rows = []
        self.cfg_feature = idx
        self.cfg_hint = f.get("hint", "")

        cv = tk.Canvas(win, width=W, height=H, highlightthickness=0, bd=0, bg=C.INK)
        cv.pack(fill='both', expand=True)
        self._init_canvas(cv)
        bgp = _ui_bg(W, H, os.path.join(UI_DIR, f'bg_cfg2_{W}x{H}.png'), 0.42)
        bgid = None
        if bgp and os.path.exists(bgp):
            try:
                img = tk.PhotoImage(file=bgp)
                bgid = cv.create_image(0, 0, image=img, anchor='nw')
                cv._bgref = img
            except Exception:
                pass

        cv.create_text(34, 44, text="数 值 铭 刻", font=FONT_HEAD, fill=C.GOLD_HI, anchor='w')
        cv.create_text(34, 76, text="触发：" + f.get("hint", ""),
                       font=FONT_SMALL, fill=C.JADE, anchor='w')
        self._diamond(cv, W - 44, 46, 5)
        cv.create_line(34, 96, W - 34, 96, fill=C.LINE_SOFT)

        y = 112
        for rid, rname in rows:
            cv.create_rectangle(22, y - 8, W - 22, y + row_h - 8, fill=C.PANEL, outline='')
            cv.create_rectangle(22, y, 25, y + 32, fill=C.GOLD_DIM, outline='')
            cv.create_text(40, y + 17, text=rname, font=FONT_SMALL, fill=C.TEXT, anchor='w')
            var = tk.StringVar()
            ent = tk.Entry(win, textvariable=var, font=FONT_NORMAL,
                           bg=C.ENTRY_BG, fg=C.ENTRY_FG,
                           insertbackground=C.ENTRY_INS, relief='flat', bd=0,
                           highlightthickness=1, highlightbackground=C.LINE,
                           highlightcolor=C.GOLD)
            cv.create_window(200, y, window=ent, width=210, height=32, anchor='nw')
            self._rect_button(cv, 422, y, 72, 32, "读 取",
                              (lambda r=rid: self.on_read_value(r)), f'rd{rid}', small=True)
            self._rect_button(cv, 500, y, 92, 32, "锁 定",
                              (lambda r=rid, v=var: self.on_freeze(r, v)),
                              f'fz{rid}', small=True)
            self.cfg_rows.append((rid, var))
            y += row_h

        by = y + 10
        self._rect_button(cv, W // 2 - 124, by, 116, 34, "全 部 写 入",
                          self.on_write_all, 'cfgwrite')
        self._rect_button(cv, W // 2 + 8, by, 116, 34, "关 闭",
                          self.hide_config, 'cfgclose')

        # 内容整体下移，给自绘标题栏腾位置
        cv.addtag_all('content')
        if bgid is not None:
            cv.dtag(bgid, 'content')
        cv.move('content', 0, CFG_TITLE_H)
        for h in cv._bwf_hits:          # 命中区跟随下移
            h['y0'] += CFG_TITLE_H
            h['y1'] += CFG_TITLE_H

        try:
            self.root.update_idletasks()
            mx = self.root.winfo_rootx()
            my = self.root.winfo_rooty()
            mw = self.root.winfo_width()
            mh = self.root.winfo_height()
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            x = mx + (mw - W) // 2
            yy = my + (mh - H) // 2
            x = max(0, min(x, sw - W))
            yy = max(0, min(yy, sh - H - 40))
            win.geometry(f"{W}x{H}+{x}+{yy}")
        except Exception:
            win.geometry(f"{W}x{H}")

        # 去掉系统标题栏，画自绘标题栏
        win.update_idletasks()
        chwnd = self._apply_borderless(win, W, H)
        self._draw_toolbar(cv, win, W, f"配 置 · {f['name']}", chwnd,
                           th=CFG_TITLE_H, on_close=self.hide_config)

        win.deiconify()
        try:
            win.update_idletasks()      # 立即完成布局+重绘 → 第一帧就带完整画面
            win.update_idletasks()
        except Exception:
            pass
        win.lift()
        win.focus_force()

    def _selftest_report(self, feature_idx):
        lines = []
        try:
            f = FEATURES[feature_idx]
            lines.append(f"feature={f['name']} values={len(f['values'])}")
            w = self.cfg_win
            lines.append("cfg_win mapped=%s geom=%s" % (
                w.winfo_ismapped() if w else None, w.winfo_geometry() if w else None))
            for i, (rid, var) in enumerate(self.cfg_rows):
                lines.append("  row[%d] rid=%s val=%r" % (i, rid, var.get()))
            lines.append("main geom=" + self.root.winfo_geometry())
            lines.append("feat_items=%d" % len(self.feat_items))
        except Exception as e:
            lines.append("SELFTEST ERROR: " + repr(e))
        out = os.path.join(TMP, "bwf_selftest.txt")
        open(out, 'w', encoding='utf-8').write("\n".join(lines))
        print("selftest written:", out)

    # ---------- 属性强化（专用面板） ----------
    # 原理：hook 各属性 getter 的返回值，只影响战斗计算，不写游戏内存（写真实内存会崩）。
    # 因此游戏内属性面板数字不会变，这是正常的；血条/伤害按强化值走。
    def open_boost_config(self, idx):
        f = FEATURES[idx]
        if not self.feat_vars[idx].get():
            self.on_feature_toggle(idx)
        if self.cfg_win is not None:
            try:
                self.cfg_win.destroy()
            except Exception:
                pass
            self.cfg_win = None

        self.cfg_rows = []
        self.cfg_feature = idx
        self.cfg_hint = f.get("hint", "")
        rows = f["values"]
        W = CFG_W
        row_h = 52
        H = CFG_TITLE_H + 112 + len(rows) * row_h + 108

        win = tk.Toplevel(self.root)
        win.withdraw()
        win.title(f"配 置 · {f['name']}")
        win.configure(bg=C.INK)
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.hide_config)
        try:
            ico = res_path("app.ico")
            if os.path.exists(ico):
                win.iconbitmap(ico)
        except Exception:
            pass
        self.cfg_win = win

        cv = tk.Canvas(win, width=W, height=H, highlightthickness=0, bd=0, bg=C.INK)
        cv.pack(fill='both', expand=True)
        self._init_canvas(cv)
        self.boost_cv = cv
        bgp = _ui_bg(W, H, os.path.join(UI_DIR, f'bg_cfg2_{W}x{H}.png'), 0.42)
        bgid = None
        if bgp and os.path.exists(bgp):
            try:
                img = tk.PhotoImage(file=bgp)
                bgid = cv.create_image(0, 0, image=img, anchor='nw')
                cv._bgref = img
            except Exception:
                pass

        cv.create_text(34, 44, text="属 性 强 化", font=FONT_HEAD, fill=C.GOLD_HI, anchor='w')
        cv.create_text(34, 76, text="战斗中生效 · 只改计算用的返回值；血量上限需重进战斗才刷新",
                       font=FONT_SMALL, fill=C.JADE, anchor='w')
        self._diamond(cv, W - 44, 46, 5)
        cv.create_line(34, 96, W - 34, 96, fill=C.LINE_SOFT)

        y = 112
        for rid, rname in rows:
            cv.create_rectangle(22, y - 8, W - 22, y + row_h - 8, fill=C.PANEL, outline='')
            cv.create_rectangle(22, y, 25, y + 32, fill=C.GOLD_DIM, outline='')
            cv.create_text(40, y + 17, text=rname, font=FONT_NORMAL, fill=C.TEXT, anchor='w')
            var = tk.StringVar()
            ent = tk.Entry(win, textvariable=var, font=FONT_NORMAL,
                           bg=C.ENTRY_BG, fg=C.ENTRY_FG,
                           insertbackground=C.ENTRY_INS, relief='flat', bd=0,
                           highlightthickness=1, highlightbackground=C.LINE,
                           highlightcolor=C.GOLD, justify='center')
            cv.create_window(150, y, window=ent, width=170, height=32, anchor='nw')
            cv.create_text(336, y + 17, text="0 = 不改（保持原值）",
                           font=FONT_SMALL, fill=C.TEXT3, anchor='w')
            self.cfg_rows.append((rid, var))
            y += row_h

        self.boost_status = cv.create_text(
            34, y + 4, text="当前状态：待填数值（0 表示不改）",
            font=FONT_SMALL, fill=C.TEXT2, anchor='w')
        by = y + 36
        self._rect_button(cv, W // 2 - 205, by, 160, 34, "应 用 并 生 效",
                          self.on_boost_apply, 'bapply', accent=True)
        self._rect_button(cv, W // 2 - 35, by, 110, 34, "全 部 归 零",
                          self.on_boost_reset, 'breset', small=True)
        self._rect_button(cv, W // 2 + 85, by, 110, 34, "关 闭",
                          self.hide_config, 'bclose', small=True)

        cv.addtag_all('content')
        if bgid is not None:
            cv.dtag(bgid, 'content')
        cv.move('content', 0, CFG_TITLE_H)
        for h in cv._bwf_hits:
            h['y0'] += CFG_TITLE_H
            h['y1'] += CFG_TITLE_H

        try:
            self.root.update_idletasks()
            mx = self.root.winfo_rootx()
            my = self.root.winfo_rooty()
            mw = self.root.winfo_width()
            mh = self.root.winfo_height()
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            x = mx + (mw - W) // 2
            yy = my + (mh - H) // 2
            x = max(0, min(x, sw - W))
            yy = max(0, min(yy, sh - H - 40))
            win.geometry(f"{W}x{H}+{x}+{yy}")
        except Exception:
            win.geometry(f"{W}x{H}")

        win.update_idletasks()
        chwnd = self._apply_borderless(win, W, H)
        self._draw_toolbar(cv, win, W, f"配 置 · {f['name']}", chwnd,
                           th=CFG_TITLE_H, on_close=self.hide_config)

        win.deiconify()
        try:
            win.update_idletasks()
            win.update_idletasks()
        except Exception:
            pass
        win.lift()
        win.focus_force()

    def _boost_msg(self, txt, color=None):
        try:
            if (self.cfg_win is not None and self.cfg_win.winfo_exists()
                    and getattr(self, 'boost_status', None) is not None):
                self.boost_cv.itemconfig(self.boost_status, text="当前状态：" + txt,
                                         fill=color or C.TEXT2)
        except Exception:
            pass

    def _live_pid(self):
        """重新挑一次游戏进程（同名进程可能有好几个，游戏重启后 PID 也会变）"""
        pid = find_process('WorldApart.exe')
        if pid and pid != self.attached_pid:
            log_boot('pid refresh: %d -> %d' % (self.attached_pid, pid))
            self.attached_pid = pid
        return pid or self.attached_pid

    def _boost_injector(self):
        """惰性创建注入器（绑定当前游戏进程）"""
        pid = self._live_pid()
        if not pid:
            raise RuntimeError("还没连上游戏：先开游戏并进存档")
        obj = getattr(self, 'boost_obj', None)
        if obj is not None and obj.pid == pid:
            return obj
        from boost import Boost as _Boost
        obj = _Boost(pid)
        self.boost_obj = obj
        return obj

    def on_boost_apply(self):
        vals, bad = [], []
        for rid, var in self.cfg_rows:
            txt = var.get().strip() or '0'
            try:
                fv = float(txt)
            except ValueError:
                bad.append(self._fname(rid))
                continue
            if fv < 0 or fv > 99999:
                bad.append(self._fname(rid))
                continue
            vals.append(fv)
        if bad:
            self._boost_msg("数值不合法：" + "、".join(bad) + "（只能填 0～99999）", C.RED)
            return
        try:
            b = self._boost_injector()
            b.install()
            b.set_values(vals)
        except Exception as e:
            self._boost_msg("注入失败：" + str(e), C.RED)
            log_boot('boost fail: %r' % e)
            return
        nz = [(self._fname(rid), v) for (rid, _), v in zip(self.cfg_rows, vals) if v > 0]
        if nz:
            self._boost_msg("已生效 " + " / ".join("%s %g" % (a, v) for a, v in nz)
                            + "　→ 进战斗即按此值算", C.JADE)
        else:
            self._boost_msg("已归零：完全按游戏原始数值计算", C.JADE)

    def on_boost_reset(self):
        for rid, var in self.cfg_rows:
            var.set('0')
        self.on_boost_apply()

    def on_cult_apply(self):
        pid = self._live_pid()
        if not pid:
            self._boost_msg("还没连上游戏：先开游戏并进存档", C.RED)
            return
        if len(self.cfg_rows) < 2:
            return
        try:
            cur = int(float(self.cfg_rows[0][1].get().strip() or '0'))
            tgt = int(float(self.cfg_rows[1][1].get().strip() or '0'))
        except ValueError:
            self._boost_msg("两个框都要填数字", C.RED)
            return
        if cur <= 0:
            self._boost_msg("当前修为要照属性面板填，不能是 0", C.RED)
            return
        if not (1 <= tgt <= 2000000000):
            self._boost_msg("目标修为取 1 ~ 20 亿", C.RED)
            return
        self._boost_msg("正在扫描修为（约 20~40 秒）…", C.GOLD)

        def work():
            try:
                from bag import BagTool
                t = BagTool(pid)
                total, ok = t.set_cultivate(cur, tgt)
                self.task_q.put(("cult", (total, ok, "")))
            except Exception as e:
                self.task_q.put(("cult", (0, 0, str(e))))

        threading.Thread(target=work, daemon=True).start()

    def boost_uninstall(self):
        obj = getattr(self, 'boost_obj', None)
        if obj is None:
            return
        try:
            obj.uninstall()
        except Exception:
            pass
        self.boost_obj = None

    # ---------- 物品数量（专用面板） ----------
    def open_bag_config(self, idx):
        f = FEATURES[idx]
        if not self.feat_vars[idx].get():
            self.on_feature_toggle(idx)
        if self.cfg_win is not None:
            try:
                self.cfg_win.destroy()
            except Exception:
                pass
            self.cfg_win = None

        self.cfg_rows = []
        self.cfg_feature = idx
        self.cfg_hint = f.get("hint", "")
        rows = f["values"]
        W = CFG_W
        row_h = 52
        H = CFG_TITLE_H + 112 + len(rows) * row_h + 108

        win = tk.Toplevel(self.root)
        win.withdraw()
        win.title(f"配 置 · {f['name']}")
        win.configure(bg=C.INK)
        win.resizable(False, False)
        win.protocol("WM_DELETE_WINDOW", self.hide_config)
        try:
            ico = res_path("app.ico")
            if os.path.exists(ico):
                win.iconbitmap(ico)
        except Exception:
            pass
        self.cfg_win = win

        cv = tk.Canvas(win, width=W, height=H, highlightthickness=0, bd=0, bg=C.INK)
        cv.pack(fill='both', expand=True)
        self._init_canvas(cv)
        self.boost_cv = cv
        bgp = _ui_bg(W, H, os.path.join(UI_DIR, f'bg_cfg2_{W}x{H}.png'), 0.42)
        bgid = None
        if bgp and os.path.exists(bgp):
            try:
                img = tk.PhotoImage(file=bgp)
                bgid = cv.create_image(0, 0, image=img, anchor='nw')
                cv._bgref = img
            except Exception:
                pass

        _is_cult = f.get("kind") == "cult"
        _title = "修 为 修 改" if _is_cult else "物 品 数 量"
        _sub = ("填当前修为和目标值，写入后自动结算升级"
                if _is_cult else "扫描背包，把堆叠物品数量抬到指定值")
        cv.create_text(34, 44, text=_title, font=FONT_HEAD, fill=C.GOLD_HI, anchor='w')
        cv.create_text(34, 76, text=_sub,
                       font=FONT_SMALL, fill=C.JADE, anchor='w')
        self._diamond(cv, W - 44, 46, 5)
        cv.create_line(34, 96, W - 34, 96, fill=C.LINE_SOFT)

        y = 112
        for rid, rname in rows:
            cv.create_rectangle(22, y - 8, W - 22, y + row_h - 8, fill=C.PANEL, outline='')
            cv.create_rectangle(22, y, 25, y + 32, fill=C.GOLD_DIM, outline='')
            cv.create_text(40, y + 17, text=rname, font=FONT_NORMAL, fill=C.TEXT, anchor='w')
            _defv = ('0' if rname == '当前修为' else '9999999') if f.get("kind") == "cult" else '99'
            var = tk.StringVar(value=_defv)
            ent = tk.Entry(win, textvariable=var, font=FONT_NORMAL,
                           bg=C.ENTRY_BG, fg=C.ENTRY_FG,
                           insertbackground=C.ENTRY_INS, relief='flat', bd=0,
                           highlightthickness=1, highlightbackground=C.LINE,
                           highlightcolor=C.GOLD, justify='center')
            cv.create_window(150, y, window=ent, width=170, height=32, anchor='nw')
            _tip = ("照属性面板照抄" if rname == '当前修为' else "填 9999999 可连升")
            if f.get("kind") != "cult":
                _tip = "建议 99，最多 9999"
            cv.create_text(336, y + 17, text=_tip,
                           font=FONT_SMALL, fill=C.TEXT3, anchor='w')
            self.cfg_rows.append((rid, var))
            y += row_h

        self.boost_status = cv.create_text(
            34, y + 4, text="当前状态：待填目标数量",
            font=FONT_SMALL, fill=C.TEXT2, anchor='w')
        by = y + 36
        self._rect_button(cv, W // 2 - 205, by, 160, 34,
                          "写 入 修 为" if _is_cult else "扫 描 并 写 入",
                          self.on_cult_apply if _is_cult else self.on_bag_apply,
                          'bagapply', accent=True)
        self._rect_button(cv, W // 2 - 35, by, 110, 34, "关 闭",
                          self.hide_config, 'bagclose', small=True)

        cv.addtag_all('content')
        if bgid is not None:
            cv.dtag(bgid, 'content')
        cv.move('content', 0, CFG_TITLE_H)
        for h in cv._bwf_hits:
            h['y0'] += CFG_TITLE_H
            h['y1'] += CFG_TITLE_H

        try:
            self.root.update_idletasks()
            mx = self.root.winfo_rootx()
            my = self.root.winfo_rooty()
            mw = self.root.winfo_width()
            mh = self.root.winfo_height()
            sw = self.root.winfo_screenwidth()
            sh = self.root.winfo_screenheight()
            x = mx + (mw - W) // 2
            yy = my + (mh - H) // 2
            x = max(0, min(x, sw - W))
            yy = max(0, min(yy, sh - H - 40))
            win.geometry(f"{W}x{H}+{x}+{yy}")
        except Exception:
            win.geometry(f"{W}x{H}")

        win.update_idletasks()
        chwnd = self._apply_borderless(win, W, H)
        self._draw_toolbar(cv, win, W, f"配 置 · {f['name']}", chwnd,
                           th=CFG_TITLE_H, on_close=self.hide_config)
        win.deiconify()
        try:
            win.update_idletasks()
            win.update_idletasks()
        except Exception:
            pass
        win.lift()
        win.focus_force()

    def on_bag_apply(self):
        pid_live = self._live_pid()
        if not pid_live:
            self._boost_msg("还没连上游戏：先开游戏并进存档", C.RED)
            return
        txt = self.cfg_rows[0][1].get().strip() or '99'
        try:
            target = int(float(txt))
        except ValueError:
            self._boost_msg("目标数量必须是数字", C.RED)
            return
        if not (1 <= target <= 9999):
            self._boost_msg("目标数量取 1~9999", C.RED)
            return
        self._boost_msg("正在扫描背包（约 20~40 秒，期间别关游戏）…", C.GOLD)
        pid = pid_live

        def work():
            try:
                from bag import BagTool
                t = BagTool(pid)
                n, s2 = t.set_all_counts(target)
                self.task_q.put(("bag", (n, s2, "")))
            except Exception as e:
                self.task_q.put(("bag", (0, 0, str(e))))

        threading.Thread(target=work, daemon=True).start()

    def hide_config(self):
        if self.cfg_win is not None and self.cfg_win.winfo_exists():
            self.cfg_win.withdraw()

    def on_read_value(self, rid):
        self.pending_gets[rid] = time.time()
        self.send_cmd(f"GET|{rid}")
        self.set_status(detail="读取中…")

    def fill_config_value(self, rid, val):
        for r, var in self.cfg_rows:
            if r == rid:
                if val.startswith('?') or val == 'READERR' or val == '':
                    var.set('')
                    self.set_status(detail='读不到：' + getattr(self, 'cfg_hint', '去游戏里对应界面操作一次'))
                else:
                    var.set(val)
                break

    def on_freeze(self, rid, var):
        """锁定/解锁：用 CE 冻结把数值焊死（升级重算也覆盖不掉）"""
        key = ('frz', rid)
        locked = key in self.frozen
        if locked:
            self.send_cmd('FRZ|%d|0' % rid)
            self.frozen.discard(key)
            self.set_status(detail='已解锁 %s（升级又会被重算）' % self._fname(rid))
        else:
            v = var.get().strip()
            if not v:
                self.set_status(detail='先填数值再锁定')
                return
            self.send_cmd('FRZ|%d|1|%s' % (rid, v))
            self.frozen.add(key)
            self.set_status(detail='已锁定 %s = %s，升级也不会被覆盖'
                            % (self._fname(rid), v))

    def _fname(self, rid):
        for f in FEATURES:
            for vid, name in f['values']:
                if vid == rid:
                    return name
        return 'ID %d' % rid

    def on_write_all(self):
        pairs = [(rid, var.get().strip()) for rid, var in self.cfg_rows]
        pairs = [(r, v) for r, v in pairs if v != ""]
        if not pairs:
            self.set_status(detail="没有需要写入的数值")
            return
        self.pending_sets = {r: v for r, v in pairs}
        self.verify_vals = {}
        self.write_total = len(pairs)
        self.write_ok = 0
        self.write_t0 = time.time()
        self.set_status(detail="正在写入 %d 项…" % len(pairs))
        for r, v in pairs:
            self.send_cmd("SET|%d|%s" % (r, v))


def selftest():
    app = App()
    def step1():
        app.open_config(5)
        app.root.after(1000, step2)
    def step2():
        app._selftest_report(5)
        app.on_exit()
    app.root.after(1200, step1)
    app.root.mainloop()


def uitest():
    """进程内合成事件自测：不启动 CE，直接验证点击命中"""
    os.environ['BWF_NOBOOT'] = '1'
    app = App()
    root = app.root
    res = []

    def click(x, y, canvas=None):
        c = canvas if canvas is not None else app.cv
        c.event_generate('<Motion>', x=x, y=y, warp=False)
        c.event_generate('<Button-1>', x=x, y=y, warp=False)
        root.update()

    try:
        for _ in range(8):
            root.update()
            time.sleep(0.04)

        R0 = 298                       # 第一行 y
        RH = 44                        # 行高 40 + 间距 4
        kinds = [h['kind'] for h in app.cv._bwf_hits]
        res.append(('自绘标题栏已绘制', 'drag' in kinds))

        click(300, R0 + 20)
        res.append(('行1 空白区点击 -> 勾选', app.feat_vars[0].get() is True))
        click(300, R0 + 20)
        res.append(('行1 再点 -> 取消', app.feat_vars[0].get() is False))
        click(69, R0 + 20)
        res.append(('行1 复选框区 -> 勾选', app.feat_vars[0].get() is True))
        click(130, R0 + RH + 20)
        res.append(('行2 名称区 -> 勾选', app.feat_vars[1].get() is True))
        click(300, R0 + 42)
        res.append(('行间隙不误触', app.feat_vars[2].get() is False))
        click(20, R0 + 20)
        res.append(('行左侧空白不误触', app.feat_vars[3].get() is False))

        click(627, R0 + 6 + 14)
        okcfg = app.cfg_win is not None and app.cfg_win.winfo_exists()
        res.append(('行1 配置按钮 -> 打开窗口', okcfg))
        if okcfg:
            root.update()
            cv2 = None
            for w in app.cfg_win.winfo_children():
                if isinstance(w, tk.Canvas):
                    cv2 = w
            n = len(FEATURES[0]['values'])
            by = 112 + n * 48 + 10
            click(CFG_W // 2 + 8 + 58, by + CFG_TITLE_H + 17, canvas=cv2)
            root.update()
            res.append(('配置窗口 关闭按钮', not app.cfg_win.winfo_ismapped()))
            res.append(('配置窗口 标题栏', any(k == 'drag' for k in
                                              [h['kind'] for h in cv2._bwf_hits])))

        click(300, 500)     # 空白处
        res.append(('总计命中区 >= 14', len(app.cv._bwf_hits) >= 14))

        # 标题栏按钮 / 最小化 / 拖动
        tb = [h for h in app.cv._bwf_hits if h['kind'] == 'btn' and h['y1'] <= TITLE_H]
        res.append(('标题栏按钮 = 3', len(tb) == 3))
        try:
            app.root.iconify()
            root.update()
            time.sleep(0.25)
            res.append(('最小化生效', bool(_U32.IsIconic(app.hwnd))))
            app.root.deiconify()
            root.update()
            time.sleep(0.25)
            res.append(('恢复生效', not bool(_U32.IsIconic(app.hwnd))))
        except Exception:
            res.append(('最小化/恢复', False))
        try:
            r0 = wintypes.RECT()
            _U32.GetWindowRect(app.hwnd, ctypes.byref(r0))
            Ev = type('E', (), {})
            e1 = Ev()
            e1.x_root, e1.y_root = r0.left + 100, r0.top + 20
            e2 = Ev()
            e2.x_root, e2.y_root = r0.left + 140, r0.top + 60
            app._begin_drag(app.hwnd, e1)
            app._cv_drag(app.cv, e2)
            app._cv_release(app.cv, e2)
            root.update()
            r1 = wintypes.RECT()
            _U32.GetWindowRect(app.hwnd, ctypes.byref(r1))
            res.append(('拖动位移 (%.0f,%.0f)' % (r1.left - r0.left, r1.top - r0.top),
                        (r1.left - r0.left, r1.top - r0.top) == (40, 40)))
        except Exception:
            res.append(('拖动', False))
    except Exception:
        import traceback
        res.append(('EXC', traceback.format_exc()))

    print('=== UI 自测 ===')
    bad = 0
    for name, ok in res:
        print(('  ✅ ' if ok else '  ❌ ') + str(name) + ('' if ok else '  >> ' + str(ok)))
        if not ok:
            bad += 1
    print('=== %s ===' % ('ALL PASS' if bad == 0 else '%d 项失败' % bad))
    try:
        root.destroy()
    except Exception:
        pass
    return 0 if bad == 0 else 1


def shotcfg():
    """供截图用：打开配置窗口后停留"""
    os.environ['BWF_NOBOOT'] = '1'
    app = App()
    app.root.after(600, lambda: app.open_config(5))
    app.root.after(12000, app.root.destroy)
    app.root.mainloop()


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    if "--uitest" in sys.argv:
        sys.exit(uitest())
    if "--shotcfg" in sys.argv:
        shotcfg()
        return
    try:
        _main_impl()
    except Exception as e:
        import traceback
        log_boot('FATAL ' + traceback.format_exc())
        try:
            root = tk.Tk()
            root.withdraw()
            root.attributes('-topmost', True)
            messagebox.showerror(APP_NAME, f"启动异常：{e}")
            root.destroy()
        except Exception:
            pass


def _main_impl():
    log_boot('start')
    if not single_instance():
        if activate_existing():
            log_boot('already running -> activated existing window')
        else:
            log_boot('already running -> no window found, show tip')
            root = tk.Tk()
            root.withdraw()
            root.attributes('-topmost', True)
            messagebox.showwarning(
                APP_NAME, "修改器已经在运行中。\n\n请在任务栏中查找已打开的窗口；"
                          "如果看不到，请到任务管理器结束 BWFMod 相关进程后重试。")
            root.destroy()
        return
    log_boot('single instance ok')
    app = App()
    app.root.mainloop()
    log_boot('exit')


if __name__ == '__main__':
    main()
