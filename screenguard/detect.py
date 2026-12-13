"""检测逻辑：识别受保护的应用窗口，判断何时需要遮盖。

这是最常被修改的模块。新增一个受支持的应用，通常只需要改这里的 TARGETS，
必要时再为它补一个 find_targets() 分支。
"""

import ctypes
import subprocess

from .config import Config
from .win32 import (
    DISPLAY_DEVICE,
    DISP_ATTACHED,
    _has_visible_child_of_class,
    enum_visible,
    get_class,
    get_title,
    is_visible,
    user32,
)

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
