"""设置窗口：各应用开关、解锁码、透明度、自启动等。"""

import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser

from ..constants import APP_NAME, SELF_PATH, VERSION
from ..detect import TARGETS


class SettingsMixin:
    def _show_config(self):
        if self._config_win and self._config_win.winfo_exists():
            self._config_win.lift()
            return
        win = tk.Toplevel(self.root)
        win.title(f"{APP_NAME} v{VERSION} - 设置")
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
