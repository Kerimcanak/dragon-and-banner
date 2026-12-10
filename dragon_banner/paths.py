import os
import sys


def resource_path(relative_path: str) -> str:
    """Resolve resource path for both source runs and PyInstaller bundles."""
    if hasattr(sys, "_MEIPASS"):
        base_path = sys._MEIPASS
    else:
        base_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, relative_path)


def get_save_dir() -> str:
    """Return a persistent, user-writable directory for save files."""
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        save_dir = os.path.join(base, "DragonAndBanner", "saves")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
        save_dir = os.path.join(base, "DragonAndBanner", "saves")
    os.makedirs(save_dir, exist_ok=True)
    return save_dir

