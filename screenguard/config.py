r"""config.json 的读写。

配置落在 %LOCALAPPDATA%\ScreenGuard\config.json，不进代码仓库。
"""

import json

from .constants import CFG_DIR, CFG_FILE, DEFAULTS

class Config:
    """读写 config.json"""

    def __init__(self):
        CFG_DIR.mkdir(parents=True, exist_ok=True)
        self._d = dict(DEFAULTS)
        if CFG_FILE.exists():
            try:
                with open(CFG_FILE, encoding="utf-8") as f:
                    self._d.update(json.load(f))
            except Exception:
                pass
        self.save()

    def save(self):
        with open(CFG_FILE, "w", encoding="utf-8") as f:
            json.dump(self._d, f, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self._d.get(key, default if default is not None else DEFAULTS.get(key))

    def set(self, key, val):
        self._d[key] = val
        self.save()
