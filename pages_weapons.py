# -*- coding: utf-8 -*-
"""装备强化页面：通过 PBZBackPackSubsystem 读写已拥有的主武器/杀气武器等级。"""
import json
import os
import tkinter as tk
from tkinter import ttk, messagebox

BG = "#eef1f6"
CARD = "#ffffff"
BORDER = "#dfe5ee"
ACCENT = "#2f7df6"
TEXT = "#1f2733"
MUTED = "#7a8595"
FONT = "Microsoft YaHei UI"


class WeaponsMixin:
    def _page_weapons(self):
        if not hasattr(self, "weapon_data"):
            self.weapon_data = []
        self.weapon_filtered = []
        self.weapon_count_var = tk.StringVar(value="0 件装备")
        self.weapon_detail_var = tk.StringVar(value="选择一件装备")
        self.weapon_status_var = tk.StringVar(value="按“刷新”读取当前武器、饰品与等级")

        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, textvariable=self.weapon_count_var, bg=BG, fg=MUTED, font=(FONT, 9)).pack(side="left")
        tk.Button(top, text="刷新", command=self.weapons_refresh, bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right")
        tk.Button(top, text="主武器全部满级", command=lambda: self._weapons_max_all("main"),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)
        tk.Button(top, text="杀气武器全部满级", command=lambda: self._weapons_max_all("shaqi"),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)
        tk.Button(top, text="饰品全部满级", command=lambda: self._weapons_max_all("accessory"),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)
        tk.Button(top, text="全部武器铸魂", command=self._weapons_snap_all,
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)
        tk.Button(top, text="全部装备满级+铸魂", command=self._weapons_full_all,
                  bg="#fff1e6", fg=TEXT, relief="flat", padx=10).pack(side="right", padx=6)

        body = tk.Frame(f, bg=BG)
        body.pack(fill="both", expand=True, pady=6)
        left = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        left.pack(side="left", fill="both", expand=True)
        lb = tk.Listbox(left, bg=CARD, fg=TEXT, font=(FONT, 10), activestyle="none", relief="flat", highlightthickness=0)
        sb = ttk.Scrollbar(left, orient="vertical", command=lb.yview)
        lb.config(yscrollcommand=sb.set)
        lb.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)
        sb.pack(side="right", fill="y", pady=8)
        lb.bind("<<ListboxSelect>>", self._weapon_selected)
        self.weapon_listbox = lb

        right = tk.Frame(body, bg=CARD, width=320, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="装备强化", bg=CARD, fg=TEXT, font=(FONT, 11, "bold")).pack(anchor="w", padx=12, pady=(12, 4))
        tk.Label(right, textvariable=self.weapon_detail_var, bg=CARD, fg=MUTED, font=(FONT, 9),
                 wraplength=290, justify="left").pack(anchor="w", padx=12)
        tk.Label(right, text="目标等级", bg=CARD, fg=TEXT, font=(FONT, 9)).pack(anchor="w", padx=12, pady=(14, 2))
        self.weapon_level_entry = tk.Entry(right, width=10, justify="right", relief="solid", bd=1)
        self.weapon_level_entry.insert(0, "1")
        self.weapon_level_entry.pack(anchor="w", padx=12)
        btns = tk.Frame(right, bg=CARD)
        btns.pack(anchor="w", padx=12, pady=10)
        tk.Button(btns, text="设为满级", command=lambda: self._weapon_action("max"),
                  bg=ACCENT, fg="white", relief="flat", padx=12, pady=4).pack(side="left")
        tk.Button(btns, text="设为输入等级", command=lambda: self._weapon_action("set"),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=12, pady=4).pack(side="left", padx=6)
        tk.Button(btns, text="铸魂当前", command=self._weapon_snap,
                  bg="#fff1e6", fg=TEXT, relief="flat", padx=12, pady=4).pack(side="left", padx=6)
        tk.Label(right, textvariable=self.weapon_status_var, bg=CARD, fg=MUTED, font=(FONT, 8),
                 wraplength=290, justify="left").pack(anchor="w", padx=12)
        tk.Label(right, text="武器走 UpgradeWeapon / IsWeaponSnapSouled / SnapSoulWeapon；饰品走 UpgradeAccessory。\n"
                             "武器按主武器/杀气武器分开；饰品按精炼等级处理。",
                 bg=CARD, fg=MUTED, font=(FONT, 8), wraplength=290, justify="left").pack(anchor="w", padx=12, pady=(8, 0))
        return f

    def weapons_refresh(self):
        code = r'''
local bp = FindFirstOf("PBZBackPackSubsystem")
if not bp or not bp:IsValid() then return { error = "未找到背包子系统" } end
local function unwrap(v)
  if v == nil then return nil end
  local g = PBZ.safe(function() return v:get() end)
  if g ~= nil then return g end
  return v
end
local function asList(x)
  local t = {}
  if x == nil then return t end
  local n = PBZ.safe(function() return x:GetArrayNum() end)
  if type(n) == "number" then for i = 1, n do t[#t + 1] = unwrap(x[i]) end
  elseif type(x) == "table" then for i = 1, #x do t[#t + 1] = unwrap(x[i]) end end
  return t
end
local function cid(w)
  return PBZ.safe(function() return w:ToString() end) or tostring(w)
end
local out = {}
for _, w in ipairs(asList(PBZ.safe(function() return bp:GetAllNormalWeapons() end))) do
  local id = cid(w)
  local name_key = nil
  local td = PBZ.safe(function() return bp:GetMainWeaponTableData(FName(id)) end)
  if type(td) == "table" and type(td.WeaponName) == "table" then
    name_key = PBZ.safe(function() return td.WeaponName.Key:ToString() end)
  end
  out[#out + 1] = { id = id, kind = "main",
    level = PBZ.safe(function() return bp:GetWeaponLevel(w, true) end) or 0,
    max = PBZ.safe(function() return bp:GetWeaponMaxLevel(w, true) end) or 0,
    name_key = name_key,
    snapped = PBZ.safe(function() return bp:IsWeaponSnapSouled(w, true) end) == true,
    snap_progress = PBZ.safe(function() return bp:IsWeaponSnapSoulProgressComplete(w, true) end) == true }
end
for _, w in ipairs(asList(PBZ.safe(function() return bp:GetAllShaqiWeapons() end))) do
  local id = cid(w)
  local name_key = nil
  local td = PBZ.safe(function() return bp:GetShaqiWeaponTableData(FName(id)) end)
  if type(td) == "table" and type(td.WeaponName) == "table" then
    name_key = PBZ.safe(function() return td.WeaponName.Key:ToString() end)
  end
  out[#out + 1] = { id = id, kind = "shaqi",
    level = PBZ.safe(function() return bp:GetWeaponLevel(w, false) end) or 0,
    max = PBZ.safe(function() return bp:GetWeaponMaxLevel(w, false) end) or 0,
    name_key = name_key,
    snapped = PBZ.safe(function() return bp:IsWeaponSnapSouled(w, false) end) == true,
    snap_progress = PBZ.safe(function() return bp:IsWeaponSnapSoulProgressComplete(w, false) end) == true }
end
local infos = PBZ.safe(function() return bp:GetAccessoryInfos() end)
if type(infos) == "table" then
  for k, v in pairs(infos) do
    local kk = PBZ.safe(function() return k:get() end) or k
    local id = PBZ.safe(function() return kk:ToString() end)
    local obj = PBZ.safe(function() return v:get() end) or v
    if id and obj then
      out[#out + 1] = { id = id, kind = "accessory",
        level = PBZ.safe(function() return obj.CurrentLevel end) or 0,
        max = PBZ.safe(function() return bp:GetAccessoryMaxRefineLevel(FName(id)) end) or 0 }
    end
  end
end
return out
'''
        self.weapon_status_var.set("读取中...")
        self._rpc_enqueue_eval(code, self._weapons_on_list, 12.0)

    def _weapons_on_list(self, res):
        if not res.get("ok"):
            self.weapon_status_var.set("读取失败：" + str(res.get("error")))
            return
        self.weapon_data = res.get("value") or []
        self.refresh_weapon_list()

    def refresh_weapon_list(self):
        if not hasattr(self, "weapon_listbox"):
            return
        self.weapon_filtered = list(self.weapon_data)
        self.weapon_listbox.delete(0, tk.END)
        for it in self.weapon_filtered:
            kind = self._weapon_kind_label(it.get("kind"))
            suffix = "  [已铸魂]" if it.get("kind") in ("main", "shaqi") and it.get("snapped") else ""
            self.weapon_listbox.insert(tk.END, "[%s] %s  Lv.%s / %s%s" % (
                kind, self._weapon_display_name(it), it.get("level", 0), it.get("max", 0), suffix))
        self.weapon_count_var.set("%d 件装备" % len(self.weapon_filtered))
        self.weapon_status_var.set("已读取 %d 件装备" % len(self.weapon_filtered))

    def _weapon_kind_label(self, kind):
        return {"main": "主武器", "shaqi": "杀气武器", "accessory": "饰品"}.get(kind, "装备")

    def _accessory_display_name(self, acc_id):
        if not hasattr(self, "_accessory_names"):
            names = {}
            try:
                with open(os.path.join(self.data_dir, "accessory_zh.json"), encoding="utf-8") as f:
                    for row in json.load(f):
                        key = row.get("key")
                        name_key = row.get("name_key")
                        if key:
                            names[str(key)] = name_key or ""
            except (OSError, ValueError, TypeError):
                pass
            self._accessory_names = names
        base = str(acc_id or "")
        if base.startswith("AC_"):
            base = base[3:]
        nk = self._accessory_names.get(base)
        if nk:
            return self.loc.get(nk) or nk
        return self.loc.get(acc_id) or base or str(acc_id)

    def _weapon_display_name(self, it):
        if it.get("kind") == "accessory":
            return self._accessory_display_name(it.get("id"))
        if it.get("name_key"):
            key = str(it.get("name_key"))
            return self.loc.get(key) or key
        return str(it.get("id") or "")

    def _weapon_selected(self, _event=None):
        sel = self.weapon_listbox.curselection()
        if not sel:
            return
        it = self.weapon_filtered[sel[0]]
        kind = self._weapon_kind_label(it.get("kind"))
        name = self._weapon_display_name(it)
        extra = ""
        if it.get("kind") in ("main", "shaqi"):
            extra = "\n铸魂：%s（进度完成：%s）" % (
                "是" if it.get("snapped") else "否",
                "是" if it.get("snap_progress") else "否")
        if name == str(it.get("id")):
            self.weapon_detail_var.set("%s\nID：%s\n当前等级：%s / %s%s" % (
                kind, it.get("id"), it.get("level", 0), it.get("max", 0), extra))
        else:
            self.weapon_detail_var.set("%s\n名称：%s\nID：%s\n当前等级：%s / %s%s" % (
                kind, name, it.get("id"), it.get("level", 0), it.get("max", 0), extra))
        self.weapon_level_entry.delete(0, tk.END)
        self.weapon_level_entry.insert(0, str(it.get("max", 1)))

    def _weapon_action(self, mode):
        sel = self.weapon_listbox.curselection()
        if not sel:
            messagebox.showinfo("提示", "先选择武器")
            return
        it = self.weapon_filtered[sel[0]]
        max_level = int(it.get("max") or 0)
        if mode == "max":
            target = max_level
        else:
            try:
                target = int(float(self.weapon_level_entry.get()))
            except (ValueError, tk.TclError):
                target = max_level
        if max_level:
            target = max(1, min(max_level, target))
        current_level = int(it.get("level") or 0)
        delta = target - current_level
        if delta <= 0:
            self.weapon_status_var.set("%s 当前 Lv.%s，目标 Lv.%s；只做升级，未降低等级" % (it.get("id"), current_level, target))
            return
        self.weapon_status_var.set("正在强化 %s：Lv.%s -> Lv.%s ..." % (
            self._weapon_display_name(it), current_level, target))
        if it.get("kind") == "accessory":
            self._enqueue_accessory_upgrade(it, delta)
        else:
            self._enqueue_weapon_upgrade(it, delta)

    def _enqueue_weapon_upgrade(self, it, delta):
        is_normal = it.get("kind") == "main"
        code = r'''
local bp = FindFirstOf("PBZBackPackSubsystem")
if not bp or not bp:IsValid() then return { error = "未找到背包子系统" } end
local id = %s
local isNormal = %s
local delta = %d
local ok, err = pcall(function() bp:UpgradeWeapon(FName(id), isNormal, delta) end)
local after = PBZ.safe(function() return bp:GetWeaponLevel(FName(id), isNormal) end)
return { ok = ok, err = err and tostring(err) or nil, level = after }
''' % (json.dumps(it.get("id")), "true" if is_normal else "false", delta)
        self._rpc_enqueue_eval(code, lambda res, iid=it.get("id"): self._weapon_action_done(res, iid), 12.0)

    def _enqueue_accessory_upgrade(self, it, delta):
        code = r'''
local bp = FindFirstOf("PBZBackPackSubsystem")
if not bp or not bp:IsValid() then return { error = "未找到背包子系统" } end
local id = %s
local delta = %d
local ok, err = pcall(function() bp:UpgradeAccessory(FName(id), delta) end)
local level = nil
local infos = PBZ.safe(function() return bp:GetAccessoryInfos() end)
if type(infos) == "table" then
  for k, v in pairs(infos) do
    local kk = PBZ.safe(function() return k:get() end) or k
    local kid = PBZ.safe(function() return kk:ToString() end)
    if kid == id then
      local obj = PBZ.safe(function() return v:get() end) or v
      level = PBZ.safe(function() return obj.CurrentLevel end)
      break
    end
  end
end
return { ok = ok, err = err and tostring(err) or nil, level = level }
''' % (json.dumps(it.get("id")), delta)
        self._rpc_enqueue_eval(code, lambda res, iid=it.get("id"): self._weapon_action_done(res, iid), 12.0)

    def _weapon_action_done(self, res, weapon_id):
        if not res.get("ok"):
            self.weapon_status_var.set("强化失败：" + str(res.get("error")))
        else:
            val = res.get("value") or {}
            if val.get("ok"):
                self.weapon_status_var.set("%s 强化完成，当前等级 %s" % (weapon_id, val.get("level")))
            else:
                self.weapon_status_var.set("%s 强化失败：%s" % (weapon_id, val.get("err")))
        self.root.after(500, self.weapons_refresh)

    def _weapon_snap(self):
        sel = self.weapon_listbox.curselection()
        if not sel:
            messagebox.showinfo("提示", "先选择武器")
            return
        it = self.weapon_filtered[sel[0]]
        if it.get("kind") == "accessory":
            self.weapon_status_var.set("饰品不支持铸魂")
            return
        if it.get("snapped"):
            self.weapon_status_var.set("%s 已经铸魂" % self._weapon_display_name(it))
            return
        self.weapon_status_var.set("正在铸魂 %s ..." % self._weapon_display_name(it))
        self._enqueue_weapon_snap(it)

    def _enqueue_weapon_snap(self, it):
        is_normal = it.get("kind") == "main"
        code = r'''
local bp = FindFirstOf("PBZBackPackSubsystem")
if not bp or not bp:IsValid() then return { error = "未找到背包子系统" } end
local id = %s
local isNormal = %s
local ok, err = pcall(function() bp:SnapSoulWeapon(FName(id), isNormal) end)
local snapped = PBZ.safe(function() return bp:IsWeaponSnapSouled(FName(id), isNormal) end) == true
local progress = PBZ.safe(function() return bp:IsWeaponSnapSoulProgressComplete(FName(id), isNormal) end) == true
return { ok = ok, err = err and tostring(err) or nil, snapped = snapped, progress = progress }
''' % (json.dumps(it.get("id")), "true" if is_normal else "false")
        self._rpc_enqueue_eval(code, lambda res, iid=it.get("id"): self._weapon_snap_done(res, iid), 12.0)

    def _weapon_snap_done(self, res, weapon_id):
        if not res.get("ok"):
            self.weapon_status_var.set("铸魂失败：" + str(res.get("error")))
        else:
            val = res.get("value") or {}
            if val.get("ok"):
                self.weapon_status_var.set("%s 铸魂完成（已铸魂=%s）" % (
                    weapon_id, "是" if val.get("snapped") else "否"))
            else:
                self.weapon_status_var.set("%s 铸魂失败：%s" % (weapon_id, val.get("err")))
        self.root.after(500, self.weapons_refresh)

    def _weapons_snap_all(self):
        items = [it for it in self.weapon_data
                 if it.get("kind") in ("main", "shaqi") and not it.get("snapped")]
        if not items:
            self.weapon_status_var.set("没有需要铸魂的武器")
            return
        for it in items:
            self._enqueue_weapon_snap(it)
        self.weapon_status_var.set("已排队铸魂 %d 件武器" % len(items))

    def _weapons_max_all(self, kind):
        items = [it for it in self.weapon_data if it.get("kind") == kind]
        if not items:
            self.weapon_status_var.set("没有可强化的%s" % self._weapon_kind_label(kind))
            return
        for it in items:
            max_level = int(it.get("max") or 0)
            current_level = int(it.get("level") or 0)
            delta = max_level - current_level
            if max_level <= 0 or delta <= 0:
                continue
            if kind == "accessory":
                self._enqueue_accessory_upgrade(it, delta)
            else:
                self._enqueue_weapon_upgrade(it, delta)
        self.weapon_status_var.set("已排队强化 %d 件%s到满级" % (len(items), self._weapon_kind_label(kind)))

    def _weapons_full_all(self):
        if not getattr(self, "weapon_data", None):
            self.weapon_status_var.set("先刷新装备列表")
            return
        self._weapons_max_all("main")
        self._weapons_max_all("shaqi")
        self._weapons_max_all("accessory")
        self._weapons_snap_all()
        self.weapon_status_var.set("已排队：全部装备满级 + 全部武器铸魂")
