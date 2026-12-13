"""ScreenGuard 启动入口：带崩溃日志的最小外壳。

用途：万一主程序在初始化阶段抛异常（GUI 模式下看不到 traceback），
这里会把异常写进日志，方便排查。
"""

import logging
import os
import sys
import traceback
from pathlib import Path

APP_NAME = "ScreenGuard"

LOG_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / APP_NAME
LOG_DIR.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    filename=str(LOG_DIR / "run.log"),
    level=logging.DEBUG,
    format="%(asctime)s %(message)s",
)

try:
    import screen_guard

    screen_guard.MainApp()
except SystemExit as e:
    logging.info(f"SystemExit: {e}")
except Exception:
    logging.exception("CRASH")
