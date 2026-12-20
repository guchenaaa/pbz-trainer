# -*- coding: utf-8 -*-
"""能力节点页面：读取并修改 PBZAbilityNodesComponent 的 32 个能力节点。"""
import json
import re
import tkinter as tk
from tkinter import messagebox, ttk

BG = "#eef1f6"
CARD = "#ffffff"
BORDER = "#dfe5ee"
ACCENT = "#2f7df6"
TEXT = "#1f2733"
MUTED = "#7a8595"
FONT = "Microsoft YaHei UI"

SKILL_GROUPS = [
    ("GetHeiShiList", "黑石"),
    ("GetShaChiHuPoList", "杀气琥珀"),
    ("GetMemoryFlowerList", "记忆之花"),
    ("GetTopRongShuZhixinList", "榕树之心·上"),
    ("GetBottomRongShuZhixinList", "榕树之心·下"),
]

SKILLS_LIST_CODE = r'''
local comp = (FindAllOf("PBZAbilityNodesComponent") or {})[1]
local mgr = (FindAllOf("PBZAbilityNodesManager") or {})[1]
if not comp or not mgr then return { error = "未找到能力节点对象" } end

local function unwrap(v)
  if v == nil then return nil end
  local g = PBZ.safe(function() return v:get() end)
  if g ~= nil then return g end
  return v
end

local function str(v)
  if v == nil then return nil end
  local s = PBZ.safe(function() return v:ToString() end)
  if type(s) == "string" then return s end
  return tostring(v)
end

local function ftext(t)
  if not t then return nil end
  local v = PBZ.safe(function() return t.ValueCache end)
  if v ~= nil then
    local s = str(v)
    if s and s ~= "" then return s end
  end
  return str(PBZ.safe(function() return t.Key end))
end

local groups = {
  { key = "GetHeiShiList", name = "黑石" },
  { key = "GetShaChiHuPoList", name = "杀气琥珀" },
  { key = "GetMemoryFlowerList", name = "记忆之花" },
  { key = "GetTopRongShuZhixinList", name = "榕树之心·上" },
  { key = "GetBottomRongShuZhixinList", name = "榕树之心·下" },
}

local out = {}
for _, g in ipairs(groups) do
  local ok, arr = pcall(function() return mgr[g.key](mgr) end)
  if ok and type(arr) == "table" then
    for _, v in ipairs(arr) do
      local id = str(unwrap(v))
      local data = PBZ.safe(function() return mgr:GetAbilityTableNodeData(FName(id)) end)
      out[#out + 1] = {
        id = id,
        group = g.name,
        name = data and ftext(data.AbilityNodeName) or id,
        desc = data and ftext(data.AbilityNodeDesc) or "",
        max_level = data and PBZ.safe(function() return data.MaxLevel end) or 1,
        active = PBZ.safe(function() return comp:IsActivateAbilityNode(FName(id)) end) == true,
      }
    end
  end
end
return out
'''


class SkillsMixin:
    def _page_skills(self):
        self.skills_data = []
        self.skills_filtered = []
        self.skills_count_var = tk.StringVar(value="读取中...")
        self.skills_filter_var = tk.StringVar(value="全部")
        self.skills_detail_var = tk.StringVar(value="选择一个能力节点")
        self.skills_desc_var = tk.StringVar(value="")
        self.skills_status_var = tk.StringVar(value="")

        f = tk.Frame(self.content, bg=BG)
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x")
        tk.Label(top, textvariable=self.skills_count_var, bg=BG, fg=MUTED,
                 font=(FONT, 9)).pack(side="left")
        tk.Label(top, text="分类", bg=BG, fg=TEXT, font=(FONT, 9)).pack(side="left", padx=(10, 4))
        box = ttk.Combobox(top, textvariable=self.skills_filter_var, state="readonly", width=12,
                           values=["全部"] + [g[1] for g in SKILL_GROUPS] + ["已激活", "未激活"])
        box.pack(side="left", padx=4)
        box.bind("<<ComboboxSelected>>", lambda _e: self._refresh_skills_list())
        tk.Button(top, text="刷新", command=self.skills_refresh, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10).pack(side="right")
        tk.Button(top, text="重置全部", command=self._skills_reset_all, bg="#e8eefb", fg=TEXT,
                  relief="flat", padx=10).pack(side="right", padx=6)
        tk.Button(top, text="激活全部（满级）", command=self._skills_activate_all, bg="#fff1e6", fg=TEXT,
                  relief="flat", padx=10).pack(side="right", padx=6)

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
        lb.bind("<<ListboxSelect>>", self._skills_selected)
        self.skills_listbox = lb

        right = tk.Frame(body, bg=CARD, width=370, highlightbackground=BORDER, highlightthickness=1)
        right.pack(side="left", fill="y", padx=(10, 0))
        right.pack_propagate(False)
        tk.Label(right, text="能力节点", bg=CARD, fg=TEXT, font=(FONT, 11, "bold")).pack(anchor="w", padx=12, pady=(12, 4))
        tk.Label(right, textvariable=self.skills_detail_var, bg=CARD, fg=TEXT, font=(FONT, 10),
                 wraplength=340, justify="left").pack(anchor="w", padx=12)
        tk.Label(right, textvariable=self.skills_desc_var, bg=CARD, fg=MUTED, font=(FONT, 9),
                 wraplength=340, justify="left").pack(anchor="w", padx=12, pady=(8, 0))
        btns = tk.Frame(right, bg=CARD)
        btns.pack(anchor="w", padx=12, pady=10)
        tk.Button(btns, text="激活 / 满级选中", command=lambda: self._skills_action("activate"),
                  bg=ACCENT, fg="white", relief="flat", padx=10, pady=4).pack(side="left")
        tk.Button(btns, text="取消选中", command=lambda: self._skills_action("deactivate"),
                  bg="#e8eefb", fg=TEXT, relief="flat", padx=10, pady=4).pack(side="left", padx=6)
        tk.Label(right, textvariable=self.skills_status_var, bg=CARD, fg=MUTED, font=(FONT, 8),
                 wraplength=340, justify="left").pack(anchor="w", padx=12, pady=(4, 0))
        return f

    def skills_refresh(self):
        self.skills_count_var.set("读取中...")
        self.skills_status_var.set("正在读取能力节点...")
        self._rpc_enqueue_eval(SKILLS_LIST_CODE, self._skills_on_list, 20.0)

    def _skills_on_list(self, res):
        if not res.get("ok"):
            self.skills_count_var.set("读取失败")
            self.skills_status_var.set("读取失败：" + str(res.get("error")))
            self.skills_data = []
            self._refresh_skills_list()
            return
        val = res.get("value")
        if isinstance(val, dict) and val.get("error"):
            self.skills_count_var.set("读取失败")
            self.skills_status_var.set("读取失败：" + str(val.get("error")))
            self.skills_data = []
            self._refresh_skills_list()
            return
        self.skills_data = val if isinstance(val, list) else []
        self.skills_status_var.set("")
        self._refresh_skills_list()

    def _refresh_skills_list(self):
        if not hasattr(self, "skills_listbox"):
            return
        flt = self.skills_filter_var.get()
        out = []
        for nd in self.skills_data:
            group = nd.get("group")
            active = bool(nd.get("active"))
            if flt in ("已激活", "未激活"):
                if (flt == "已激活") != active:
                    continue
            elif flt != "全部" and group != flt:
                continue
            out.append(nd)
        self.skills_filtered = out
        self.skills_listbox.delete(0, tk.END)
        for nd in out:
            mark = "●" if nd.get("active") else "○"
            self.skills_listbox.insert(tk.END, "%s [%s] %s  (%s)" % (
                mark, nd.get("group") or "?", nd.get("name") or nd.get("id"), nd.get("id")))
        active_count = sum(1 for nd in self.skills_data if nd.get("active"))
        self.skills_count_var.set("%d 个节点 · 已激活 %d · 显示 %d" % (
            len(self.skills_data), active_count, len(out)))

    def _skills_selected(self, _event=None):
        sel = self.skills_listbox.curselection()
        if not sel or sel[0] >= len(self.skills_filtered):
            return
        nd = self.skills_filtered[sel[0]]
        self.skills_detail_var.set("名称：%s\nID：%s\n分类：%s\n状态：%s\n最高等级：%s" % (
            nd.get("name") or nd.get("id"), nd.get("id"), nd.get("group"),
            "已激活" if nd.get("active") else "未激活", nd.get("max_level")))
        self.skills_desc_var.set(self._clean_skill_desc(nd.get("desc") or ""))

    @staticmethod
    def _clean_skill_desc(text):
        text = re.sub(r"<[^>]+>", "", text or "")
        return text.replace("{0}", "").replace("&nbsp;", " ")

    def _skills_action(self, kind, node=None):
        if kind in ("activate", "deactivate"):
            if node is None:
                sel = self.skills_listbox.curselection()
                if not sel or sel[0] >= len(self.skills_filtered):
                    messagebox.showinfo("提示", "先选择一个能力节点")
                    return
                node = self.skills_filtered[sel[0]]
            if kind == "activate" and node.get("active"):
                self.skills_status_var.set("该节点已经激活")
                return
            if kind == "deactivate" and not node.get("active"):
                self.skills_status_var.set("该节点本来就未激活")
                return
        if kind == "deactivate_all":
            if not messagebox.askyesno("确认", "将取消所有已激活的能力节点，继续？"):
                return

        prefix = r'''
local UEHelpers = require("UEHelpers")
local pc = UEHelpers.GetPlayerController()
local pawn = pc and PBZ.safe(function() return pc.Pawn end) or nil
if not pawn then return { ok = false, error = "未进入存档" } end
local asc = nil
for _, c in ipairs(FindAllOf("PBZAbilitySystemComponent") or {}) do
  local owner = PBZ.safe(function() return c.OwnerActor end)
  local avatar = PBZ.safe(function() return c.AvatarActor end)
  if owner == pawn or avatar == pawn then asc = c break end
end
if not asc then return { ok = false, error = "未找到玩家 ASC" } end
local comp = (FindAllOf("PBZAbilityNodesComponent") or {})[1]
if not comp then return { ok = false, error = "未找到能力节点组件" } end
'''
        if kind == "activate":
            call = "comp:ActivateNode(FName(%s), asc, false, true)" % json.dumps(node.get("id"))
        elif kind == "deactivate":
            call = "comp:DeactivateNode(FName(%s), asc)" % json.dumps(node.get("id"))
        elif kind == "activate_all":
            call = "comp:ActivateAllNodes(asc, true)"
        elif kind == "deactivate_all":
            call = "comp:DeactivateAllNodes(asc)"
        else:
            return
        code = prefix + r'''
local ok, err = pcall(function() %s end)
return { ok = ok, err = err and tostring(err) or nil }
''' % call
        self.skills_status_var.set("正在执行...")
        self._rpc_enqueue_eval(code, self._skills_action_done, 20.0)

    def _skills_action_done(self, res):
        if not res.get("ok"):
            self.skills_status_var.set("操作失败：" + str(res.get("error")))
            return
        val = res.get("value") or {}
        if isinstance(val, dict) and val.get("ok") is False:
            self.skills_status_var.set("操作失败：" + str(val.get("error") or "游戏拒绝"))
            return
        self.skills_status_var.set("操作完成，刷新中...")
        self.root.after(350, self.skills_refresh)

    def _skills_activate_all(self):
        self._skills_action("activate_all")

    def _skills_reset_all(self):
        self._skills_action("deactivate_all")
