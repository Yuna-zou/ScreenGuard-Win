"""解锁验证码窗口：点击「展示聊天内容」后弹出的解锁流程。"""

import time
import tkinter as tk

from ..win32 import (
    WS_EX_LAYERED,
    WS_EX_TOPMOST,
    WS_EX_TOOLWINDOW,
    WS_EX_TRANSPARENT,
    get_hwnd_for_toplevel,
    place_above,
    set_ex_style,
    set_topmost,
    user32,
)


class VerifyMixin:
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
