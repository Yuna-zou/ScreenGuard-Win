"""ScreenGuard 包。

模块划分：
    constants.py   常量、运行时路径、调试日志
    config.py      config.json 读写
    win32.py       Win32 API 封装
    detect.py      检测逻辑（新增受支持的应用改这里）
    overlay.py     覆盖层
    ui/            托盘、设置窗口、解锁验证
    app.py         MainApp 主循环与入口
"""

import ctypes

# DPI 感知必须在 tkinter 被导入之前设置，否则高分屏下界面会发虚。
# 放在包初始化里，保证只要 import screenguard 的任何子模块就先生效。
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

from .constants import APP_NAME, VERSION  # noqa: E402

__all__ = ["APP_NAME", "VERSION"]
