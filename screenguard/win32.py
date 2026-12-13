"""Win32 API 封装：窗口枚举、扩展样式、坐标与显示设备查询。

这里只放不依赖 tkinter 和业务逻辑的底层函数，方便单独测试与复用。
"""

import ctypes
import ctypes.wintypes

# ─── Win32 API ───
user32 = ctypes.windll.user32

GWL_EXSTYLE       = -20
WS_EX_LAYERED     = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW  = 0x00000080
WS_EX_TOPMOST     = 0x00000008
SM_CMONITORS      = 80
DISP_ATTACHED     = 0x00000001
DISP_MIRRORING    = 0x08000000  # 复制/镜像模式标志
SWP_FLAGS         = 0x0001 | 0x0002 | 0x0010  # NOSIZE | NOMOVE | NOACTIVATE


class DISPLAY_DEVICE(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("DeviceName", ctypes.c_wchar * 32),
        ("DeviceString", ctypes.c_wchar * 128),
        ("StateFlags", ctypes.c_ulong),
        ("DeviceID", ctypes.c_wchar * 128),
        ("DeviceKey", ctypes.c_wchar * 128),
    ]



# ═══════════════════════════════════════════════════════════════════
# Win32 工具函数
# ═══════════════════════════════════════════════════════════════════

def get_cursor():
    """全局鼠标坐标"""
    pt = ctypes.wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def get_rect(hwnd):
    """窗口 (x, y, w, h)"""
    r = ctypes.wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def get_title(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def get_class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def is_visible(hwnd):
    return bool(user32.IsWindowVisible(hwnd))


def is_minimized(hwnd):
    return bool(user32.IsIconic(hwnd))


_ENUM_RESULT = []
_ENUM_CB = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)(
    lambda hwnd, _: (_ENUM_RESULT.append(hwnd) if is_visible(hwnd) else None, True)[-1]
)

def enum_visible():
    """列出所有可见顶层窗口"""
    _ENUM_RESULT.clear()
    user32.EnumWindows(_ENUM_CB, 0)
    return list(_ENUM_RESULT)


def set_ex_style(hwnd, bits, enable):
    """修改窗口扩展样式"""
    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    if enable:
        style |= bits
    else:
        style &= ~bits
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)


def set_topmost(hwnd):
    """置顶"""
    user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, SWP_FLAGS)

def place_above(overlay_hwnd, target_hwnd):
    """将覆盖层放置在目标窗口正上方（在 z-order 中），不使用 HWND_TOPMOST
    SetWindowPos(hwnd, insert_after) 实际上是把 hwnd 放到 insert_after 的下方
    所以要放到 target 上方，需要找到 target 的上一个窗口，然后放到它后面"""
    GW_HWNDPREV = 3
    target_prev = user32.GetWindow(target_hwnd, GW_HWNDPREV)
    if target_prev:
        # 放到 target_prev 后面 → 就在 target 的正上方
        user32.SetWindowPos(overlay_hwnd, target_prev, 0, 0, 0, 0, SWP_FLAGS)
    else:
        # target 在最顶部，覆盖层也放到最顶部
        user32.SetWindowPos(overlay_hwnd, 0, 0, 0, 0, 0, SWP_FLAGS)  # HWND_TOP = 0


def get_visible_screen_rect():
    """获取所有可见屏幕的联合矩形 (x, y, w, h)"""
    SM_XVIRTUALSCREEN = 76
    SM_YVIRTUALSCREEN = 77
    SM_CXVIRTUALSCREEN = 78
    SM_CYVIRTUALSCREEN = 79
    x = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    y = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    w = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    h = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    return x, y, w, h


def clip_rect_to_screen(rx, ry, rw, rh):
    """将矩形裁剪到可见屏幕范围内"""
    sx, sy, sw, sh = get_visible_screen_rect()
    # 计算交集
    left = max(rx, sx)
    top = max(ry, sy)
    right = min(rx + rw, sx + sw)
    bottom = min(ry + rh, sy + sh)
    if right <= left or bottom <= top:
        return None  # 完全在屏幕外
    return left, top, right - left, bottom - top


def get_hwnd_for_toplevel(win):
    """获取 tkinter Toplevel 的真实 HWND"""
    hwnd = win.winfo_id()
    parent = user32.GetParent(hwnd)
    return parent if parent else hwnd


# ═══════════════════════════════════════════════════════════════════
# 检测函数
# ═══════════════════════════════════════════════════════════════════

def _has_visible_child_of_class(parent_hwnd, child_class):
    """检查父窗口是否有指定类名的可见子窗口"""
    child = user32.GetWindow(parent_hwnd, 5)  # GW_CHILD
    child_class_lower = child_class.lower()
    while child:
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(child, buf, 256)
        if buf.value.lower() == child_class_lower and is_visible(child):
            return True
        child = user32.GetWindow(child, 2)  # GW_HWNDNEXT
    return False
