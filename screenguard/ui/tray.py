"""系统托盘：图标、菜单、总开关与退出。"""

import threading
import time

from ..constants import APP_NAME, VERSION

try:
    from PIL import Image, ImageDraw
    import pystray

    TRAY_AVAILABLE = True
except ImportError:  # 缺少 pillow / pystray 时托盘不可用，其余功能不受影响
    Image = ImageDraw = pystray = None
    TRAY_AVAILABLE = False


class TrayMixin:
    def _setup_tray(self):
        def make_icon():
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            # 盾牌形状
            d.polygon(
                [(32, 4), (60, 18), (56, 44), (32, 60), (8, 44), (4, 18)],
                fill=(70, 130, 200, 230),
                outline=(40, 90, 160, 255),
            )
            # 锁孔
            d.ellipse([27, 26, 37, 36], fill=(255, 255, 255, 220))
            d.rectangle([30, 34, 34, 44], fill=(255, 255, 255, 220))
            return img

        def on_toggle(icon, item):
            cur = self.cfg.get("enabled", True)
            self.cfg.set("enabled", not cur)
            if cur:
                self._remove_all()

        def on_config(icon, item):
            self.root.after(0, self._show_config)
        def on_quit(icon, item):
            self.root.after(0, self._quit)
        self._tray = pystray.Icon(
            APP_NAME,
            make_icon(),
            f"{APP_NAME} - v{VERSION}",
            menu=pystray.Menu(
                pystray.MenuItem(
                    "启用保护", on_toggle,
                    checked=lambda item: self.cfg.get("enabled", True),
                ),
                pystray.MenuItem("设置", on_config),
                pystray.MenuItem("退出", on_quit),
            ),
        )
        def _tray_run():
            while self._running:
                try:
                    self._tray.run_detached()
                    # run_detached 返回后等待，避免忙重启
                    while self._running:
                        time.sleep(1)
                except Exception:
                    time.sleep(2)
        threading.Thread(target=_tray_run, daemon=True).start()
