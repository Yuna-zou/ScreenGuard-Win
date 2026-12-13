"""
ScreenGuard v1.0 - 投屏/会议屏幕保护工具
在投屏/会议时自动保护微信和钉钉的聊天内容

功能：
- 检测会议软件运行 或 双屏复制模式 → 自动覆盖微信/钉钉窗口
- 鼠标浮入覆盖区域时显示"展示聊天内容"按钮
- 点击按钮需输入验证码才能解锁
- 解锁后自动重新锁定（默认60秒）
- 系统托盘常驻，支持设置和退出
- 开机自启（可通过设置关闭）
"""

import ctypes
import ctypes.wintypes
# 设置 DPI 感知（必须在 tkinter 之前）
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

import tkinter as tk
from tkinter import ttk
from tkinter import colorchooser
import json
import os
import sys
import subprocess
import threading
import time
import winreg
from pathlib import Path

try:
    from PIL import Image, ImageDraw
    import pystray
    _TRAY_OK = True
except ImportError:
    _TRAY_OK = False

# ═══════════════════════════════════════════════════════════════════
# 常量
# ═══════════════════════════════════════════════════════════════════

APP_NAME = "ScreenGuard"
VERSION = "1.0"
CFG_DIR = Path(os.environ.get("LOCALAPPDATA", os.path.expanduser(r"~\AppData\Local"))) / APP_NAME
CFG_FILE = CFG_DIR / "config.json"
LOG_FILE = CFG_DIR / "debug.log"
SELF_PATH = Path(__file__).resolve()


def _log(msg):
    """写调试日志到文件"""
    try:
        import datetime
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"{ts} {msg}\n")
    except Exception:
        pass

DEFAULTS = {
    "protect_wechat": True,
    "protect_dingtalk": True,
    "protect_feishu": True,
    "protect_wecom": True,
    "unlock_code": "0000",
    "unlock_code_required": False,
    "relock_sec": 60,
    "relock_enabled": False,
    "opacity": 0.95,
    "overlay_color": "#e8e8e8",
    "auto_start": True,
    "enabled": True,
}

# ─── Win32 API ───
user32 = ctypes.windll.user32

GWL_EXSTYLE       = -20
WS_EX_LAYERED     = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW  = 0x00000080
WS_EX_TOPMOST     = 0x00000008
SM_CMONITORS      = 80
DISP_ATTACHED     = 0x00000001
DISP_MIRRORING    = 0x08000000  # 复制/镜像模式标志
SWP_FLAGS         = 0x0001 | 0x0002 | 0x0010  # NOSIZE | NOMOVE | NOACTIVATE


class DISPLAY_DEVICE(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("DeviceName", ctypes.c_wchar * 32),
        ("DeviceString", ctypes.c_wchar * 128),
        ("StateFlags", ctypes.c_ulong),
        ("DeviceID", ctypes.c_wchar * 128),
        ("DeviceKey", ctypes.c_wchar * 128),
    ]


# ─── 目标应用定义 ───
TARGETS = {
    "wechat": {
        "name": "微信",
        "classes": ["WeChatMainWndForPC"],
        "titles": ["微信"],
        "cfg_key": "protect_wechat",
    },
    "dingtalk": {
        "name": "钉钉",
        "classes": ["DingTalk", "StandardFrame_DingTalk"],
        "titles": ["钉钉", "DingTalk"],
        "cfg_key": "protect_dingtalk",
    },
    "feishu": {
        "name": "飞书",
        "classes": ["Chrome_WidgetWin_1"],
        "titles": ["飞书"],
        "cfg_key": "protect_feishu",
    },
    "wecom": {
        "name": "企业微信",
        "classes": ["WeWorkWindow"],
        "titles": ["企业微信"],
        "cfg_key": "protect_wecom",
    },
}

MEETING_APPS = [
    "wemeet", "wemeetcore",  # 腾讯会议
    "WeMeetApp",              # 腾讯会议(实际进程名)
    "zoom",                   # Zoom
    "teams", "ms-teams",      # Teams
    "feishu", "lark",         # 飞书
]


# ═══════════════════════════════════════════════════════════════════
# 配置管理
# ═══════════════════════════════════════════════════════════════════

class Config:
    """读写 config.json"""

    def __init__(self):
        CFG_DIR.mkdir(parents=True, exist_ok=True)
        self._d = dict(DEFAULTS)
        if CFG_FILE.exists():
            try:
                with open(CFG_FILE, encoding="utf-8") as f:
                    self._d.update(json.load(f))
            except Exception:
                pass
        self.save()

    def save(self):
        with open(CFG_FILE, "w", encoding="utf-8") as f:
            json.dump(self._d, f, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._d.get(key, default if default is not None else DEFAULTS.get(key))

    def set(self, key, val):
        self._d[key] = val
        self.save()


# ═══════════════════════════════════════════════════════════════════
# Win32 工具函数
# ═══════════════════════════════════════════════════════════════════

def get_cursor():
    """全局鼠标坐标"""
    pt = ctypes.wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def get_rect(hwnd):
    """窗口 (x, y, w, h)"""
    r = ctypes.wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def get_title(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def get_class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def is_visible(hwnd):
    return bool(user32.IsWindowVisible(hwnd))


def is_minimized(hwnd):
    return bool(user32.IsIconic(hwnd))


_ENUM_RESULT = []
_ENUM_CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)(
    lambda hwnd, _: (_ENUM_RESULT.append(hwnd) if is_visible(hwnd) else None, True)[-1]
)

def enum_visible():
    """列出所有可见顶层窗口"""
    _ENUM_RESULT.clear()
    user32.EnumWindows(_ENUM_CB, 0)
    return list(_ENUM_RESULT)


def set_ex_style(hwnd, bits, enable):
    """修改窗口扩展样式"""
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    if enable:
        style |= bits
    else:
        style &= ~bits
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)


def set_topmost(hwnd):
    """置顶"""
    user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, SWP_FLAGS)

def place_above(overlay_hwnd, target_hwnd):
    """将覆盖层放置在目标窗口正上方（在 z-order 中），不使用 HWND_TOPMOST
    SetWindowPos(hwnd, insert_after) 实际上是把 hwnd 放到 insert_after 的下方
    所以要放到 target 上方，需要找到 target 的上一个窗口，然后放到它后面"""
    GW_HWNDPREV = 3
    target_prev = user32.GetWindow(target_hwnd, GW_HWNDPREV)
    if target_prev:
        # 放到 target_prev 后面 → 就在 target 的正上方
        user32.SetWindowPos(overlay_hwnd, target_prev, 0, 0, 0, 0, SWP_FLAGS)
    else:
        # target 在最顶部，覆盖层也放到最顶部
        user32.SetWindowPos(overlay_hwnd, 0, 0, 0, 0, 0, SWP_FLAGS)  # HWND_TOP = 0


def get_visible_screen_rect():
    """获取所有可见屏幕的联合矩形 (x, y, w, h)"""
    SM_XVIRTUALSCREEN = 76
    SM_YVIRTUALSCREEN = 77
    SM_CXVIRTUALSCREEN = 78
    SM_CYVIRTUALSCREEN = 79
    x = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    y = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    w = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    h = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    return x, y, w, h


def clip_rect_to_screen(rx, ry, rw, rh):
    """将矩形裁剪到可见屏幕范围内"""
    sx, sy, sw, sh = get_visible_screen_rect()
    # 计算交集
    left = max(rx, sx)
    top = max(ry, sy)
    right = min(rx + rw, sx + sw)
    bottom = min(ry + rh, sy + sh)
    if right <= left or bottom <= top:
        return None  # 完全在屏幕外
    return left, top, right - left, bottom - top


def get_hwnd_for_toplevel(win):
    """获取 tkinter Toplevel 的真实 HWND"""
    hwnd = win.winfo_id()
    parent = user32.GetParent(hwnd)
    return parent if parent else hwnd


# ═══════════════════════════════════════════════════════════════════
# 检测函数
# ═══════════════════════════════════════════════════════════════════

def _has_visible_child_of_class(parent_hwnd, child_class):
    """检查父窗口是否有指定类名的可见子窗口"""
    child = user32.GetWindow(parent_hwnd, 5)  # GW_CHILD
    child_class_lower = child_class.lower()
    while child:
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(child, buf, 256)
        if buf.value.lower() == child_class_lower and is_visible(child):
            return True
        child = user32.GetWindow(child, 2)  # GW_HWNDNEXT
    return False


def find_targets():
    """查找微信/钉钉聊天窗口，返回 [(hwnd, app_id), ...]
    只覆盖聊天页面，排除文章、文档等非聊天窗口"""
    results = []
    seen = set()
    for hwnd in enum_visible():
        if hwnd in seen:
            continue
        cls = get_class(hwnd).lower()
        title = get_title(hwnd)
        for app_id, info in TARGETS.items():
            matched = False

            if app_id == "wechat":
                # 微信：排除内置浏览器文章窗口和企业微信
                if "chrome_widgetwin" in cls:
                    continue
                if "企业" in title:
                    continue
                matched = any(t in title for t in info["titles"])

            elif app_id == "dingtalk":
                # 钉钉：只在聊天子窗口(DingChatWnd)可见时才覆盖
                if not any(t in title for t in info["titles"]):
                    continue
                matched = _has_visible_child_of_class(hwnd, "DingChatWnd")

            elif app_id == "wecom":
                # 企业微信：匹配class+title
                matched = any(c.lower() in cls for c in info["classes"]) and \
                          any(t in title for t in info["titles"])

            elif app_id == "feishu":
                # 飞书：Chromium架构，匹配class+title
                # 消息页有2个Chrome_RenderWidgetHostHWND子窗口，其他页面只有1个
                if not (any(c.lower() in cls for c in info["classes"]) and
                        any(t in title for t in info["titles"])):
                    continue
                chrome_count = 0
                child = user32.GetWindow(hwnd, 5)  # GW_CHILD
                while child:
                    buf = ctypes.create_unicode_buffer(256)
                    user32.GetClassNameW(child, buf, 256)
                    if "Chrome_RenderWidgetHostHWND" in buf.value and is_visible(child):
                        chrome_count += 1
                    child = user32.GetWindow(child, 2)  # GW_HWNDNEXT
                matched = chrome_count >= 2

            else:
                matched = any(c.lower() in cls for c in info["classes"])
                if not matched:
                    matched = any(t in title for t in info["titles"])

            if matched:
                results.append((hwnd, app_id))
                seen.add(hwnd)
                break
    return results


# 会议软件进程名
MEETING_EXES = {p.lower() + ".exe" for p in MEETING_APPS}

# 屏幕共享关键词（窗口标题中出现即认为在共享）
SHARING_KEYWORDS = [
    "共享", "sharing", "sharing.", "presenting",
    "屏幕共享", "正在共享", "screen share", "you are sharing",
    "screen_share_tracker",        # 腾讯会议共享追踪窗口
    "screen_share_float_container", # 腾讯会议共享浮动控件
    "ConfShareControlBar",           # 飞书会议共享控制条
    "LarkSSPromptWindow",            # 飞书共享提示窗口
    "LarkSSPromptDesktop",           # 飞书共享提示桌面窗口
]

# 会议软件窗口类名/标题关键词
MEETING_WINDOW_KEYWORDS = [
    "wemeet", "zoom", "teams", "dingtalk", "feishu", "lark",
    "腾讯会议", "钉钉会议",
]


def _get_meeting_hwnds():
    """获取所有会议软件窗口的 hwnd 列表"""
    result = []
    for hwnd in enum_visible():
        cls = get_class(hwnd).lower()
        title = get_title(hwnd).lower()
        if any(kw in cls or kw in title for kw in MEETING_WINDOW_KEYWORDS):
            result.append(hwnd)
    return result


def is_screen_sharing():
    """检测是否正在进行屏幕共享（扫描所有可见窗口标题，忽略大小写）"""
    keywords_lower = [kw.lower() for kw in SHARING_KEYWORDS]
    for hwnd in enum_visible():
        title = get_title(hwnd)
        if not title:
            continue
        title_lower = title.lower()
        if any(kw in title_lower for kw in keywords_lower):
            return True
    return False


def is_meeting_running():
    """是否有会议软件在运行（进程级别）"""
    try:
        out = subprocess.check_output(
            ["tasklist", "/FO", "CSV", "/NH"],
            timeout=3, stderr=subprocess.DEVNULL,
        ).decode("utf-8", errors="ignore").lower()
        return any(p in out for p in MEETING_EXES)
    except Exception:
        return False


def is_clone_mode():
    """检测复制模式：活跃路径>=2 且 attached设备只有1个"""
    QDC_ONLY_ACTIVE_PATHS = 0x02
    _GetBuf = user32.GetDisplayConfigBufferSizes
    _GetBuf.argtypes = [ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32)]
    _GetBuf.restype = ctypes.c_long

    num_paths = ctypes.c_uint32()
    num_modes = ctypes.c_uint32()
    ret = _GetBuf(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(num_paths), ctypes.byref(num_modes))
    if ret != 0:
        return False

    # 只有1条路径 → 单屏/仅电脑/仅第二屏，不是复制
    if num_paths.value < 2:
        return False

    # 有2+条路径，检查 attached 设备数
    # 复制: attached=1, 扩展: attached=2
    attached = 0
    dev = DISPLAY_DEVICE()
    dev.cb = ctypes.sizeof(dev)
    i = 0
    while user32.EnumDisplayDevicesW(None, i, ctypes.byref(dev), 0):
        if dev.StateFlags & DISP_ATTACHED:
            attached += 1
        i += 1
    return attached < 2


def should_protect(clone=None, sharing=None):
    """满足任一条件即需保护：复制模式 / 屏幕共享"""
    cfg = Config()
    if clone is None:
        clone = is_clone_mode()
    if sharing is None:
        sharing = is_screen_sharing()
    return clone or sharing


# ═══════════════════════════════════════════════════════════════════
# 覆盖窗口信息
# ═══════════════════════════════════════════════════════════════════

class OverlayInfo:
    """单个覆盖窗口的状态"""
    __slots__ = ("hwnd", "app_id", "win", "btn", "hwnd_tk",
                 "locked", "btn_visible", "unlock_time", "_hidden", "_was_minimized")

    def __init__(self, hwnd, app_id, win, btn, hwnd_tk):
        self.hwnd = hwnd          # 目标窗口 HWND
        self.app_id = app_id      # "wechat" / "dingtalk"
        self.win = win            # tk.Toplevel
        self.btn = btn            # tk.Button
        self.hwnd_tk = hwnd_tk    # 覆盖窗口 HWND
        self.locked = True
        self.btn_visible = False
        self.unlock_time = None
        self._hidden = False  # 覆盖层是否被主动隐藏（最小化/解锁）
        self._was_minimized = False  # 上一次检查时目标是否最小化


# ═══════════════════════════════════════════════════════════════════
# 主应用
# ═══════════════════════════════════════════════════════════════════

class MainApp:

    def __init__(self):
        # 单实例检查
        if not self._single_instance():
            sys.exit(0)

        self.cfg = Config()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(APP_NAME)

        self.overlays = {}        # hwnd -> OverlayInfo
        self._running = True
        self._verify_open = False
        self._config_win = None
        self._last_protect = False  # 上一轮保护状态，用于检测变化
        self._protect_since = 0     # 保护条件首次满足的时间戳（防抖）

        # 系统托盘
        self._tray = None
        if _TRAY_OK:
            self._setup_tray()

        # 设置开机自启
        self._set_autostart(self.cfg.get("auto_start", True))

        # 启动监控循环
        self.root.after(500, self._monitor)
        self.root.after(200, self._mouse_check)

        # 运行
        self.root.protocol("WM_DELETE_WINDOW", self._quit)
        try:
            self.root.mainloop()
        except KeyboardInterrupt:
            self._quit()

    # ────────────────────────────────────────────────
    # 单实例
    # ────────────────────────────────────────────────

    @staticmethod
    def _single_instance():
        # Windows 命名互斥锁，比 lock 文件可靠
        _MUTEX_NAME = "Global\\ScreenGuard_SingleInstance_v2"
        handle = ctypes.windll.kernel32.CreateMutexW(None, True, _MUTEX_NAME)
        if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return False
        return True

    # ────────────────────────────────────────────────
    # 系统托盘
    # ────────────────────────────────────────────────

    def _setup_tray(self):
        def make_icon():
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            # 盾牌形状
            d.polygon(
                [(32, 4), (60, 18), (56, 44), (32, 60), (8, 44), (4, 18)],
                fill=(70, 130, 200, 230),
                outline=(40, 90, 160, 255),
            )
            # 锁孔
            d.ellipse([27, 26, 37, 36], fill=(255, 255, 255, 220))
            d.rectangle([30, 34, 34, 44], fill=(255, 255, 255, 220))
            return img

        def on_toggle(icon, item):
            cur = self.cfg.get("enabled", True)
            self.cfg.set("enabled", not cur)
            if cur:
                self._remove_all()

        def on_config(icon, item):
            self.root.after(0, self._show_config)
        def on_quit(icon, item):
            self.root.after(0, self._quit)
        self._tray = pystray.Icon(
            APP_NAME,
            make_icon(),
            f"{APP_NAME} - v{VERSION}",
            menu=pystray.Menu(
                pystray.MenuItem(
                    "启用保护", on_toggle,
                    checked=lambda item: self.cfg.get("enabled", True),
                ),
                pystray.MenuItem("设置", on_config),
                pystray.MenuItem("退出", on_quit),
            ),
        )
        def _tray_run():
            while self._running:
                try:
                    self._tray.run_detached()
                    # run_detached 返回后等待，避免忙重启
                    while self._running:
                        time.sleep(1)
                except Exception:
                    time.sleep(2)
        threading.Thread(target=_tray_run, daemon=True).start()

    # ────────────────────────────────────────────────
    # 监控循环
    # ────────────────────────────────────────────────

    def _monitor(self):
        if not self._running:
            return
        try:
            self._tick()
        except Exception:
            pass
        self.root.after(500, self._monitor)

    def _tick(self):
        _log(f"tick enter enabled={self.cfg.get('enabled', True)} running={self._running}")
        if not self.cfg.get("enabled", True):
            self._remove_all()
            self._last_protect = False
            self._protect_since = 0
            return

        # 只调用一次检测函数，避免 EnumDisplayDevices 重入导致抖动
        clone = is_clone_mode()
        sharing = is_screen_sharing()
        need_protect = should_protect(clone=clone, sharing=sharing)
        now = time.time()

        # 详细日志
        if need_protect or self._last_protect:
            _log(f"tick: need={need_protect} clone={clone} sharing={sharing} "
                 f"last={self._last_protect} overlays={len(self.overlays)}")

        if need_protect:
            # 首次满足保护条件，记录时间
            if self._protect_since == 0:
                self._protect_since = now
            # 防抖：持续满足2秒后才真正激活保护
            if now - self._protect_since >= 2:
                # 保护条件从无到有 → 立即强制锁定所有覆盖
                if not self._last_protect:
                    for info in self.overlays.values():
                        self._relock(info)
                self._manage_overlays()
            # 未满2秒，不创建覆盖层（防闪烁）
        else:
            # 保护条件消失 → 立即移除所有覆盖
            if self._last_protect:
                _log(f"protect lost, removing overlays")
            self._protect_since = 0
            self._remove_all()
        self._last_protect = need_protect

        # 检查自动重新锁定
        now = time.time()
        relock_sec = self.cfg.get("relock_sec", 60) if self.cfg.get("relock_enabled", True) else 0
        for info in list(self.overlays.values()):
            # 清理死窗口
            if not user32.IsWindow(info.hwnd):
                self._remove_overlay(info.hwnd)
                continue
            # 最小化时隐藏覆盖层
            currently_minimized = is_minimized(info.hwnd)
            if currently_minimized:
                if info.locked and not info._hidden:
                    info.win.withdraw()
                    info._hidden = True
                info._was_minimized = True
                continue
            # 目标从最小化恢复 → 重新显示覆盖层
            if info._was_minimized and info._hidden:
                info.win.deiconify()
                info._hidden = False
                try:
                    place_above(info.hwnd_tk, info.hwnd)
                except Exception:
                    pass
                # 恢复后根据状态设置穿透（按钮由 _mouse_check 控制显隐）
                if info.locked:
                    info.btn.place_forget()
                    info.btn_visible = False
                    set_ex_style(info.hwnd_tk, WS_EX_TRANSPARENT, True)
                else:
                    info.btn.place_forget()
                    info.btn_visible = False
                    set_ex_style(info.hwnd_tk, WS_EX_TRANSPARENT, False)
            info._was_minimized = False
            # 定期维护 z-order
            if info.locked:
                try:
                    rect = clip_rect_to_screen(*get_rect(info.hwnd))
                    if rect:
                        x, y, w, h = rect
                        info.win.geometry(f"{w}x{h}+{x}+{y}")
                    place_above(info.hwnd_tk, info.hwnd)
                except Exception:
                    pass
            # 计时器到期 → 重新覆盖
            if not info.locked and info.unlock_time:
                if relock_sec and now - info.unlock_time >= relock_sec:
                    self._relock(info)

        # 覆盖层全部被清理（窗口关闭等）→ 重置状态，让 _manage_overlays 重新创建
        if need_protect and not self.overlays:
            self._last_protect = False

    def _manage_overlays(self):
        targets = find_targets()
        target_hwnds = set(h for h, _ in targets)

        # 移除不再需要的覆盖
        for hwnd in list(self.overlays):
            if hwnd not in target_hwnds or not user32.IsWindow(hwnd):
                self._remove_overlay(hwnd)

        # 为新目标创建覆盖
        for hwnd, app_id in targets:
            if hwnd not in self.overlays:
                info = TARGETS.get(app_id)
                if info and self.cfg.get(info["cfg_key"], True):
                    self._create_overlay(hwnd, app_id)

    # ────────────────────────────────────────────────
    # 覆盖窗口操作
    # ────────────────────────────────────────────────

    def _create_overlay(self, hwnd, app_id):
        opacity = self.cfg.get("opacity", 0.65)

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-alpha", opacity)
        win.configure(bg=self.cfg.get("overlay_color", "#505050"))

        # 位置跟随目标（裁剪到可见屏幕区域）
        rect = clip_rect_to_screen(*get_rect(hwnd))
        if not rect:
            win.destroy()
            return
        x, y, w, h = rect
        win.geometry(f"{w}x{h}+{x}+{y}")

        # 解锁按钮（初始隐藏）
        btn = tk.Button(
            win,
            text="查看聊天内容",
            font=("Microsoft YaHei UI", 11, "bold"),
            fg="white",
            bg="#4a90d9",
            activebackground="#357abd",
            activeforeground="white",
            relief=tk.FLAT,
            padx=24,
            pady=10,
            cursor="hand2",
            command=lambda: self._on_verify(hwnd),
        )

        # 确保窗口已渲染再设置样式
        win.update_idletasks()
        hwnd_tk = get_hwnd_for_toplevel(win)

        # 设置：分层 + 点击穿透 + 不在任务栏显示
        set_ex_style(hwnd_tk, WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW, True)
        place_above(hwnd_tk, hwnd)

        info = OverlayInfo(hwnd, app_id, win, btn, hwnd_tk)
        self.overlays[hwnd] = info

    def _remove_overlay(self, hwnd):
        info = self.overlays.pop(hwnd, None)
        if info:
            try:
                info.win.destroy()
            except Exception:
                pass

    def _remove_all(self):
        for hwnd in list(self.overlays):
            self._remove_overlay(hwnd)

    def _sync_position(self, info):
        try:
            rect = clip_rect_to_screen(*get_rect(info.hwnd))
            if rect:
                x, y, w, h = rect
                info.win.geometry(f"{w}x{h}+{x}+{y}")
                info.win.deiconify()
                place_above(info.hwnd_tk, info.hwnd)
                # 根据锁定状态设置按钮
                if info.locked:
                    info.btn.place_forget()
                    info.btn_visible = False
                    set_ex_style(info.hwnd_tk, WS_EX_TRANSPARENT, True)
                    info._hidden = False
                else:
                    # 解锁状态：显示按钮，允许点击
                    info.btn.place(relx=0.5, rely=0.5, anchor="center")
                    info.btn_visible = True
                    set_ex_style(info.hwnd_tk, WS_EX_TRANSPARENT, False)
        except Exception:
            pass

    def _relock(self, info):
        info.locked = True
        info.unlock_time = None
        info.btn.place_forget()
        info.btn_visible = False
        info.win.deiconify()
        set_ex_style(info.hwnd_tk, WS_EX_TRANSPARENT, True)
        place_above(info.hwnd_tk, info.hwnd)

    # ────────────────────────────────────────────────
    # 鼠标浮入检测
    # ────────────────────────────────────────────────

    def _mouse_check(self):
        if not self._running:
            return
        try:
            mx, my = get_cursor()
            for info in list(self.overlays.values()):
                # 用覆盖窗口的实际位置判断鼠标
                try:
                    ox = info.win.winfo_x()
                    oy = info.win.winfo_y()
                    ow = info.win.winfo_width()
                    oh = info.win.winfo_height()
                except Exception:
                    continue
                inside = (ox <= mx <= ox + ow and oy <= my <= oy + oh)

                if inside and not info.btn_visible:
                    # 显示按钮，取消点击穿透
                    info.btn.place(relx=0.5, rely=0.5, anchor="center")
                    info.btn_visible = True
                    set_ex_style(info.hwnd_tk, WS_EX_TRANSPARENT, False)
                elif not inside and info.btn_visible:
                    # 隐藏按钮，恢复点击穿透
                    info.btn.place_forget()
                    info.btn_visible = False
                    set_ex_style(info.hwnd_tk, WS_EX_TRANSPARENT, True)
        except Exception:
            pass
        self.root.after(100, self._mouse_check)

    # ────────────────────────────────────────────────
    # 验证码解锁
    # ────────────────────────────────────────────────

    def _on_verify(self, hwnd):
        info = self.overlays.get(hwnd)
        if not info or self._verify_open:
            return
        # 已解锁状态下点击按钮 → 重新锁定
        if not info.locked:
            self._relock(info)
            info._hidden = False
            return
        # 无需验证码模式：直接解锁
        if not self.cfg.get("unlock_code_required", True):
            info.locked = False
            info.unlock_time = time.time()
            info.btn.place_forget()
            info.btn_visible = False
            info.win.withdraw()
            info._hidden = True
            return

        self._verify_open = True

        dlg = tk.Toplevel(self.root)
        dlg.overrideredirect(True)
        dlg.configure(bg="white")

        dlg.update_idletasks()
        sx = (dlg.winfo_screenwidth() - 320) // 2
        sy = (dlg.winfo_screenheight() - 170) // 2
        dlg.geometry(f"320x170+{sx}+{sy}")

        # 和覆盖层完全一样的窗口样式
        dlg_hwnd = get_hwnd_for_toplevel(dlg)
        set_ex_style(dlg_hwnd, WS_EX_LAYERED | WS_EX_TOOLWINDOW, True)
        set_topmost(dlg_hwnd)
        # 强制写入 WS_EX_TOPMOST（set_topmost 对普通窗口可能不生效）
        set_ex_style(dlg_hwnd, WS_EX_TOPMOST, True)

        # 内容
        frame = tk.Frame(dlg, bg="white", padx=25, pady=18)
        frame.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            frame, text="请输入验证码以查看聊天内容",
            font=("Microsoft YaHei UI", 11), bg="white",
        ).pack(pady=(0, 12))

        entry = tk.Entry(
            frame, font=("Microsoft YaHei UI", 16),
            justify="center", show="●", width=12,
        )
        entry.pack(pady=(0, 4))
        entry.focus_set()

        err_lbl = tk.Label(
            frame, text="", fg="#e74c3c",
            font=("Microsoft YaHei UI", 9), bg="white",
        )
        err_lbl.pack(pady=(0, 6))

        btn_row = tk.Frame(frame, bg="white")
        btn_row.pack()

        def do_verify():
            code = entry.get().strip()
            if code == self.cfg.get("unlock_code", "0000"):
                info.locked = False
                info.unlock_time = time.time()
                info.btn.place_forget()
                info.btn_visible = False
                self._verify_open = False
                info.win.withdraw()
                info._hidden = True
                dlg.destroy()
            else:
                err_lbl.config(text="验证码错误，请重试")
                entry.delete(0, tk.END)
                entry.focus_set()

        def do_cancel():
            self._verify_open = False
            dlg.destroy()

        tk.Button(
            btn_row, text="确定", font=("Microsoft YaHei UI", 10),
            bg="#4a90d9", fg="white", relief=tk.FLAT,
            padx=22, pady=5, command=do_verify,
        ).pack(side=tk.RIGHT)

        tk.Button(
            btn_row, text="取消", font=("Microsoft YaHei UI", 10),
            bg="#e0e0e0", relief=tk.FLAT,
            padx=22, pady=5, command=do_cancel,
        ).pack(side=tk.RIGHT, padx=(0, 8))

        dlg.bind("<Return>", lambda e: do_verify())
        dlg.protocol("WM_DELETE_WINDOW", do_cancel)

        def _on_dlg_destroy(event):
            if self._verify_open:
                self._on_verify_close(info)
        dlg.bind("<Destroy>", _on_dlg_destroy)

        # 强制前台 + 焦点
        user32.SetForegroundWindow(dlg_hwnd)
        entry.focus_force()

        # 延迟再确认
        dlg.after(100, lambda: (
            set_topmost(dlg_hwnd),
            set_ex_style(dlg_hwnd, WS_EX_TOPMOST, True),
            user32.SetForegroundWindow(dlg_hwnd),
            entry.focus_force(),
        ))

    def _on_verify_close(self, info):
        """验证对话框关闭后恢复覆盖层"""
        try:
            if not info.locked:
                # 验证成功，覆盖层不再需要
                self._verify_open = False
                return
            # 验证失败/取消，恢复覆盖层显示
            self._sync_position(info)
            info.win.deiconify()
            place_above(info.hwnd_tk, info.hwnd)
            set_ex_style(info.hwnd_tk, WS_EX_TRANSPARENT, True)
            self._verify_open = False
        except Exception:
            self._verify_open = False

    # ────────────────────────────────────────────────
    # 设置界面
    # ────────────────────────────────────────────────

    def _show_config(self):
        if self._config_win and self._config_win.winfo_exists():
            self._config_win.lift()
            return
        win = tk.Toplevel(self.root)
        win.title(f"{APP_NAME}")
        relock_enabled_init = self.cfg.get("relock_enabled", True)
        code_required_init = self.cfg.get("unlock_code_required", True)
        # 先不设固定高度，等内容 pack 完再自动计算
        win.geometry("480x100")
        win.resizable(False, True)
        win.attributes("-topmost", True)
        win.configure(bg="#f3f3f3")
        self._config_win = win
        # 窗口被销毁时自动清理引用，防止再次打开失败
        def _on_destroy(event):
            if self._config_win is win:
                self._config_win = None
        win.bind("<Destroy>", _on_destroy)
        # 窗口位置稍后在 _update_height() 中居中设置

        # ── Win11 风格工具函数 ──
        FONT = "Segoe UI"
        BG = "#f3f3f3"
        CARD = "#ffffff"
        ACCENT = "#0078d4"
        TEXT = "#1a1a1a"
        SUB = "#616161"
        BORDER = "#e0e0e0"

        def card(parent):
            """Win11 风格卡片"""
            f = tk.Frame(parent, bg=CARD, highlightbackground=BORDER,
                        highlightthickness=1, padx=16, pady=12)
            f.pack(fill=tk.X, padx=16, pady=(0, 8))
            return f

        def section_title(parent, text):
            tk.Label(parent, text=text, font=(FONT, 10, "bold"),
                    bg=CARD, fg=TEXT).pack(anchor="w", pady=(0, 6))

        def row(parent):
            f = tk.Frame(parent, bg=CARD)
            f.pack(fill=tk.X, pady=2)
            return f

        # ── 标题 ──
        tk.Label(win, text=f"  {APP_NAME}", font=(FONT, 14, "bold"),
                bg=BG, fg=TEXT).pack(anchor="w", padx=20, pady=(16, 8))

        # ═══ 卡片1: 保护对象 ═══
        c1 = card(win)
        section_title(c1, "保护对象")
        wechat_var = tk.BooleanVar(value=self.cfg.get("protect_wechat", True))
        dingtalk_var = tk.BooleanVar(value=self.cfg.get("protect_dingtalk", True))
        feishu_var = tk.BooleanVar(value=self.cfg.get("protect_feishu", True))
        wecom_var = tk.BooleanVar(value=self.cfg.get("protect_wecom", True))
        # 第一行：微信、企业微信
        r1 = row(c1)
        tk.Checkbutton(r1, text="微信 (WeChat)", variable=wechat_var, font=(FONT, 10),
                       bg=CARD, fg=TEXT, selectcolor=CARD, activebackground=CARD).pack(side=tk.LEFT)
        tk.Checkbutton(r1, text="企业微信 (WeCom)", variable=wecom_var, font=(FONT, 10),
                       bg=CARD, fg=TEXT, selectcolor=CARD, activebackground=CARD).pack(side=tk.LEFT, padx=20)
        # 第二行：钉钉、飞书
        r2 = row(c1)
        tk.Checkbutton(r2, text="钉钉 (DingTalk)", variable=dingtalk_var, font=(FONT, 10),
                       bg=CARD, fg=TEXT, selectcolor=CARD, activebackground=CARD).pack(side=tk.LEFT)
        tk.Checkbutton(r2, text="飞书 (Feishu)", variable=feishu_var, font=(FONT, 10),
                       bg=CARD, fg=TEXT, selectcolor=CARD, activebackground=CARD).pack(side=tk.LEFT, padx=20)

        # ═══ 卡片2: 解锁验证码 ═══
        c2 = card(win)
        section_title(c2, "解锁验证码")
        code_required_var = tk.BooleanVar(value=self.cfg.get("unlock_code_required", True))
        code_var = tk.StringVar(value=self.cfg.get("unlock_code", "0000"))

        EXTRA_H_CODE = 40
        _code_expanded = code_required_init

        def _toggle_code():
            nonlocal _code_expanded
            if code_required_var.get():
                code_entry_frame.pack(fill=tk.X, pady=(6, 0))
                _code_expanded = True
            else:
                code_entry_frame.pack_forget()
                _code_expanded = False
            _update_height()

        tk.Checkbutton(c2, text="需要验证码", variable=code_required_var,
                       command=_toggle_code, font=(FONT, 10), bg=CARD, fg=TEXT,
                       selectcolor=CARD, activebackground=CARD).pack(anchor="w")

        code_entry_frame = tk.Frame(c2, bg=CARD)
        code_entry_frame.pack(fill=tk.X, pady=(6, 0))
        tk.Label(code_entry_frame, text="点击\"查看聊天内容\"后需输入此数字：", font=(FONT, 10), bg=CARD, fg=SUB).pack(side=tk.LEFT)
        tk.Entry(code_entry_frame, textvariable=code_var, font=(FONT, 11), width=10,
                relief=tk.FLAT, bg="#f5f5f5", highlightthickness=1,
                highlightbackground=BORDER).pack(side=tk.LEFT, padx=(8, 0))

        if not code_required_init:
            code_entry_frame.pack_forget()

        # ═══ 卡片3: 覆盖外观 ═══
        c3 = card(win)
        section_title(c3, "覆盖外观")
        color_var = tk.StringVar(value=self.cfg.get("overlay_color", "#505050"))
        # 颜色选择行
        r_color = row(c3)
        tk.Label(r_color, text="覆盖颜色：", font=(FONT, 10), bg=CARD, fg=SUB).pack(side=tk.LEFT)
        color_swatch = tk.Label(r_color, text="  ", bg=color_var.get(),
                               relief=tk.SUNKEN, width=3, height=1)
        color_swatch.pack(side=tk.LEFT, padx=(0, 8))
        def pick_color():
            result = colorchooser.askcolor(color=color_var.get(), title="选择覆盖颜色")
            if result and result[1]:
                color_var.set(result[1])
                try:
                    color_swatch.config(bg=result[1])
                except tk.TclError:
                    pass  # 设置页已关闭
        tk.Button(r_color, text="选择颜色", font=(FONT, 9), command=pick_color,
                  relief=tk.FLAT, bg="#f0f0f0", fg=TEXT).pack(side=tk.LEFT)
        # 透明度行
        op_var = tk.DoubleVar(value=self.cfg.get("opacity", 0.65))
        r3 = row(c3)
        op_label = tk.Label(r3, text=f"{op_var.get():.0%}", font=(FONT, 10),
                           bg=CARD, fg=SUB, width=5)
        op_label.pack(side=tk.RIGHT)
        def on_op(val):
            op_label.config(text=f"{float(val):.0%}")
        tk.Scale(r3, from_=0.3, to=1.0, resolution=0.05, orient=tk.HORIZONTAL,
                variable=op_var, command=on_op, bg=CARD, fg=ACCENT,
                highlightthickness=0, troughcolor="#e5e5e5", length=280,
                showvalue=False, sliderrelief=tk.FLAT).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # ═══ 卡片4: 自动重新锁定 ═══
        c4 = card(win)
        section_title(c4, "自动重新锁定")
        relock_on_var = tk.BooleanVar(value=self.cfg.get("relock_enabled", True))
        rl_var = tk.IntVar(value=self.cfg.get("relock_sec", 60))

        EXTRA_H_RELOCK = 40  # 自动重锁时间行额外高度
        _relock_expanded = relock_enabled_init  # 跟踪当前状态

        def _update_height():
            """动态计算并设置窗口高度，自适应内容"""
            win.update_idletasks()
            # 获取内容实际需要的高度
            content_h = win.winfo_reqheight()
            # 加一些底部边距
            h = content_h + 8
            # 不超过屏幕高度
            screen_h = win.winfo_screenheight()
            h = min(h, screen_h - 100)
            win.geometry(f"480x{h}")
            # 居中窗口
            sx = (win.winfo_screenwidth() - 480) // 2
            sy = (screen_h - h) // 2
            win.geometry(f"+{sx}+{sy}")

        def _toggle_relock():
            nonlocal _relock_expanded
            if relock_on_var.get():
                rl_time_frame.pack(fill=tk.X, pady=(6, 0))
                _relock_expanded = True
            else:
                rl_time_frame.pack_forget()
                _relock_expanded = False
            _update_height()

        tk.Checkbutton(c4, text="解锁后自动重新遮盖", variable=relock_on_var,
                       command=_toggle_relock, font=(FONT, 10), bg=CARD, fg=TEXT,
                       selectcolor=CARD, activebackground=CARD).pack(anchor="w")

        # 时间输入 - c4的子控件，pack_forget/pack在c4内部生效
        rl_time_frame = tk.Frame(c4, bg=CARD)
        rl_time_frame.pack(fill=tk.X, pady=(6, 0))
        tk.Label(rl_time_frame, text="解锁后", font=(FONT, 10), bg=CARD, fg=SUB).pack(side=tk.LEFT)
        tk.Spinbox(rl_time_frame, from_=10, to=600, textvariable=rl_var,
                  font=(FONT, 10), width=6, relief=tk.FLAT, bg="#f5f5f5",
                  highlightthickness=1, highlightbackground=BORDER).pack(side=tk.LEFT, padx=8)
        tk.Label(rl_time_frame, text="秒自动重新遮盖", font=(FONT, 10), bg=CARD, fg=SUB).pack(side=tk.LEFT)

        # 初始状态
        if not relock_on_var.get():
            rl_time_frame.pack_forget()
        # ═══ 卡片5: 其他 ═══
        c5 = card(win)
        section_title(c5, "其他")
        auto_var = tk.BooleanVar(value=self.cfg.get("auto_start", True))
        tk.Checkbutton(c5, text="开机自启动", variable=auto_var, font=(FONT, 10),
                       bg=CARD, fg=TEXT, selectcolor=CARD,
                       activebackground=CARD).pack(anchor="w")

        # ── 底部按钮 ──
        btn_row = tk.Frame(win, bg=BG)
        btn_row.pack(fill=tk.X, padx=16, pady=(8, 4))

        def do_save():
            self.cfg.set("protect_wechat", wechat_var.get())
            self.cfg.set("protect_dingtalk", dingtalk_var.get())
            self.cfg.set("protect_feishu", feishu_var.get())
            self.cfg.set("protect_wecom", wecom_var.get())
            self.cfg.set("unlock_code", code_var.get().strip() or "0000")
            self.cfg.set("unlock_code_required", code_required_var.get())
            self.cfg.set("opacity", round(op_var.get(), 2))
            self.cfg.set("overlay_color", color_var.get())
            self.cfg.set("relock_sec", rl_var.get())
            self.cfg.set("relock_enabled", relock_on_var.get())
            self.cfg.set("auto_start", auto_var.get())
            self._set_autostart(auto_var.get())
            for info in self.overlays.values():
                try:
                    info.win.attributes("-alpha", op_var.get())
                    info.win.configure(bg=color_var.get())
                except Exception:
                    pass
            for hwnd, info in list(self.overlays.items()):
                tgt = TARGETS.get(info.app_id)
                if tgt and not self.cfg.get(tgt["cfg_key"], True):
                    self._remove_overlay(hwnd)
            win.destroy()
            self._config_win = None

        def do_cancel():
            win.destroy()
            self._config_win = None

        tk.Button(btn_row, text="取消", font=(FONT, 10), bg="#e5e5e5", fg=TEXT,
                 relief=tk.FLAT, padx=20, pady=5, command=do_cancel).pack(side=tk.RIGHT)
        tk.Button(btn_row, text="保存", font=(FONT, 10, "bold"), bg=ACCENT,
                 fg="white", relief=tk.FLAT, padx=20, pady=5,
                 command=do_save).pack(side=tk.RIGHT, padx=(0, 8))

        # ═══ 打赏作者（最底部，点击时才加载图片）═══
        def _show_donate():
            """显示收款二维码 - 点击时才加载图片"""
            qr_win = tk.Toplevel(win)
            qr_win.title("打赏作者")
            qr_win.configure(bg="white")
            qr_win.attributes("-topmost", True)
            qr_win.resizable(False, False)

            # 兼容打包环境和开发环境
            if getattr(sys, 'frozen', False):
                # PyInstaller 打包后，资源在 sys._MEIPASS
                qr_path = os.path.join(sys._MEIPASS, "donate_qr.jpg")
            else:
                qr_path = str(SELF_PATH.parent / "assets" / "donate_qr.jpg")

            try:
                from PIL import Image, ImageTk
                img = Image.open(qr_path)
                # 缩放到合适大小
                target_h = 300
                ratio = target_h / img.height
                img = img.resize((int(img.width * ratio), target_h), Image.LANCZOS)
                photo = ImageTk.PhotoImage(img)

                qr_label = tk.Label(qr_win, image=photo, bg="white")
                qr_label.image = photo  # 保持引用
                qr_label.pack(padx=20, pady=(16, 8))

                tk.Label(
                    qr_win, text="扫码打赏",
                    font=(FONT, 10), bg="white", fg=SUB,
                ).pack(pady=(0, 12))
            except Exception as e:
                tk.Label(
                    qr_win, text=f"二维码加载失败\n{qr_path}",
                    font=(FONT, 10), bg="white", fg="#e74c3c",
                ).pack(padx=20, pady=20)

            # 居中显示
            qr_win.update_idletasks()
            qw = qr_win.winfo_width()
            qh = qr_win.winfo_height()
            sx = (win.winfo_screenwidth() - qw) // 2
            sy = (win.winfo_screenheight() - qh) // 2
            qr_win.geometry(f"+{sx}+{sy}")

        # 打赏入口：仅当放了 assets/donate_qr.jpg 才显示。
        # 公共仓库不收录个人收款码，因此默认不出现该入口。
        _qr_file = Path(getattr(sys, "_MEIPASS", SELF_PATH.parent)) / (
            "donate_qr.jpg" if getattr(sys, "frozen", False) else "assets/donate_qr.jpg"
        )
        if _qr_file.is_file():
            _donate_lbl = tk.Label(
                win,
                text="☕ 使用得好可以点此打赏作者",
                font=(FONT, 9), bg=BG, fg="#0078d4",
                cursor="hand2",
            )
            _donate_lbl.bind("<Button-1>", lambda e: _show_donate())
            _donate_lbl.pack(pady=(0, 12))

        # 所有内容 pack 完后，自动计算并设置窗口高度
        # 多次调用确保所有控件都渲染完毕
        win.after(50, _update_height)
        win.after(200, _update_height)

        win.protocol("WM_DELETE_WINDOW", do_cancel)
    # ────────────────────────────────────────────────
    # 开机自启（注册表）
    # ────────────────────────────────────────────────

    @staticmethod
    def _set_autostart(enable):
        try:
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Run",
                0, winreg.KEY_SET_VALUE,
            )
            if enable:
                pythonw = sys.executable.replace("python.exe", "pythonw.exe")
                if not os.path.exists(pythonw):
                    pythonw = sys.executable
                cmd = f'"{pythonw}" "{SELF_PATH}"'
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
            winreg.CloseKey(key)
        except Exception:
            pass

    # ────────────────────────────────────────────────
    # 退出
    # ────────────────────────────────────────────────

    def _quit(self):
        self._running = False
        self._remove_all()
        if self._tray:
            try:
                self._tray.stop()
            except Exception:
                pass
        try:
            self.root.destroy()
        except Exception:
            pass
        sys.exit(0)


# ═══════════════════════════════════════════════════════════════════
# 入口
# ═══════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    MainApp()
