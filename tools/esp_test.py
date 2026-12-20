# -*- coding: utf-8 -*-
"""临时 ESP 实机截图测试：启动管理器 ESP 覆盖层 6 秒，结束后恢复 config.json。"""
import json
import os
import sys
import tkinter as tk

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import manager

RT = r"D:\BaiduNetdiskDownload\Phantom Blade Zero\Phantom Blade Zero\platform\steam\ue4ss\Mods\PBZTrainer\runtime"
cfg_path = os.path.join(RT, "config.json")
saved = None
try:
    saved = open(cfg_path, "rb").read()
except OSError:
    pass

root = tk.Tk()
root.withdraw()
app = manager.App(root, RT)
app.show_page("esp")
app._esp_start()


def stop():
    app._esp_stop()
    if saved is not None:
        try:
            obj = json.loads(saved.decode("utf-8"))
            obj["revision"] = int(obj.get("revision", 0)) + 1
            tmp = cfg_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, cfg_path)
        except (ValueError, OSError):
            pass
    root.destroy()


root.after(6000, stop)
root.mainloop()
