import sys, traceback, os
from pathlib import Path

# 项目根目录 = 本文件所在目录的上一级
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(str(ROOT))
sys.stdout = open(str(ROOT / 'crash.log'), 'w', encoding='utf-8')
sys.stderr = sys.stdout
try:
    import screen_guard
    screen_guard.MainApp()
except SystemExit:
    pass
except Exception:
    traceback.print_exc()
    print('\nCRASHED')
