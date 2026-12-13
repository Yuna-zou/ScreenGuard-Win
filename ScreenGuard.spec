# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包配置
# 用法：pyinstaller ScreenGuard.spec
# 产出：dist/ScreenGuard.exe（单文件、无控制台）

import os

# 收款码是可选的：放了 assets/donate_qr.jpg 才会打进包里，
# 公共仓库默认不包含该图片，因此默认不打包。
_donate = os.path.join(SPECPATH, 'assets', 'donate_qr.jpg')
datas = [(_donate, '.')] if os.path.exists(_donate) else []

a = Analysis(
    ['screen_guard.py'],
    pathex=[SPECPATH],
    binaries=[],
    datas=datas,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='ScreenGuard',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
