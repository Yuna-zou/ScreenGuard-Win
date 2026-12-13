import ctypes
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from screen_guard import is_clone_mode, is_screen_sharing, is_meeting_running, should_protect
print(f"clone={is_clone_mode()} sharing={is_screen_sharing()} meeting={is_meeting_running()} protect={should_protect()}")
