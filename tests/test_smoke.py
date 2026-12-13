"""冒烟测试：不启动界面、不写用户真实配置，几秒内验证核心逻辑是否完好。

用途：每次改动后先跑这个，确认底层没坏，再去做人工界面验证。

运行方式：
    python tests/test_smoke.py

退出码 0 表示全部通过，1 表示有失败项。
"""

import sys
import tempfile
from pathlib import Path
from unittest import mock

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from screenguard import config as cfgmod  # noqa: E402
from screenguard import constants as C  # noqa: E402
from screenguard import detect as D  # noqa: E402
from screenguard import win32 as W  # noqa: E402

FAILED = []


class Skip(Exception):
    """测试前置条件不满足时抛出，不算失败。"""


def run(name, fn):
    try:
        fn()
    except Skip as e:
        print(f"  skip  {name}（{e}）")
    except AssertionError as e:
        FAILED.append(name)
        print(f"  FAIL  {name}")
        print(f"        {e}")
    except Exception as e:  # noqa: BLE001
        FAILED.append(name)
        print(f"  ERROR {name}")
        print(f"        {type(e).__name__}: {e}")
    else:
        print(f"  ok    {name}")


def isolated_config():
    """让 Config 读写临时目录，绝不碰 %LOCALAPPDATA% 里的真实配置。"""
    tmp = Path(tempfile.mkdtemp(prefix="sg_test_"))
    return mock.patch.multiple(cfgmod, CFG_DIR=tmp, CFG_FILE=tmp / "config.json")


# ─────────────────────────────────────────────
# 常量层
# ─────────────────────────────────────────────

def test_constants():
    assert C.APP_NAME == "ScreenGuard", f"APP_NAME 异常: {C.APP_NAME}"
    assert isinstance(C.VERSION, str) and C.VERSION, "VERSION 必须是非空字符串"
    assert C.SELF_PATH.name == "screen_guard.py", \
        f"SELF_PATH 应指向入口脚本，实际是 {C.SELF_PATH}"
    assert C.SELF_PATH.is_file(), f"SELF_PATH 不存在: {C.SELF_PATH}"


def test_config_dir_is_under_localappdata():
    # 拆分后 CFG_DIR 必须仍然落在 %LOCALAPPDATA%\ScreenGuard，否则老用户配置会丢
    assert C.CFG_DIR.name == "ScreenGuard", f"CFG_DIR 目录名异常: {C.CFG_DIR}"
    assert "AppData" in str(C.CFG_DIR) or "appdata" in str(C.CFG_DIR).lower(), \
        f"CFG_DIR 不在 LOCALAPPDATA 下: {C.CFG_DIR}"


def test_defaults_complete():
    required = {
        "protect_wechat", "protect_dingtalk", "protect_feishu", "protect_wecom",
        "unlock_code", "unlock_code_required", "relock_sec", "relock_enabled",
        "opacity", "overlay_color", "auto_start", "enabled",
    }
    missing = required - set(C.DEFAULTS)
    assert not missing, f"DEFAULTS 缺少字段: {missing}"


def test_no_personal_code_in_defaults():
    # 开源版不允许把作者本人的解锁码写死在默认值里
    assert C.DEFAULTS["unlock_code"] != "11", "默认解锁码疑似作者个人码"


# ─────────────────────────────────────────────
# 配置层
# ─────────────────────────────────────────────

def test_config_roundtrip():
    with isolated_config():
        cfg = cfgmod.Config()
        assert cfg.get("protect_wechat") is True, "默认值读取失败"
        cfg.set("relock_sec", 30)
        cfg2 = cfgmod.Config()
        assert cfg2.get("relock_sec") == 30, "写入后未能重新读回"


def test_config_tolerates_broken_file():
    with isolated_config():
        cfgmod.CFG_DIR.mkdir(parents=True, exist_ok=True)
        cfgmod.CFG_FILE.write_text("{ 这不是合法 json", encoding="utf-8")
        cfg = cfgmod.Config()  # 不应抛异常
        assert cfg.get("relock_sec") == C.DEFAULTS["relock_sec"], "坏配置应回落到默认值"


# ─────────────────────────────────────────────
# Win32 层
# ─────────────────────────────────────────────

def test_screen_rect():
    x, y, w, h = W.get_visible_screen_rect()
    assert all(isinstance(v, int) for v in (x, y, w, h)), "返回值必须是 4 个整数"
    assert w > 0 and h > 0, f"屏幕尺寸异常: {w}x{h}"


def test_clip_rect():
    x, y, w, h = W.get_visible_screen_rect()
    # 完全在屏幕内的矩形应原样返回
    inside = W.clip_rect_to_screen(x + 10, y + 10, 100, 100)
    assert inside is not None, "屏幕内的矩形不应被裁掉"
    assert inside[2] > 0 and inside[3] > 0, "裁剪后尺寸应大于 0"
    # 完全在屏幕外的矩形应返回 None
    outside = W.clip_rect_to_screen(x - 5000, y - 5000, 100, 100)
    assert outside is None, "屏幕外的矩形应返回 None"


def test_enum_visible():
    hwnds = W.enum_visible()
    assert isinstance(hwnds, list), "enum_visible 应返回 list"
    assert len(hwnds) > 0, "至少要枚举到一个可见窗口"


# ─────────────────────────────────────────────
# 检测层
# ─────────────────────────────────────────────

def test_targets_schema():
    assert D.TARGETS, "TARGETS 不能为空"
    for app_id, info in D.TARGETS.items():
        for key in ("name", "classes", "titles", "cfg_key"):
            assert key in info, f"{app_id} 缺少字段 {key}"
        assert info["classes"] or info["titles"], f"{app_id} 的匹配条件为空"
        assert info["cfg_key"] in C.DEFAULTS, \
            f"{app_id} 的 cfg_key={info['cfg_key']} 在 DEFAULTS 里不存在"


def test_meeting_exes():
    assert D.MEETING_EXES, "MEETING_EXES 不能为空"
    for exe in D.MEETING_EXES:
        assert exe.endswith(".exe"), f"进程名格式异常: {exe}"
        assert exe == exe.lower(), f"进程名应统一小写: {exe}"


def test_find_targets_shape():
    found = D.find_targets()
    assert isinstance(found, list), "find_targets 应返回 list"
    for item in found:
        assert isinstance(item, tuple) and len(item) == 2, f"元素格式异常: {item}"
        hwnd, app_id = item
        assert isinstance(hwnd, int) and hwnd > 0, f"hwnd 异常: {hwnd}"
        assert app_id in D.TARGETS, f"未知 app_id: {app_id}"


def test_detectors_return_bool():
    assert isinstance(D.is_clone_mode(), bool), "is_clone_mode 应返回 bool"
    assert isinstance(D.is_meeting_running(), bool), "is_meeting_running 应返回 bool"
    assert isinstance(D.is_screen_sharing(), bool), "is_screen_sharing 应返回 bool"


def test_should_protect_truth_table():
    with isolated_config():
        # 传入显式参数，避免测试依赖当前真实环境
        assert D.should_protect(clone=False, sharing=False) is False
        assert D.should_protect(clone=True, sharing=False) is True
        assert D.should_protect(clone=False, sharing=True) is True
        assert D.should_protect(clone=True, sharing=True) is True


# ─────────────────────────────────────────────
# 入口层（需要 tkinter，缺失时跳过）
# ─────────────────────────────────────────────

def test_entry_module_reexports():
    try:
        import screen_guard as sg
    except ImportError as e:
        raise Skip(f"缺少 tkinter — {e}") from e
    assert sg.MainApp is not None, "MainApp 未定义"
    assert sg.OverlayInfo is not None, "OverlayInfo 未定义"
    # 拆分后入口文件必须把底层名字原样导出，否则 tools/ 里的脚本会失效
    assert sg.find_targets is D.find_targets, "find_targets 未正确重导出"
    assert sg.get_rect is W.get_rect, "get_rect 未正确重导出"
    assert sg.Config is cfgmod.Config, "Config 未正确重导出"
    assert sg.VERSION == C.VERSION, "VERSION 未正确重导出"


def main():
    print(f"ScreenGuard 冒烟测试  (VERSION={C.VERSION})")
    print(f"解释器: {sys.version.split()[0]}  |  项目: {ROOT}")
    print()

    groups = [
        ("常量层", [
            ("常量与 SELF_PATH", test_constants),
            ("CFG_DIR 位置", test_config_dir_is_under_localappdata),
            ("DEFAULTS 完整性", test_defaults_complete),
            ("默认值不含个人解锁码", test_no_personal_code_in_defaults),
        ]),
        ("配置层", [
            ("读写往返", test_config_roundtrip),
            ("坏配置容错", test_config_tolerates_broken_file),
        ]),
        ("Win32 层", [
            ("虚拟屏幕矩形", test_screen_rect),
            ("矩形裁剪", test_clip_rect),
            ("窗口枚举", test_enum_visible),
        ]),
        ("检测层", [
            ("TARGETS 结构", test_targets_schema),
            ("会议进程表", test_meeting_exes),
            ("目标窗口返回格式", test_find_targets_shape),
            ("检测函数返回 bool", test_detectors_return_bool),
            ("should_protect 真值表", test_should_protect_truth_table),
        ]),
        ("入口层", [
            ("入口文件重导出", test_entry_module_reexports),
        ]),
    ]

    for title, cases in groups:
        print(f"[{title}]")
        for name, fn in cases:
            run(name, fn)
        print()

    total = sum(len(c) for _, c in groups)
    if FAILED:
        print(f"结果: {len(FAILED)}/{total} 项失败")
        for f in FAILED:
            print(f"  - {f}")
        return 1
    print(f"结果: 全部 {total} 项通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
