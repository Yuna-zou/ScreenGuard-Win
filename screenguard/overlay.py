"""覆盖层：为每个目标聊天窗口生成同尺寸的置顶遮挡。

OverlayInfo 保存单个覆盖窗口的状态；OverlayMixin 负责创建、跟随位置、
解锁与移除。覆盖层只是空白窗口，不读取任何聊天内容。
"""

import tkinter as tk

from .detect import TARGETS, find_targets
from .win32 import (
    WS_EX_LAYERED,
    WS_EX_TOOLWINDOW,
    WS_EX_TRANSPARENT,
    clip_rect_to_screen,
    get_cursor,
    get_hwnd_for_toplevel,
    get_rect,
    place_above,
    set_ex_style,
    user32,
)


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



class OverlayMixin:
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
