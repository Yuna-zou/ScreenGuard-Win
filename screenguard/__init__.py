"""ScreenGuard 包结构。

当前处于拆分的第一个阶段：底层（常量 / 配置 / Win32 / 检测）已经独立成模块，
界面与主循环仍保留在根目录的 screen_guard.py 里。
"""

from .constants import APP_NAME, VERSION

__all__ = ["APP_NAME", "VERSION"]
