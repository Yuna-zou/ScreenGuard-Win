r"""全局常量、运行时路径与调试日志。

CFG_DIR 指向 %LOCALAPPDATA%\ScreenGuard\，是本程序唯一的运行时数据目录
（配置与日志都在这里，不在仓库内）。
"""

import os
from pathlib import Path

APP_NAME = "ScreenGuard"
# 版本历史
#   1.0        原始单文件版本
#   1.1.0-dev  拆分出 screenguard 包（常量 / 配置 / Win32 / 检测），行为不变
#   1.2.0-dev  再把 MainApp 拆成 mixin（托盘 / 设置 / 解锁 / 覆盖层），行为不变
#   1.2.0      首个对外发布版：模块化完成，功能与 1.0 一致
VERSION = "1.2.0"
CFG_DIR = Path(os.environ.get("LOCALAPPDATA", os.path.expanduser(r"~\AppData\Local"))) / APP_NAME
CFG_FILE = CFG_DIR / "config.json"
LOG_FILE = CFG_DIR / "debug.log"

_PKG_DIR = Path(__file__).resolve().parent      # .../screenguard
ROOT_DIR = _PKG_DIR.parent                      # 项目根目录
SELF_PATH = ROOT_DIR / "screen_guard.py"        # 主程序入口（保持原语义）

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
