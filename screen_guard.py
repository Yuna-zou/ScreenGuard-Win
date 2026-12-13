"""ScreenGuard 投屏/会议屏幕保护工具 —— 入口与兼容层。

在投屏或开会时自动遮盖微信、钉钉、飞书、企业微信的聊天窗口，
避免私聊内容被投到大屏上。

程序主体已经拆到 screenguard 包：

    screenguard/detect.py   检测逻辑（新增受支持的应用改这里）
    screenguard/win32.py    Win32 API 封装
    screenguard/overlay.py  覆盖层
    screenguard/ui/         托盘、设置窗口、解锁验证
    screenguard/app.py      MainApp 主循环

本文件只做两件事：启动程序，以及把底层名字继续导出给 tools/ 下的诊断脚本。
直接运行本文件等同于启动程序：python screen_guard.py
"""

from screenguard.app import MainApp
from screenguard.config import Config
from screenguard.constants import (
    APP_NAME,
    CFG_DIR,
    CFG_FILE,
    DEFAULTS,
    LOG_FILE,
    SELF_PATH,
    VERSION,
    _log,
)
from screenguard.detect import (
    MEETING_APPS,
    MEETING_EXES,
    MEETING_WINDOW_KEYWORDS,
    SHARING_KEYWORDS,
    TARGETS,
    _get_meeting_hwnds,
    find_targets,
    is_clone_mode,
    is_meeting_running,
    is_screen_sharing,
    should_protect,
)
from screenguard.overlay import OverlayInfo
from screenguard.ui.tray import TRAY_AVAILABLE as _TRAY_OK  # 兼容旧名字
from screenguard.win32 import (
    DISP_ATTACHED,
    DISP_MIRRORING,
    DISPLAY_DEVICE,
    GWL_EXSTYLE,
    SM_CMONITORS,
    SWP_FLAGS,
    WS_EX_LAYERED,
    WS_EX_TOPMOST,
    WS_EX_TOOLWINDOW,
    WS_EX_TRANSPARENT,
    _has_visible_child_of_class,
    clip_rect_to_screen,
    enum_visible,
    get_class,
    get_cursor,
    get_hwnd_for_toplevel,
    get_rect,
    get_title,
    get_visible_screen_rect,
    is_minimized,
    is_visible,
    place_above,
    set_ex_style,
    set_topmost,
    user32,
)

if __name__ == "__main__":
    MainApp()
