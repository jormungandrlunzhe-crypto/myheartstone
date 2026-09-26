"""Windowed entry point for the separate dungeon adventure."""
from pathlib import Path
import traceback

if __name__ == '__main__':
    try:
        from dungeon.ui import main
        main()
    except Exception as exc:
        root = Path(__file__).resolve().parent
        (root / 'dungeon-error.log').write_text(traceback.format_exc(), encoding='utf-8')
        import tkinter as tk
        from tkinter import messagebox
        app = tk.Tk()
        app.withdraw()
        messagebox.showerror('地下城冒险启动失败', f'{exc}\n详细记录：{root / "dungeon-error.log"}')
        app.destroy()
