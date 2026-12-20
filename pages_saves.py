# -*- coding: utf-8 -*-
"""存档备份 / 还原页面：只做文件操作，不调用游戏 API。"""
import os
import shutil
import subprocess
import time
import tkinter as tk
from tkinter import messagebox, ttk

BG = "#eef1f6"
CARD = "#ffffff"
BORDER = "#dfe5ee"
TEXT = "#1f2733"
MUTED = "#7a8595"
ACCENT = "#2f7df6"
FONT = "Microsoft YaHei UI"


class SavesMixin:
    def _saves_paths(self):
        rt = getattr(self, "runtime", "") or ""
        game_root = os.path.abspath(os.path.join(rt, "..", "..", "..", "..", "..", ".."))
        save_root = os.path.join(game_root, "ProjectPBZ", "Saved", "SaveGames")
        app_dir = getattr(self, "app_dir", None)
        if not app_dir:
            app_dir = os.path.dirname(os.path.abspath(getattr(self, "data_dir", game_root)))
        base = os.path.join(app_dir, "backups", "saves")
        return save_root, base

    @staticmethod
    def _saves_tree_stats(root):
        count = 0
        size = 0
        if not os.path.isdir(root):
            return count, size
        for dirpath, _dirnames, filenames in os.walk(root):
            for name in filenames:
                try:
                    size += os.path.getsize(os.path.join(dirpath, name))
                    count += 1
                except OSError:
                    pass
        return count, size

    @staticmethod
    def _saves_format_size(size):
        if size >= 1024 * 1024:
            return "%.2f MB" % (size / 1048576.0)
        if size >= 1024:
            return "%.1f KB" % (size / 1024.0)
        return "%d B" % size

    @staticmethod
    def _saves_game_running():
        try:
            r = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq PBZ.exe", "/NH"],
                capture_output=True, text=True, errors="ignore", timeout=5)
            return "PBZ.exe" in (r.stdout or "")
        except Exception:
            return True

    def _page_saves(self):
        self.save_status_var = tk.StringVar(value="")
        self.save_info_var = tk.StringVar(value="读取中...")
        self.save_detail_var = tk.StringVar(value="选择一份备份")
        self.save_backups = []

        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="存档备份 / 还原", bg=BG, fg=TEXT, font=(FONT, 13, "bold")).pack(side="left")
        tk.Button(top, text="立即备份", command=self._saves_backup_now_clicked,
                  bg=ACCENT, fg="white", relief="flat", padx=10, pady=3).pack(side="right")
        tk.Button(top, text="打开存档目录", command=lambda: self._saves_open_folder(self._saves_paths()[0]),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10, pady=3).pack(side="right", padx=6)
        tk.Button(top, text="打开备份目录", command=lambda: self._saves_open_folder(self._saves_paths()[1]),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10, pady=3).pack(side="right", padx=6)

        tk.Label(f, textvariable=self.save_info_var, bg=BG, fg=MUTED, font=(FONT, 9),
                 justify="left", anchor="w").pack(fill="x", pady=(6, 2))

        body = tk.Frame(f, bg=BG)
        body.pack(fill="both", expand=True, pady=6)
        left = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        left.pack(side="left", fill="both", expand=True)
        lb = tk.Listbox(left, bg=CARD, fg=TEXT, font=(FONT, 10), activestyle="none",
                        relief="flat", highlightthickness=0)
        sb = ttk.Scrollbar(left, orient="vertical", command=lb.yview)
        lb.config(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sb.pack(side="right", fill="y", pady=8)
        lb.bind("<<ListboxSelect>>", self._saves_backup_selected)
        self.save_backup_listbox = lb

        right = tk.Frame(body, bg=CARD, width=360, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="备份操作", bg=CARD, fg=TEXT, font=(FONT, 11, "bold")).pack(anchor="w", padx=12, pady=(12, 4))
        tk.Label(right, textvariable=self.save_detail_var, bg=CARD, fg=MUTED, font=(FONT, 9),
                 wraplength=330, justify="left").pack(anchor="w", padx=12)
        tk.Button(right, text="还原选中备份", command=self._saves_restore_selected,
                  bg="#fff1e6", fg=TEXT, relief="flat", padx=12, pady=4).pack(anchor="w", padx=12, pady=10)
        tk.Button(right, text="删除选中备份", command=self._saves_delete_selected,
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=12, pady=4).pack(anchor="w", padx=12, pady=(0, 10))
        tk.Button(right, text="还原最近任务快照", command=self._saves_restore_latest_quest,
                  bg="#fff1e6", fg=TEXT, relief="flat", padx=12, pady=4).pack(anchor="w", padx=12, pady=(0, 10))
        tk.Label(right, textvariable=self.save_status_var, bg=CARD, fg=MUTED, font=(FONT, 8),
                 wraplength=330, justify="left").pack(anchor="w", padx=12, pady=(2, 0))
        tk.Label(right, text="备份包含整个 SaveGames 目录。任务完成/分支完成/重置前会自动创建 pre-quest-* 快照，可用“还原最近任务快照”回退。还原前必须完全退出游戏；还原会自动先把当前存档备份为 pre-restore-时间戳，再覆盖存档目录。游戏运行中禁止还原。",
                 bg=CARD, fg=MUTED, font=(FONT, 8), wraplength=330, justify="left").pack(anchor="w", padx=12, pady=(8, 0))
        self._saves_refresh()
        return f

    def saves_reload(self):
        self._saves_refresh()

    def _saves_refresh(self):
        if not hasattr(self, "save_backup_listbox"):
            return
        save_root, base = self._saves_paths()
        running = self._saves_game_running()
        if os.path.isdir(save_root):
            count, size = self._saves_tree_stats(save_root)
            info = "存档目录：%s\n文件：%d，共 %s；游戏运行中：%s" % (
                save_root, count, self._saves_format_size(size), "是（禁止还原）" if running else "否（可还原）")
        else:
            info = "存档目录不存在：%s\n游戏运行中：%s" % (save_root, "是" if running else "否")
        self.save_info_var.set(info)
        self.save_backups = []
        try:
            os.makedirs(base, exist_ok=True)
            names = sorted((n for n in os.listdir(base) if os.path.isdir(os.path.join(base, n))), reverse=True)
        except OSError as exc:
            names = []
            self.save_status_var.set("读取备份目录失败：%s" % exc)
        self.save_backup_listbox.delete(0, tk.END)
        for name in names:
            path = os.path.join(base, name)
            count, size = self._saves_tree_stats(path)
            self.save_backups.append({"name": name, "path": path, "files": count, "size": size})
            self.save_backup_listbox.insert(tk.END, "%s   [%d 文件, %s]" % (name, count, self._saves_format_size(size)))
        self.save_detail_var.set("选择一份备份（共 %d 份）" % len(self.save_backups))

    def _saves_backup_selected(self, _event=None):
        if not hasattr(self, "save_backup_listbox"):
            return
        sel = self.save_backup_listbox.curselection()
        if not sel or sel[0] >= len(self.save_backups):
            return
        b = self.save_backups[sel[0]]
        self.save_detail_var.set("名称：%s\n文件：%d\n大小：%s\n路径：%s" % (
            b["name"], b["files"], self._saves_format_size(b["size"]), b["path"]))

    def _saves_create_backup(self, prefix):
        save_root, base = self._saves_paths()
        if not os.path.isdir(save_root):
            self.save_status_var.set("备份失败：存档目录不存在")
            return None
        count, _size = self._saves_tree_stats(save_root)
        if count == 0:
            self.save_status_var.set("备份失败：存档目录为空")
            return None
        try:
            os.makedirs(base, exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            name = "%s-%s" % (prefix, stamp)
            dest = os.path.join(base, name)
            suffix = 1
            while os.path.exists(dest):
                name = "%s-%s-%d" % (prefix, stamp, suffix)
                dest = os.path.join(base, name)
                suffix += 1
            shutil.copytree(save_root, dest)
        except OSError as exc:
            self.save_status_var.set("备份失败：%s" % exc)
            return None
        self._saves_refresh()
        self.save_status_var.set("备份完成：%s（%d 个文件）" % (name, count))
        return dest

    def _saves_backup_now_clicked(self):
        self._saves_create_backup("backup")

    def _saves_restore_latest_quest(self):
        if not hasattr(self, "save_backup_listbox"):
            return
        if self._saves_game_running():
            messagebox.showwarning("先退出游戏", "还原任务快照前必须完全退出 Phantom Blade Zero（PBZ.exe）。")
            return
        candidates = [i for i, b in enumerate(self.save_backups)
                      if b["name"].startswith("pre-quest-") and os.path.isdir(b["path"])]
        if not candidates:
            messagebox.showinfo("提示", "没有找到任务操作快照（pre-quest-*）。")
            return
        idx = max(candidates, key=lambda i: os.path.getmtime(self.save_backups[i]["path"]))
        self.save_backup_listbox.selection_clear(0, tk.END)
        self.save_backup_listbox.selection_set(idx)
        self.save_backup_listbox.activate(idx)
        self._saves_backup_selected()
        self._saves_restore_selected()

    def _saves_restore_selected(self):
        if not hasattr(self, "save_backup_listbox"):
            return
        sel = self.save_backup_listbox.curselection()
        if not sel or sel[0] >= len(self.save_backups):
            messagebox.showinfo("提示", "先选择一份备份")
            return
        if self._saves_game_running():
            messagebox.showwarning("先退出游戏", "还原存档前必须完全退出 Phantom Blade Zero（PBZ.exe）。")
            return
        b = self.save_backups[sel[0]]
        save_root, base = self._saves_paths()
        backup_path = os.path.abspath(b["path"])
        base_path = os.path.abspath(base)
        if os.path.commonpath([backup_path, base_path]) != base_path:
            messagebox.showerror("拒绝还原", "备份路径不在允许的备份目录下")
            return
        if not messagebox.askyesno(
                "确认还原存档",
                "将用以下备份覆盖当前存档：\n%s\n\n当前 SaveGames 会先自动备份为 pre-restore-...。\n继续？" % b["name"]):
            return
        safety = self._saves_create_backup("pre-restore")
        if not safety:
            messagebox.showerror("还原中止", "无法创建当前存档的安全备份：%s" % self.save_status_var.get())
            return
        try:
            if os.path.isdir(save_root):
                shutil.rmtree(save_root)
            shutil.copytree(backup_path, save_root)
        except OSError as exc:
            messagebox.showerror(
                "还原失败",
                "覆盖存档失败：%s\n还原前的自动备份位于：%s" % (exc, safety))
            return
        self._saves_refresh()
        self.save_status_var.set("还原完成：%s；还原前备份：%s" % (
            b["name"], os.path.basename(safety)))

    def _saves_open_folder(self, path):
        try:
            os.makedirs(path, exist_ok=True)
            os.startfile(path)
        except OSError as exc:
            self.save_status_var.set("打开目录失败：%s" % exc)

    def _saves_delete_selected(self):
        if not hasattr(self, "save_backup_listbox"):
            return
        sel = self.save_backup_listbox.curselection()
        if not sel or sel[0] >= len(self.save_backups):
            messagebox.showinfo("提示", "先选择一份备份")
            return
        b = self.save_backups[sel[0]]
        _save_root, base = self._saves_paths()
        backup_path = os.path.abspath(b["path"])
        base_path = os.path.abspath(base)
        if os.path.commonpath([backup_path, base_path]) != base_path:
            messagebox.showerror("拒绝删除", "备份路径不在允许的备份目录下")
            return
        if not messagebox.askyesno(
                "确认删除备份",
                "将永久删除备份：\n%s\n[%d 文件, %s]\n\n删除后不可恢复，继续？" % (
                    b["name"], b["files"], self._saves_format_size(b["size"]))):
            return
        try:
            shutil.rmtree(backup_path)
        except OSError as exc:
            self.save_status_var.set("删除备份失败：%s" % exc)
            return
        self._saves_refresh()
        self.save_status_var.set("已删除备份：%s" % b["name"])

    def _saves_auto_startup(self):
        if not hasattr(self, "save_status_var"):
            return None
        save_root, base = self._saves_paths()
        if not os.path.isdir(save_root):
            return None
        count, _size = self._saves_tree_stats(save_root)
        if count == 0:
            return None
        dest = self._saves_create_backup("auto")
        if not dest:
            return None
        try:
            names = sorted(
                (n for n in os.listdir(base)
                 if n.startswith("auto-") and os.path.isdir(os.path.join(base, n))),
                reverse=True)
            for name in names[10:]:
                shutil.rmtree(os.path.join(base, name), ignore_errors=True)
            self.save_status_var.set("启动自动备份：%s（仅自动保留最近 10 份 auto 备份）" % os.path.basename(dest))
            if hasattr(self, "save_backup_listbox"):
                self._saves_refresh()
        except OSError:
            pass
        return dest
