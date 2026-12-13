import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ctypes
ctypes.windll.shcore.SetProcessDpiAwareness(2)

from screen_guard import (
    is_clone_mode, is_screen_sharing, is_meeting_running, should_protect,
    find_targets, get_title, get_class, get_rect,
    _get_meeting_hwnds, SHARING_KEYWORDS, MEETING_WINDOW_KEYWORDS,
)

print("=== 检测状态 ===")
print(f"复制模式: {is_clone_mode()}")
print(f"屏幕共享: {is_screen_sharing()}")
print(f"会议运行: {is_meeting_running()}")
print(f"需要保护: {should_protect()}")

print(f"\n=== 会议窗口 ===")
for hwnd in _get_meeting_hwnds():
    title = get_title(hwnd)
    cls = get_class(hwnd)
    print(f"  hwnd={hwnd} cls={cls}")
    print(f"    title=\"{title[:80]}\"")

print(f"\n=== 保护目标窗口 ===")
for hwnd, app_id in find_targets():
    title = get_title(hwnd)
    x, y, w, h = get_rect(hwnd)
    print(f"  [{app_id}] \"{title[:30]}\" @ ({x},{y}) {w}x{h}")

print(f"\n=== 所有可见窗口标题(含关键词) ===")
import ctypes.wintypes
user32 = ctypes.windll.user32
@ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
def cb(hwnd, _):
    if user32.IsWindowVisible(hwnd):
        title = get_title(hwnd)
        if title and any(kw in title.lower() for kw in ["共享", "sharing", "meet", "zoom", "teams", "腾讯", "会议"]):
            print(f"  \"{title[:80]}\"")
    return True
user32.EnumWindows(cb, 0)
