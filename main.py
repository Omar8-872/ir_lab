"""IR Lab entry point. Run: python main.py   (PyInstaller builds IRLab.exe from this file)"""
from app import App

if __name__ == "__main__":
    try:
        import ctypes; ctypes.windll.shcore.SetProcessDpiAwareness(1)   # crisp text on Windows high-DPI screens
    except Exception: pass
    App().mainloop()
