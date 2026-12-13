"""主应用：单实例、监控循环、开机自启与退出。"""

from .overlay import OverlayMixin
from .ui.settings import SettingsMixin
from .ui.tray import TrayMixin
from .ui.verify import VerifyMixin

import ctypes
import os
import sys
import time
import tkinter as tk
import winreg

from .config import Config
from .constants import APP_NAME, SELF_PATH, VERSION, _log
from .detect import is_clone_mode, is_screen_sharing, should_protect
from .overlay import OverlayMixin
from .ui.settings import SettingsMixin
from .ui.tray import TRAY_AVAILABLE, TrayMixin
from .ui.verify import VerifyMixin
from .win32 import (
    WS_EX_TRANSPARENT,
    clip_rect_to_screen,
    get_rect,
    is_minimized,
    place_above,
    set_ex_style,
    user32,
)


class MainApp(TrayMixin, SettingsMixin, VerifyMixin, OverlayMixin):

    def __init__(self):
        # 单实例检查
        if not self._single_instance():
            sys.exit(0)

        self.cfg = Config()
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title(f"{APP_NAME} v{VERSION}")
        _log(f"=== 启动 {APP_NAME} v{VERSION} ===")

        self.overlays = {}        # hwnd -> OverlayInfo
        self._running = True
        self._verify_open = False
        self._config_win = None
        self._last_protect = False  # 上一轮保护状态，用于检测变化
        self._protect_since = 0     # 保护条件首次满足的时间戳（防抖）

        # 系统托盘
        self._tray = None
        if TRAY_AVAILABLE:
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


    @staticmethod
    def _single_instance():
        # Windows 命名互斥锁，比 lock 文件可靠
        _MUTEX_NAME = "Global\\ScreenGuard_SingleInstance_v2"
        handle = ctypes.windll.kernel32.CreateMutexW(None, True, _MUTEX_NAME)
        if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            return False
        return True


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


if __name__ == "__main__":
    MainApp()
