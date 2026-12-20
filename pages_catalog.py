# -*- coding: utf-8 -*-
"""物品图鉴：来自游戏物品数据的完整可添加物品列表。"""
import json
import os
import tkinter as tk
from tkinter import messagebox, ttk

BG = "#eef1f6"
CARD = "#ffffff"
BORDER = "#dfe5ee"
ACCENT = "#2f7df6"
TEXT = "#1f2733"
MUTED = "#7a8595"
FONT = "Microsoft YaHei UI"


class CatalogMixin:
    def _catalog_path(self):
        return os.path.join(self.data_dir, "item_catalog.json")

    @staticmethod
    def _catalog_category(rec):
        material = rec.get("material")
        if isinstance(material, (int, float)) and 1 <= material <= 7:
            return "材料"
        typ = rec.get("type")
        if typ == 1:
            return "书籍"
        if typ == 2:
            return "书页"
        if typ == 4:
            return "回忆"
        if typ == 0:
            return "道具"
        return "其他"

    def _load_catalog(self):
        raw = []
        try:
            with open(self._catalog_path(), encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError, TypeError):
            raw = []
        out = []
        for rec in raw:
            if not isinstance(rec, dict):
                continue
            name_key = str(rec.get("name_key") or "")
            item_id = str(rec.get("id") or "")
            if not item_id:
                continue
            localized = self.loc.get(name_key) if name_key else ""
            if localized:
                name = localized
                has_name = True
            else:
                category = self._catalog_category(rec)
                seq = len(out) + 1
                if "placeholder" in item_id.lower():
                    name = "占位物品 %03d" % seq
                else:
                    name = "未命名%s %03d" % (category, seq)
                has_name = False
            out.append({
                "id": item_id,
                "name": name,
                "name_key": name_key,
                "has_name": has_name,
                "type": rec.get("type"),
                "detail": rec.get("detail"),
                "material": rec.get("material"),
                "level": rec.get("level"),
                "category": self._catalog_category(rec),
            })
        out.sort(key=lambda r: (r["name"].lower(), r["id"]))
        self.catalog_data = out
        return out

    def _page_catalog(self):
        self.catalog_data = []
        self.catalog_filtered = []
        self.catalog_search_var = tk.StringVar(value="")
        self.catalog_filter_var = tk.StringVar(value="全部")
        self.catalog_count_var = tk.StringVar(value="读取中...")
        self.catalog_detail_var = tk.StringVar(value="选择一个图鉴物品")
        self.catalog_status_var = tk.StringVar(value="")
        self.catalog_qty_var = tk.StringVar(value="1")
        self.catalog_include_unnamed_var = tk.BooleanVar(value=False)

        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, text="搜索", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left")
        search = tk.Entry(top, textvariable=self.catalog_search_var, width=24, relief="solid", bd=1)
        search.pack(side="left", padx=6)
        search.bind("<KeyRelease>", lambda _e: self._refresh_catalog_list())
        tk.Label(top, text="分类", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left", padx=(10, 4))
        box = ttk.Combobox(top, textvariable=self.catalog_filter_var, state="readonly", width=8,
                           values=["全部", "有名称", "材料", "道具", "书籍", "书页", "回忆", "其他"])
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda _e: self._refresh_catalog_list())
        tk.Label(top, textvariable=self.catalog_count_var, bg=BG, fg=MUTED,
                 font=(FONT, 9)).pack(side="left", padx=8)
        tk.Checkbutton(top, text="含无名称条目", variable=self.catalog_include_unnamed_var, bg=BG,
                       activebackground=BG, font=(FONT, 9)).pack(side="left", padx=(4, 0))
        tk.Button(top, text="重新读取", command=self.catalog_reload, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10).pack(side="right")
        tk.Button(top, text="批量添加图鉴物品", command=self._catalog_add_named_all,
                  bg="#fff1e6", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)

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
        lb.bind("<<ListboxSelect>>", self._catalog_selected)
        self.catalog_listbox = lb

        right = tk.Frame(body, bg=CARD, width=370, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="图鉴物品", bg=CARD, fg=TEXT, font=(FONT, 11, "bold")).pack(anchor="w", padx=12, pady=(12, 4))
        tk.Label(right, textvariable=self.catalog_detail_var, bg=CARD, fg=MUTED, font=(FONT, 9),
                 wraplength=340, justify="left").pack(anchor="w", padx=12)
        tk.Label(right, text="数量", bg=CARD, fg=TEXT, font=(FONT, 9)).pack(anchor="w", padx=12, pady=(14, 2))
        tk.Entry(right, textvariable=self.catalog_qty_var, width=12, justify="right",
                 relief="solid", bd=1).pack(anchor="w", padx=12)
        tk.Button(right, text="添加选中物品", command=self._catalog_add_selected, bg=ACCENT, fg="white",
                  relief="flat", padx=12, pady=4).pack(anchor="w", padx=12, pady=10)
        tk.Label(right, textvariable=self.catalog_status_var, bg=CARD, fg=MUTED, font=(FONT, 8),
                 wraplength=340, justify="left").pack(anchor="w", padx=12, pady=(4, 0))
        tk.Label(right, text="图鉴来自游戏数据表与运行期背包编号；可批量添加图鉴物品（每种 1 个），勾选“含无名称条目”后一并添加无名称条目。",
                 bg=CARD, fg=MUTED, font=(FONT, 8), wraplength=340, justify="left").pack(anchor="w", padx=12, pady=(8, 0))
        return f

    def catalog_reload(self):
        self._load_catalog()
        self._refresh_catalog_list()

    def _refresh_catalog_list(self):
        if not hasattr(self, "catalog_listbox"):
            return
        q = self.catalog_search_var.get().strip().lower()
        flt = self.catalog_filter_var.get()
        out = []
        for rec in self.catalog_data:
            if flt == "有名称" and not rec.get("has_name"):
                continue
            elif flt not in ("全部", "有名称") and rec.get("category") != flt:
                continue
            if q:
                hay = "%s %s %s" % (rec.get("name") or "", rec.get("id") or "", rec.get("name_key") or "")
                if q not in hay.lower():
                    continue
            out.append(rec)
        self.catalog_filtered = out
        self.catalog_listbox.delete(0, tk.END)
        for rec in out:
            self.catalog_listbox.insert(tk.END, "%s  [%s]" % (
                rec.get("name"), rec.get("category")))
        self.catalog_count_var.set("图鉴 %d 条 · 显示 %d 条" % (len(self.catalog_data), len(out)))

    def _catalog_selected(self, _event=None):
        sel = self.catalog_listbox.curselection()
        if not sel or sel[0] >= len(self.catalog_filtered):
            return
        rec = self.catalog_filtered[sel[0]]
        source = "游戏已提供中文名称" if rec.get("has_name") else "游戏数据表未提供中文名称，已使用中文占位名"
        self.catalog_detail_var.set("名称：%s\n分类：%s\n等级：%s\n说明：%s" % (
            rec.get("name"), rec.get("category"), rec.get("level"),
            source))

    def _catalog_add_selected(self):
        sel = self.catalog_listbox.curselection()
        if not sel or sel[0] >= len(self.catalog_filtered):
            messagebox.showinfo("提示", "先选择一个图鉴物品")
            return
        rec = self.catalog_filtered[sel[0]]
        try:
            qty = int(float(self.catalog_qty_var.get()))
        except (ValueError, tk.TclError):
            qty = 1
        qty = max(1, min(999999, qty))
        item_id = rec.get("id")
        self.catalog_status_var.set("正在添加 %s ×%d ..." % (rec.get("name"), qty))
        code = r'''
local bp = FindFirstOf("PBZBackPackSubsystem")
if not bp then return { ok = false, error = "no backpack" } end
if PBZ.safe(function() return bp:IsValidItemID(FName(__ID__)) end) == false then
  return { ok = false, error = "invalid item id" }
end
local ok, err = pcall(function() bp:AddPropsToBackPack(__QTY__, FName(__ID__), false) end)
if not ok then return { ok = false, error = tostring(err) } end
return { ok = true }
'''.replace("__ID__", json.dumps(item_id)).replace("__QTY__", str(qty))
        self._rpc_enqueue_eval(code, lambda res: self._catalog_add_done(rec, qty, res), 20.0)

    def _catalog_add_done(self, rec, qty, res):
        if not res.get("ok"):
            self.catalog_status_var.set("添加失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if isinstance(val, dict) and val.get("ok") is False:
            self.catalog_status_var.set("添加失败：" + str(val.get("error")))
            return
        self.catalog_status_var.set("已添加 %s ×%d" % (rec.get("name"), qty))
        self._request_inventory()

    def _catalog_add_named_all(self):
        include_unnamed = bool(getattr(self, "catalog_include_unnamed_var", None)
                               and self.catalog_include_unnamed_var.get())
        items = [rec for rec in self.catalog_data
                 if (include_unnamed or rec.get("has_name"))
                 and "placeholder" not in rec.get("id", "").lower()]
        if not items:
            self.catalog_status_var.set("图鉴里没有可添加的物品")
            return
        mode = "包含无名称条目" if include_unnamed else "仅名称完整的条目"
        if not messagebox.askyesno(
                "确认", "将添加 %d 种图鉴物品（每种 1 个，%s），继续？" % (len(items), mode)):
            return
        ids = [rec.get("id") for rec in items if rec.get("id")]
        self.catalog_bulk_ids = ids
        self.catalog_bulk_pos = 0
        self.catalog_bulk_stats = [0, 0, 0]
        self.catalog_status_var.set("正在添加 0 / %d 种物品..." % len(ids))
        self._catalog_submit_chunk()

    def _catalog_submit_chunk(self):
        ids = getattr(self, "catalog_bulk_ids", [])
        pos = getattr(self, "catalog_bulk_pos", 0)
        total = len(ids)
        if pos >= total:
            added, skipped, failed = getattr(self, "catalog_bulk_stats", [0, 0, 0])
            self.catalog_status_var.set("批量添加完成：成功 %d，跳过 %d，失败 %d" % (added, skipped, failed))
            self._request_inventory()
            return
        chunk = ids[pos:pos + 40]
        self.catalog_bulk_pos = pos + len(chunk)
        lua_list = "{" + ",".join(json.dumps(x) for x in chunk) + "}"
        code = r'''
local bp = FindFirstOf("PBZBackPackSubsystem")
if not bp then return { ok = false, error = "no backpack" } end
local ids = __IDS__
local added, skipped, failed = 0, 0, 0
for _, id in ipairs(ids) do
  if PBZ.safe(function() return bp:IsValidItemID(FName(id)) end) == true then
    local ok = pcall(function() bp:AddPropsToBackPack(1, FName(id), false) end)
    if ok then added = added + 1 else failed = failed + 1 end
  else
    skipped = skipped + 1
  end
end
return { ok = true, added = added, skipped = skipped, failed = failed }
'''.replace("__IDS__", lua_list)
        self.catalog_status_var.set("正在添加 %d / %d 种物品..." % (pos, total))
        self._rpc_enqueue_eval(code, self._catalog_chunk_done, 30.0)

    def _catalog_chunk_done(self, res):
        if not res.get("ok"):
            self.catalog_status_var.set("批量添加中止：" + str(res.get("error")))
            self._request_inventory()
            return
        val = res.get("value") or {}
        if not isinstance(val, dict) or val.get("ok") is False:
            self.catalog_status_var.set("批量添加中止：" + str(val.get("error") if isinstance(val, dict) else "返回格式不支持"))
            self._request_inventory()
            return
        stats = getattr(self, "catalog_bulk_stats", [0, 0, 0])
        stats[0] += int(val.get("added") or 0)
        stats[1] += int(val.get("skipped") or 0)
        stats[2] += int(val.get("failed") or 0)
        self.catalog_bulk_stats = stats
        self._catalog_submit_chunk()
